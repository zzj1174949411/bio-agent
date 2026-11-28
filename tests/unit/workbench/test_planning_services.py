"""Context and action execution must use the same construction-time services."""

from dataclasses import FrozenInstanceError
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bioagent.api.app import create_app
from bioagent.config import Settings
from bioagent.geo.repository import GeoRepository
from bioagent.geo.search_repository import GeoSearchRepository
from bioagent.workbench.store import WorkbenchStore
from bioagent.workbench.turns import ConfiguredChatFactory, TurnService


def test_services_are_shared_and_cannot_be_rebound(tmp_path):
    from bioagent.workbench.services import PlanningServices

    services = PlanningServices(research=SimpleNamespace())
    factory = ConfiguredChatFactory(SimpleNamespace(), services=services)
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        service = TurnService(store, factory, services=services)
        assert service.services is factory.services is services
        names = {tool["function"]["name"] for tool in factory._chat_tools()}
        assert "plan_research" in names
        with pytest.raises(FrozenInstanceError):
            services.research = None
        with pytest.raises(AttributeError):
            factory.services = PlanningServices()
        with pytest.raises(AttributeError):
            service.services = PlanningServices()


def test_mixed_context_and_execution_dependencies_are_rejected(tmp_path):
    from bioagent.workbench.services import PlanningServices

    factory = ConfiguredChatFactory(SimpleNamespace(), services=PlanningServices())
    with (
        WorkbenchStore(tmp_path / "wb.sqlite") as store,
        pytest.raises(ValueError, match="CHAT_SERVICES_MISMATCH"),
    ):
        TurnService(store, factory, services=PlanningServices())


def test_factory_reconfiguration_does_not_mutate_existing_driver(tmp_path):
    from bioagent.workbench.services import PlanningServices

    original_repository = GeoRepository(tmp_path / "original")
    repository = GeoRepository(tmp_path / "current")
    searches = GeoSearchRepository(tmp_path / "searches")
    class CustomFactory(ConfiguredChatFactory):
        pass

    original = CustomFactory(SimpleNamespace(), geo_repository=original_repository)
    services = PlanningServices(research=SimpleNamespace())
    configured = original.with_services(
        services, geo_repository=repository, geo_search_repository=searches,
    )
    assert configured.services is services
    assert original.services.research is None
    assert isinstance(configured, CustomFactory)
    assert configured._geo_repository is repository
    assert configured._geo_search_repository is searches
    assert original._geo_repository is original_repository
    with WorkbenchStore(tmp_path / "wb.sqlite") as store:
        assert TurnService(store, configured).services is services


@pytest.mark.parametrize("override_factory", [False, True])
def test_application_finishes_assembly_before_exposing_chat_services(tmp_path, override_factory):
    adapter = SimpleNamespace()
    original = ConfiguredChatFactory(SimpleNamespace(), adapter=adapter)
    overrides = {"graph": object(), "planner": object(), "executor": object(),
                 "readiness": lambda: True}
    if override_factory:
        overrides["chat_model_factory"] = original
    app = create_app(Settings(
        _env_file=None, deepseek_api_key=None, data_dir=tmp_path / "data",
        runs_dir=tmp_path / "runs", checkpoint_db=tmp_path / "cp.sqlite",
        workbench_db=tmp_path / "wb.sqlite",
    ), overrides)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        assert client.get("/health").status_code == 200
        dependencies = app.state.dependencies
        service = dependencies.turn_service
        driver = service._prepare
        assert driver.services is service.services
        assert service.services.analysis is dependencies.analysis_service
        assert service.services.research is dependencies.research
        assert driver._geo_repository is dependencies.geo_repository
        assert driver._geo_search_repository is dependencies.geo_search_repository
        names = {tool["function"]["name"] for tool in driver._chat_tools()}
        assert {"plan_analysis", "plan_research", "plan_workflow"} <= names
        if override_factory:
            assert driver is not original and driver._adapter is adapter
            assert original.services.research is None
            assert original._geo_repository is None
