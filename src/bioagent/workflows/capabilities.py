"""Read-only projection of registered research capabilities."""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, ConfigDict

from bioagent.extensions.gateway import ToolGateway
from bioagent.extensions.policy import ToolPolicy, arguments_hash
from bioagent.tools.registry import ToolSpec

CapabilityStatus = Literal["planned", "connected", "verified", "unavailable"]
InputKind = Literal["raw_counts", "tpm", "other"]
BULK_DIFFERENTIAL_EXPRESSION = "bulk_differential_expression"

BUILTIN_TOOL = "deseq2"
PLANNED_TOOLS = {"edger": "edgeR", "limma": "limma", "limma-voom": "limma-voom"}


class Capability(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    status: CapabilityStatus
    revision: str | None = None
    version: str | None = None
    tasks: tuple[str, ...] = ()
    input_kinds: tuple[InputKind, ...] = ()
    outputs: tuple[str, ...] = ()
    environment: tuple[str, ...] = ()
    qc: tuple[str, ...] = ()
    dispatch: Literal["workflow", "research", "mcp"] = "workflow"
    required_files: tuple[str, ...] = ()
    optional_files: tuple[str, ...] = ()


class CapabilityCatalog:
    def __init__(
        self,
        builtin: ToolSpec | None,
        version: str | None,
        gateway: ToolGateway | None = None,
        *,
        runtime_available: bool = True,
    ) -> None:
        self._gateway = gateway
        self._builtin = self._builtin_capability(builtin, version, runtime_available)
        self._research: Callable[[], tuple[Capability, ...]] | None = None

    def bind_research(self, research: Callable[[], tuple[Capability, ...]]) -> None:
        self._research = research

    @staticmethod
    def _builtin_capability(
        spec: ToolSpec | None, version: str | None, runtime_available: bool
    ) -> Capability:
        if spec is None:
            return Capability(id=BUILTIN_TOOL, label="DESeq2", status="unavailable")
        return Capability(
            id=BUILTIN_TOOL,
            label="DESeq2",
            status="verified" if runtime_available else "unavailable",
            revision=arguments_hash({"spec": spec.model_dump(mode="json"), "version": version}),
            version=version,
            tasks=(BULK_DIFFERENTIAL_EXPRESSION,),
            input_kinds=("raw_counts",),
            outputs=(*spec.required_artifacts, "qc.json", "report/report.html", "manifest.json"),
            environment=(f"R {spec.runtime.r_version}", *spec.runtime.required_packages),
            qc=(*spec.preconditions, *spec.postconditions),
        )

    def list(self) -> tuple[Capability, ...]:
        research = self._research() if self._research else ()
        planned = () if self._research is not None else tuple(
            Capability(
                id=identity, label=label, status="planned",
                tasks=(BULK_DIFFERENTIAL_EXPRESSION,),
            )
            for identity, label in PLANNED_TOOLS.items()
        )
        gateway = self._gateway
        if gateway is None:
            return (self._builtin, *research, *planned)
        servers = {str(server.id): server for server in gateway.store.list_servers()}
        external = []
        for tool in gateway.list_tools():
            server = servers.get(tool.server_id)
            connected = (
                server is not None
                and server.enabled
                and server.revision == tool.connection_revision
                and tool.policy is not ToolPolicy.DENY
                and gateway.mcp_client.has_discovered_tool(
                    tool.server_id, tool.connection_revision, tool.tool_name
                )
            )
            # MCP names identify the tool. Descriptions, schemas, endpoints,
            # reference names and permission grants stay in the gateway.
            external.append(Capability(
                id=tool.qualified_name,
                label=tool.tool_name,
                status="connected" if connected else "unavailable",
                revision=arguments_hash({
                    "id": tool.qualified_name, "revision": tool.capability_revision,
                }),
                environment=("MCP",),
                dispatch="mcp",
            ))
        return (self._builtin, *research, *planned, *external)

    def get(self, identity: str) -> Capability | None:
        key = identity if identity.startswith("mcp.") else identity.lower()
        if key == BUILTIN_TOOL:
            return self._builtin
        return next((item for item in self.list() if item.id == key), None)
