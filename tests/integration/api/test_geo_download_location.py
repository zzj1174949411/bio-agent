from uuid import uuid4

from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.workbench.models import TurnStatus


class GeoService:
    def __init__(self):
        self.source_id = str(uuid4())
        self.context = {}
        self.directory = None

    def bind_ready_sink(self, sink): pass
    def bind_event_sink(self, sink): pass
    def close(self): pass

    def create_source(self, accession, **context):
        self.context = context
        return {"id": self.source_id, "accession": accession, "context": context}

    def get_source(self, source_id):
        return {"id": self.source_id, "context": self.context}

    def request_import(self, source_id, candidate_id, revision, **kwargs):
        self.directory = kwargs.get("export_directory")
        return {"id": str(uuid4()), "status": "DOWNLOADING"}


def test_explicit_api_download_keeps_chat_lineage_and_user_directory(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", runs_dir=tmp_path / "runs",
                        checkpoint_db=tmp_path / "c.sqlite", workbench_db=tmp_path / "w.sqlite",
                        local_allowed_hosts=("testserver",))
    geo = GeoService()
    with TestClient(create_app(settings, overrides={"geo_service": geo})) as client:
        store = client.app.state.dependencies.workbench
        project = store.create_project("selected project")
        chat = store.create_conversation(project.id, "chat")
        turn = store.begin_turn(chat.id, uuid4(), "下载 GSE349075", None)
        store.update_turn(turn.id, TurnStatus.RUNNING)
        store.complete_output(turn.id)
        csrf = client.get("/api/v1/workbench/bootstrap").json()["csrf_token"]
        headers = {"X-CSRF-Token": csrf}
        source = client.post("/api/v1/geo/sources", headers=headers, json={
            "accession": "GSE349075", "conversation_id": str(chat.id), "turn_id": str(turn.id),
        })
        assert source.status_code == 202, source.text
        assert geo.context == {"conversation_id": str(chat.id), "turn_id": str(turn.id)}
        assert str(store.get_conversation(chat.id).geo_source_id) == geo.source_id
        other = store.create_conversation(project.id, "other")
        rejected = client.post("/api/v1/geo/sources", headers=headers, json={
            "accession": "GSE349075", "conversation_id": str(other.id), "turn_id": str(turn.id),
        })
        assert rejected.status_code == 404
        target = tmp_path / "my project" / "data"
        imported = client.post(f"/api/v1/geo/sources/{geo.source_id}/imports", headers=headers,
                               json={"candidate_id": str(uuid4()), "revision": 1,
                                     "prepare_mapping": False,
                                     "destination_directory": str(target)})
        assert imported.status_code == 202, imported.text
        assert geo.directory == str(target)
