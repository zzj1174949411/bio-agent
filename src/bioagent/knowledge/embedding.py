"""Pinned offline E5 embeddings. Importing the module loads no optional package."""

from __future__ import annotations

import importlib
import importlib.metadata
import json
from pathlib import Path
from typing import Any, Protocol

from bioagent.knowledge.retrieval_models import RetrievalReadiness
from bioagent.knowledge.runtime import bundle_path
from bioagent.knowledge.store import KnowledgeError, file_hash

CATALOG = json.loads(Path(__file__).with_name("embedding_catalog.json").read_bytes())
# Algorithm identity changes require rebuilding even with identical model weights.
IDENTITY = f"{CATALOG['model_id']}@{CATALOG['revision']}:mean-l2-window480-v1"
PREPARE = (
    "uv sync --extra rag --dev; uv run --extra rag python -m "
    "bioagent.knowledge.prepare_embedding --models-dir data/embedding-models"
)


class Embedding(Protocol):
    identity: str
    dimension: int

    def encode(self, texts: list[str], *, query: bool = False) -> list[list[float]]: ...


def readiness(models: Path) -> RetrievalReadiness:
    code = "OK"
    try:
        for package, expected in {
            "transformers": "4.57.6",
            "torch": "2.14.1",
            "qdrant-client": "1.15.1",
        }.items():
            if importlib.metadata.version(package) != expected:
                raise KnowledgeError("RAG_DEPENDENCY_VERSION")
        for item in CATALOG["files"]:
            path = bundle_path(models, item["path"])
            if not path.is_file():
                raise KnowledgeError("RAG_MODELS_MISSING")
            if path.stat().st_size != item["bytes"] or file_hash(path) != item["sha256"]:
                raise KnowledgeError("RAG_MODELS_INVALID")
    except importlib.metadata.PackageNotFoundError:
        code = "RAG_DEPENDENCY_MISSING"
    except (OSError, KnowledgeError) as error:
        code = error.code if isinstance(error, KnowledgeError) else "RAG_MODELS_INVALID"
    return RetrievalReadiness(
        ready=code == "OK",
        code=code,
        model_id=CATALOG["model_id"],
        revision=CATALOG["revision"],
        dimension=CATALOG["dimension"],
        prepare_command=PREPARE if code != "OK" else None,
    )


class LocalE5:
    identity = IDENTITY
    dimension = 384

    def __init__(self, models: Path) -> None:
        result = readiness(models)
        if not result.ready:
            raise KnowledgeError(result.code)
        transformers = importlib.import_module("transformers")
        self.torch = importlib.import_module("torch")
        self.torch.set_num_threads(2)
        # Static allowlisted files, no pickle or remote model code, no Hub ID.
        self.tokenizer = transformers.AutoTokenizer.from_pretrained(
            str(models.resolve()), local_files_only=True, trust_remote_code=False, use_fast=True
        )
        self.model = (
            transformers.AutoModel.from_pretrained(
                str(models.resolve()),
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
            )
            .to("cpu")
            .eval()
        )

    def count_tokens(self, text: str) -> int:
        # Measuring a candidate longer than the window performs no model inference.
        return len(self.tokenizer.encode(text, add_special_tokens=False, verbose=False))

    def encode(self, texts: list[str], *, query: bool = False) -> list[list[float]]:
        torch = self.torch
        if not texts:
            return []
        prefix = "query: " if query else "passage: "
        prefix_tokens = self.tokenizer.encode(prefix, add_special_tokens=False)
        sequences = []
        owners = []
        for owner, text in enumerate(texts):
            tokens = self.tokenizer.encode(text, add_special_tokens=False)
            for start in range(0, max(1, len(tokens)), 480):
                sequences.append(self.tokenizer.build_inputs_with_special_tokens(
                    prefix_tokens + tokens[start : start + 480]
                ))
                owners.append(owner)

        pooled: list[list[Any]] = [[] for _ in texts]
        # Bound actual model forwards, including windows from a single long text.
        for start in range(0, len(sequences), 8):
            batch = sequences[start : start + 8]
            width = max(len(ids) for ids in batch)
            input_ids = torch.full(
                (len(batch), width), self.tokenizer.pad_token_id, dtype=torch.long
            )
            attention_mask = torch.zeros_like(input_ids)
            for row, ids in enumerate(batch):
                input_ids[row, : len(ids)] = torch.tensor(ids)
                attention_mask[row, : len(ids)] = 1
            with torch.inference_mode():
                hidden = self.model(
                    input_ids=input_ids, attention_mask=attention_mask
                ).last_hidden_state
                mask = attention_mask.unsqueeze(-1).bool()
                vectors = hidden.masked_fill(~mask, 0.0).sum(dim=1) / mask.sum(dim=1)
                normalized = torch.nn.functional.normalize(vectors, p=2, dim=1)
                for owner, vector in zip(owners[start : start + 8], normalized, strict=True):
                    pooled[owner].append(vector)
        return [
            torch.nn.functional.normalize(torch.stack(windows).mean(dim=0), p=2, dim=0).tolist()
            for windows in pooled
        ]
