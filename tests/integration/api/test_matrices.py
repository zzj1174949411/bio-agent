import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bioagent.services.datasets import DatasetImportError
from bioagent.services.matrices import MatrixConfirmation, MatrixService

sys.path.insert(0, str(Path(__file__).parents[2] / "e2e"))
from test_matrix_workflow import Planner, confirmation, make_app, setup  # noqa: E402


def test_matrix_preview_confirmation_and_restart(tmp_path):
    service = MatrixService(tmp_path / "matrix.sqlite")
    draft = service.upload("chat", b"gene,A,B,C,D\ng1,10,20,30,40\n", ".csv")
    assert draft["headers"] == ["gene", "A", "B", "C", "D"]
    assert (
        MatrixService(tmp_path / "matrix.sqlite").get("chat", draft["id"])["sha256"]
        == draft["sha256"]
    )


def test_matrix_upload_above_chat_json_limit_keeps_upload_boundary(tmp_path):
    raw = b"gene,A,B,C,D\n" + b"".join(f"gene{i},100,200,300,400\n".encode() for i in range(3000))
    assert len(raw) > 32 * 1024
    with TestClient(make_app(tmp_path), base_url="http://localhost") as client:
        prefix = setup(client)
        response = client.post(prefix, files={"file": ("real-sized.csv", raw)})
        assert response.status_code == 201, response.text
        assert response.json()["row_count"] == 3000
        assert (
            client.post(
                prefix, content=b"x" * (33 * 1024), headers={"Content-Type": "application/json"}
            ).status_code
            == 413
        )
        assert (
            client.post(
                prefix + "/" + response.json()["id"] + "/confirm", content=b"x" * (33 * 1024)
            ).status_code
            == 413
        )
        assert (
            client.post(
                prefix, files={"file": ("m.csv", raw)}, headers={"X-CSRF-Token": "bad"}
            ).status_code
            == 403
        )


@pytest.mark.parametrize("bad", ["NA", "-1", "1.5", "Inf", "__import__('os')"])
def test_invalid_counts_are_not_coerced(tmp_path, bad):
    store = MatrixService(tmp_path / "db")
    payload = confirmation()
    payload.update(
        sample_columns=[1, 2, 3, 4], groups={"1": "AD", "2": "AD", "3": "Control", "4": "Control"}
    )
    with pytest.raises(DatasetImportError):
        store.normalize(
            f"gene,A,B,C,D\ng1,{bad},1,2,3\n".encode(), ".csv", MatrixConfirmation(**payload)
        )


