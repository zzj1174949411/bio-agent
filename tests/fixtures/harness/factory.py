"""Small offline published-run fixture; no statistics or downloaded data."""

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from bioagent.services.research import FILES, PaperPlan, ResearchArtifact, ResearchRun, _digest
from bioagent.services.research_papers import read_paper

FIXTURES = Path(__file__).parent


def install_run(service, chat):
    plan = PaperPlan(kind="paper", paper_id="law-rnaseq123-v2")
    paper = read_paper(plan.paper_id)
    identity = uuid4()
    directory = service._directory(chat, identity)
    directory.mkdir(parents=True)
    counts = b"feature_id,s1\n12759,42\n"
    (directory / FILES["counts"]).write_bytes(counts)
    hashes = {"counts": sha256(counts).hexdigest()}
    script = service._fingerprint(plan)
    run = ResearchRun(
        id=identity,
        chat=chat,
        plan=plan,
        input_hashes=hashes,
        script_sha256=script,
        digest=_digest(plan, hashes, script, None, None),
        status="COMPLETED",
        created_at=datetime.now(UTC),
        approved_at=datetime.now(UTC),
    )
    targets = [
        dict(
            id=t.id,
            title=t.label,
            reference=t.reference,
            page=t.page,
            method=t.method,
            status="matched",
            artifacts=list(t.artifacts),
            checks=[
                dict(**c.model_dump(mode="json"), observed=c.expected, matches=True)
                for c in t.checks
            ],
        )
        for t in paper.targets
    ]
    summary = dict(
        samples=9,
        input_genes=27179,
        retained_genes=14165,
        clu=[8.85790690857849, -5.44287688411243, 2.70387082175472e-6],
        paper_targets=16,
        matched_targets=16,
        paper_judgment="matched",
        figure_comparisons=targets,
    )
    files = {name: (FIXTURES / name).read_bytes() for name in ("differential.csv", "contrasts.csv")}
    files["analysis_summary.json"] = json.dumps(summary).encode()
    files["figure-comparisons.json"] = json.dumps(
        dict(doi=paper.doi, version=paper.version, targets=targets)
    ).encode()
    files["manifest.json"] = json.dumps(
        dict(
            run_id=str(identity),
            approval_digest=run.digest,
            inputs=hashes,
            script_sha256=script,
            script_files=service._script_files(plan),
            paper=paper.model_dump(mode="json"),
        )
    ).encode()
    artifacts = []
    for name, raw in files.items():
        (directory / name).write_bytes(raw)
        artifacts.append(ResearchArtifact(name=name, sha256=sha256(raw).hexdigest(), size=len(raw)))
    run = run.model_copy(update={"summary": summary, "artifacts": tuple(artifacts)})
    service._write(run)
    return SimpleNamespace(run=run, directory=directory, service=service)
