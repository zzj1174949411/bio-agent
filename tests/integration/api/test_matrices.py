import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bioagent.services.datasets import DatasetImportError
from bioagent.services.matrices import MatrixConfirmation, MatrixService

sys.path.insert(0, str(Path(__file__).parents[2] / "e2e"))
from test_matrix_workflow import confirmation, make_app, setup  # noqa: E402


def test_matrix_preview_confirmation_and_restart(tmp_path):
    service = MatrixService(tmp_path / "matrix.sqlite")
    draft = service.upload("chat", b"gene,A,B,C,D\ng1,10,20,30,40\n", ".csv")
    assert draft["headers"] == ["gene", "A", "B", "C", "D"]
    assert (
        MatrixService(tmp_path / "matrix.sqlite").get("chat", draft["id"])["sha256"]
        == draft["sha256"]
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
