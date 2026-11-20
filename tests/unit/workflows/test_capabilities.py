import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from bioagent.extensions.gateway import ToolGateway
from bioagent.extensions.mcp_client import McpClientAdapter
from bioagent.extensions.models import HttpConfig, McpServerConfig
from bioagent.extensions.policy import ToolPolicy
from bioagent.extensions.store import SkillStore
from bioagent.tools.registry import ToolRegistry
from bioagent.workflows.capabilities import CapabilityCatalog

ROOT = Path(__file__).resolve().parents[3]


def test_deseq2_projects_the_builtin_contract(tmp_path: Path) -> None:
    gateway = ToolGateway(SkillStore(tmp_path / "tools.sqlite"), McpClientAdapter())
    catalog = CapabilityCatalog(ToolRegistry(ROOT).get("deseq2"), "1.50.2", gateway)
    builtin = catalog.get("deseq2")
    assert builtin is not None
    assert builtin.status == "verified"
    assert builtin.version == "1.50.2"
    assert "raw_counts" in builtin.input_kinds
    assert "report/report.html" in builtin.outputs
    assert builtin.qc
    assert catalog.get("edgeR").status == "planned"
    assert catalog.get("unknown") is None


def test_connection_and_schema_state_are_per_service(tmp_path: Path) -> None:
    asyncio.run(_verify_services(tmp_path))


async def _verify_services(tmp_path: Path) -> None:
    class Session:
        fields = {"value": {"type": "integer"}}
        tools = True

        async def list_tools(self):
            return {
                "tools": [{
                    "name": "summarize",
                    "description": "private-description",
                    "inputSchema": {"type": "object", "properties": self.fields},
                }] if self.tools else []
            }

    sessions = {}

    @asynccontextmanager
    async def factory(config):
        yield sessions[config.id]

    client = McpClientAdapter(session_factory=factory)
    store = SkillStore(tmp_path / "tools.sqlite")
    gateway = ToolGateway(store, client)
    catalog = CapabilityCatalog(ToolRegistry(ROOT).get("deseq2"), "1.50.2", gateway)
    servers = [
        store.save_server(McpServerConfig(
            id=uuid4(), label="test", transport="http",
            http=HttpConfig(
                endpoint="https://private.example/mcp", header_refs={"Authorization": "private-ref"}
            ),
        ))
        for _ in range(2)
    ]
    async with client:
        for server in servers:
            sessions[server.id] = Session()
            await client.connect(server)
            await gateway.refresh_server_tools(server)
        first, second = [f"mcp.{server.id}.summarize" for server in servers]
        old = catalog.get(first)
        assert old is not None and old.status == "connected"
        assert old.version is None
        assert old.revision != catalog.get(second).revision
        public = old.model_dump_json()
        assert "private" not in public and "properties" not in public
        await client.disconnect(str(servers[0].id))
        assert catalog.get(first).status == "unavailable"
        assert catalog.get(second).status == "connected"
        sessions[servers[1].id].fields = {"value": {"type": "string"}}
        previous = catalog.get(second).revision
        await gateway.refresh_server_tools(servers[1])
        assert catalog.get(second).revision != previous
        sessions[servers[1].id].tools = False
        await gateway.refresh_server_tools(servers[1])
        assert catalog.get(second).status == "unavailable"
        sessions[servers[1].id].tools = True
        await gateway.refresh_server_tools(servers[1])
        gateway.set_policy(second, ToolPolicy.DENY)
        assert catalog.get(second).status == "unavailable"
        gateway.set_policy(second, ToolPolicy.CONFIRM)
        store.disable_server(servers[1].id)
        assert catalog.get(second).status == "unavailable"