def test_http_owner_revision_raw_idempotency_and_restore(tmp_path):
    app = make_app(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        prefix = setup(client)
        raw = (Path(__file__).parents[2] / "fixtures/counts_deseq2.csv").read_bytes()
        assert (
            client.post(
                prefix, files={"file": ("m.csv", raw)}, headers={"X-CSRF-Token": "bad"}
            ).status_code
            == 403
        )
        draft = client.post(prefix, files={"file": ("m.csv", raw)}).json()
        target = prefix + "/" + draft["id"] + "/confirm"
        body = confirmation()
        assert client.post(target, json={**body, "data_type": "TPM"}).status_code == 422
        assert client.post(target, json={**body, "revision": 9}).status_code == 409
        result = client.post(target, json=body)
        assert result.status_code == 200, result.text
        assert client.post(target, json=body).json()["run_id"] == result.json()["run_id"]
        reordered = {**body, "groups": dict(reversed(list(body["groups"].items())))}
        assert client.post(target, json=reordered).json()["run_id"] == result.json()["run_id"]
        assert client.post(target, json={**body, "numerator": "Control"}).status_code == 409
        assert client.get(prefix).json()["status"] == "CONFIRMED"
        cookies = dict(client.cookies)
        other = setup(client)
        assert client.get(other + "/" + draft["id"]).status_code == 422
        client.cookies.clear()
        assert client.get(prefix).status_code == 403
    with TestClient(make_app(tmp_path), base_url="http://localhost") as client:
        # Missing owner never gains access after process recovery.
        assert client.get(prefix).status_code == 403
        client.cookies.update(cookies)
        restored = client.get(prefix)
        assert restored.json()["dataset_id"] == result.json()["dataset_id"]


def test_failed_planning_has_durable_terminal_state(tmp_path, monkeypatch):
    def broken(self, **kwargs):
        raise RuntimeError("synthetic planner failure")

    monkeypatch.setattr(Planner, "plan", broken)
    with TestClient(
        make_app(tmp_path), base_url="http://localhost", raise_server_exceptions=False
    ) as client:
        prefix = setup(client)
        raw = (Path(__file__).parents[2] / "fixtures/counts_deseq2.csv").read_bytes()
        draft = client.post(prefix, files={"file": ("m.csv", raw)}).json()
        target = prefix + "/" + draft["id"] + "/confirm"
        body = confirmation()
        response = client.post(target, json=body)
        assert response.status_code >= 400
        restored = client.get(prefix).json()
        assert restored["status"] == "FAILED", restored
        assert restored["error_code"] == "MATRIX_PLANNING_FAILED"
        assert (
            client.get("/api/v1/workbench/turns/" + restored["turn_id"]).json()["status"]
            == "FAILED"
        )
        cookies = dict(client.cookies)
        run_count = len(list((tmp_path / "runs").iterdir()))
    with TestClient(make_app(tmp_path), base_url="http://localhost") as client:
        client.cookies.update(cookies)
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        assert client.get(prefix).json()["status"] == "FAILED"
        assert client.post(target, json=body).status_code == 409
        assert len(list((tmp_path / "runs").iterdir())) == run_count


def test_restart_marks_abandoned_planning_failed_without_retry(tmp_path):
    import json
    from uuid import UUID, uuid4

    from bioagent.workbench.models import TurnStatus

    app = make_app(tmp_path)
    with TestClient(app, base_url="http://localhost") as client:
        prefix = setup(client)
        chat = UUID(prefix.split("/")[-2])
        store = MatrixService(tmp_path / "data/matrices.sqlite")
        draft = store.upload(str(chat), b"gene,A,B,C,D\ng1,1,2,3,4\n", ".csv")
        turn = app.state.dependencies.workbench.begin_turn(chat, uuid4(), "goal", None)
        app.state.dependencies.workbench.update_turn(turn.id, TurnStatus.RUNNING)
        with store.db() as db:
            _, record = store.read(db, str(chat), draft["id"])
            body = confirmation()
            record.update(
                status="PLANNING",
                turn_id=str(turn.id),
                confirmation_hash="fixed",
                confirmation=body,
            )
            db.execute("UPDATE matrices SET record=? WHERE id=?", (json.dumps(record), draft["id"]))
        cookies = dict(client.cookies)
        run_count = len(list((tmp_path / "runs").iterdir()))
    with TestClient(make_app(tmp_path), base_url="http://localhost") as client:
        client.cookies.update(cookies)
        client.headers["X-CSRF-Token"] = client.get("/api/v1/workbench/bootstrap").json()[
            "csrf_token"
        ]
        record = client.get(prefix).json()
        assert record["status"] == "FAILED"
        assert record["error_code"] == "MATRIX_PLANNING_INTERRUPTED"
        assert client.get("/api/v1/workbench/turns/" + str(turn.id)).json()["status"] == "FAILED"
        assert client.get(prefix).json()["status"] == "FAILED"
        assert client.post(prefix + "/" + draft["id"] + "/confirm", json=body).status_code == 409
        assert len(list((tmp_path / "runs").iterdir())) == run_count


@pytest.mark.parametrize("change", ["duplicate_gene", "duplicate_sample", "too_few", "transpose"])
def test_columns_groups_and_transpose(tmp_path, change):
    store = MatrixService(tmp_path / "db")
    body = confirmation()
    body.update(
        sample_columns=[1, 2, 3, 4], groups={"1": "AD", "2": "AD", "3": "Control", "4": "Control"}
    )
    raw = b"gene,A,B,C,D\ng1,1,2,3,4\ng2,5,6,7,8\n"
    if change == "transpose":
        body["direction"] = "samples_rows"
        counts, metadata = store.normalize(
            b"sample,g1,g2\nA,1,5\nB,2,6\nC,3,7\nD,4,8\n", ".csv", MatrixConfirmation(**body)
        )
        assert counts.startswith(b"feature_id,A,B,C,D") and b"A,AD" in metadata
        return
    if change == "duplicate_gene":
        raw = raw.replace(b"g2,", b"g1,")
    if change == "duplicate_sample":
        raw = raw.replace(b"gene,A,B", b"gene,A,A")
    if change == "too_few":
        body["groups"] = {"1": "AD", "2": "Control", "3": "Control", "4": "Control"}
    with pytest.raises(DatasetImportError):
        store.normalize(raw, ".csv", MatrixConfirmation(**body))


def test_parse_worker_has_real_timeout(tmp_path):
    from types import SimpleNamespace

    from bioagent.services.datasets import ImportLimits

    service = MatrixService(
        tmp_path / "db", SimpleNamespace(upload_limits=ImportLimits(10000, 100, 100, 0.001))
    )
    with pytest.raises(DatasetImportError, match="MATRIX_PARSE_TIMEOUT"):
        service.upload("chat", b"gene,A\ng1,1\n", ".csv")
