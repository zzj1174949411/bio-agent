"""Measure local E5 batching on synthetic text with a serial reference.

Run through uv. Models must already exist locally. No PDF or model service is used.
"""

import argparse
import importlib.metadata
import json
import platform
import statistics
import time
from pathlib import Path
from uuid import uuid4

from bioagent.knowledge.chunks import chunks
from bioagent.knowledge.embedding import LocalE5
from bioagent.knowledge.models import Element, Location, ParsedDocument
from bioagent.knowledge.vector import QdrantLocal


def serial_reference(embed, texts, *, query=False):
    """The pre-Task73 single-window formula, independent of the new encode path."""
    torch = embed.torch
    output = []
    for text in texts:
        prefix = embed.tokenizer.encode(
            "query: " if query else "passage: ", add_special_tokens=False
        )
        tokens = embed.tokenizer.encode(text, add_special_tokens=False)
        windows = []
        for start in range(0, max(1, len(tokens)), 480):
            ids = torch.tensor([
                embed.tokenizer.build_inputs_with_special_tokens(prefix + tokens[start:start + 480])
            ])
            with torch.inference_mode():
                hidden = embed.model(
                    input_ids=ids, attention_mask=torch.ones_like(ids)
                ).last_hidden_state
                windows.append(torch.nn.functional.normalize(hidden.mean(1), p=2, dim=1))
        combined = torch.nn.functional.normalize(torch.stack(windows).mean(0), p=2, dim=1)
        output.append(combined[0].tolist())
    return output


def run(models: Path, output: Path):
    output.mkdir(parents=True, exist_ok=False)
    started = time.perf_counter()
    embed = LocalE5(models)
    loading_seconds = time.perf_counter() - started
    sentence = (
        "Synthetic experiment: raw integer counts from three control and three treated samples "
        "were compared using a two-group design. The hypothetical threshold was 0.05. "
    )
    elements = tuple(
        Element(
            id=f"#/texts/{index}", order=index, kind="text",
            text=f"Synthetic paragraph {index}. " + sentence * 8,
            section=("Methods",),
            locations=(Location(page=index + 1, bbox=(0, 0, 100, 100), origin="TOPLEFT"),),
        )
        for index in range(12)
    )
    document = ParsedDocument(
        source_sha256="0" * 64, parser_version="synthetic-task73",
        settings_sha256="0" * 64, models_sha256="0" * 64, raw_sha256="0" * 64,
        page_count=12, elements=elements,
    )
    started = time.perf_counter()
    fragments = chunks(document, count_tokens=embed.count_tokens)
    chunking_seconds = time.perf_counter() - started
    texts = ["\n".join([*chunk.section, chunk.text, chunk.context]) for chunk in fragments]

    # Both paths get a warm-up. Alternate order to reduce one-sided warm-cache bias.
    serial_reference(embed, [sentence])
    embed.encode([sentence])
    timings = {"serial": [], "batched": []}
    values = {}
    for trial in range(3):
        order = ("serial", "batched") if trial % 2 == 0 else ("batched", "serial")
        for name in order:
            encode = serial_reference if name == "serial" else lambda e, t: e.encode(t)
            started = time.perf_counter()
            # Match RetrievalEngine._build's eight-chunk cancellation boundary.
            values[name] = [
                vector
                for start in range(0, len(texts), 8)
                for vector in encode(embed, texts[start:start + 8])
            ]
            timings[name].append(time.perf_counter() - started)

    torch = embed.torch
    expected, actual = torch.tensor(values["serial"]), torch.tensor(values["batched"])
    torch.testing.assert_close(actual, expected, rtol=1e-5, atol=1e-6)
    torch.testing.assert_close(actual.norm(dim=1), torch.ones(len(texts)))
    probes = ["", "方法比较与学习记录。", sentence * 100, "short", sentence * 3]
    probe_errors = {}
    for query in (False, True):
        reference = torch.tensor(serial_reference(embed, probes, query=query))
        candidate = torch.tensor(embed.encode(probes, query=query))
        torch.testing.assert_close(candidate, reference, rtol=1e-5, atol=1e-6)
        probe_errors["query" if query else "passage"] = (candidate - reference).abs().max().item()

    started = time.perf_counter()
    with_vector = QdrantLocal(output / "vectors")
    revision = str(uuid4())
    try:
        vector_hash = with_vector.create(
            revision, [str(fragment.id) for fragment in fragments],
            values["batched"], embed.dimension,
        )
        with_vector.verify(revision, vector_hash)
    finally:
        with_vector.close()
    vector_seconds = time.perf_counter() - started
    median = {name: statistics.median(samples) for name, samples in timings.items()}
    report = {
        "corpus": "synthetic methods paragraphs, no user documents",
        "model_identity": embed.identity,
        "python": platform.python_version(), "platform": platform.platform(),
        "torch": importlib.metadata.version("torch"),
        "transformers": importlib.metadata.version("transformers"),
        "device": "cpu", "threads": torch.get_num_threads(),
        "paragraphs": len(elements), "chunks": len(fragments),
        "input_token_counts": [embed.count_tokens(text) for text in texts],
        "model_load_seconds": loading_seconds, "chunking_seconds": chunking_seconds,
        "warm_embedding_seconds": timings, "median_embedding_seconds": median,
        "serial_over_batched_ratio": median["serial"] / median["batched"],
        "max_abs_error": (actual - expected).abs().max().item(),
        "probe_max_abs_error": probe_errors,
        "vector_create_verify_close_seconds": vector_seconds,
        "limitations": (
            "Synthetic corpus on this CPU. "
            "PDF parsing and end-to-end answer quality unmeasured."
        ),
    }
    (output / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.models_dir, args.output)
