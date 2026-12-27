"""Contract tests for Docker deployment artifacts and portfolio README accuracy."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_dockerfile_defines_multistage_nonroot_build_and_healthcheck() -> None:
    dockerfile = ROOT / "Dockerfile"
    assert dockerfile.is_file(), "Dockerfile is missing"
    text = dockerfile.read_text(encoding="utf-8")

    assert "AS frontend-builder" in text
    assert "AS runtime" in text
    assert "npm ci" in text and "npm run build" in text
    assert "COPY --from=frontend-builder" in text
    assert "COPY skills ./skills" in text
    assert "USER bioagent" in text
    assert "EXPOSE 8000" in text
    assert "HEALTHCHECK" in text and "/health" in text
    assert "bioagent.api.app:create_app" in text
    assert "--factory" in text


def test_dockerignore_excludes_secrets_and_local_artifacts() -> None:
    ignore_file = ROOT / ".dockerignore"
    assert ignore_file.is_file(), ".dockerignore is missing"
    lines = {
        line.strip()
        for line in ignore_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }
    for required in (
        ".env",
        ".git",
        ".venv",
        "data/",
        "runs/",
        "*.sqlite*",
        "frontend/node_modules",
        "screenshots/",
    ):
        assert required in lines, f"{required} must be excluded in .dockerignore"


def test_docker_compose_binds_localhost_only_and_uses_safe_defaults() -> None:
    compose_file = ROOT / "docker-compose.yml"
    assert compose_file.is_file(), "docker-compose.yml is missing"
    raw = compose_file.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)

    assert isinstance(parsed, dict)
    services = parsed["services"]
    bioagent = services["bioagent"]
    ports = bioagent["ports"]
    assert ports == ["127.0.0.1:8000:8000"]

    env = bioagent["environment"]
    assert env["BIOAGENT_SKILL_ROOT"] == "/app/skills"
    assert env["BIOAGENT_HARNESS_V2"] == "true"
    assert "sk-" not in raw

    qdrant = services["qdrant"]
    assert "rag" in qdrant["profiles"]
    assert qdrant["ports"] == ["127.0.0.1:6333:6333"]


def test_portfolio_readme_documents_verified_capabilities_and_evidence_boundary() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for required in (
        "```mermaid",
        "26 / 26",
        "offline_mock_deterministic",
        "run_agent_benchmark.py",
        "run_aidd_audit.py",
        "aidd-molecule-audit",
        "chemistry_backend",
        "docker compose",
        "证据边界",
        "## 界面预览",
        "## 使用方法",
        "docs/aidd-audit-mcp.md",
        "start-workbench.ps1",
    ):
        assert required in readme, f"README.md missing expected section/token: {required}"


def test_readme_screenshots_exist_and_are_referenced() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    expected_assets = (
        "docs/assets/control-center-overview.png",
        "docs/assets/aidd-audit-workbench.png",
        "docs/assets/agent-workbench.png",
        "docs/assets/knowledge-hub.png",
    )
    for rel_path in expected_assets:
        assert rel_path in readme, f"README.md missing screenshot reference: {rel_path}"
        asset = ROOT / rel_path
        assert asset.is_file() and asset.stat().st_size > 10_000, f"Invalid asset: {rel_path}"


def test_server_docker_compose_splits_api_worker_and_internal_redis() -> None:
    compose_file = ROOT / "docker-compose.server.yml"
    assert compose_file.is_file(), "docker-compose.server.yml is missing"
    raw = compose_file.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)

    assert isinstance(parsed, dict)
    services = parsed["services"]
    assert {"api", "worker", "redis"} <= set(services.keys())

    # Redis must remain strictly on internal network (never published to host ports)
    assert "ports" not in services["redis"]

    # API binds loopback only (for SSH tunnel or local Nginx/Caddy reverse proxy)
    assert services["api"]["ports"] == ["127.0.0.1:8000:8000"]
    assert services["api"]["environment"]["BIOAGENT_DEPLOY_MODE"] == "server"
    assert "redis://redis:6379" in str(services["api"]["environment"]["BIOAGENT_REDIS_URL"])

    # Separate single-concurrency worker process
    worker_cmd = services["worker"]["command"]
    assert "bioagent.compute.worker" in " ".join(worker_cmd)
    assert str(services["worker"]["environment"]["BIOAGENT_WORKER_CONCURRENCY"]) == "1"
    assert "ports" not in services["worker"]

    # No hardcoded secrets or non-loopback public IPv4 addresses
    assert "sk-" not in raw
    ipv4_hits = re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", raw)
    assert all(ip == "127.0.0.1" for ip in ipv4_hits), f"Unexpected IPv4 in compose: {ipv4_hits}"

    env_example = ROOT / ".env.server.example"
    assert env_example.is_file(), ".env.server.example is missing"
    deploy_doc = ROOT / "docs" / "server-deployment.md"
    assert deploy_doc.is_file(), "docs/server-deployment.md is missing"
