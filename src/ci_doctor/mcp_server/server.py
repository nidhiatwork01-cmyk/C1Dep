"""MCP server adapter exposing CI Doctor's ToolRegistry over Model Context Protocol."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ci_doctor.tools.base import ToolResult
from ci_doctor.tools.registry import ToolRegistry


@runtime_checkable
class MCPClientTransport(Protocol):
    """Minimal MCP client/server transport contract for tool discovery and execution."""

    def list_tools(self) -> list[dict[str, object]]:
        """Return MCP tool descriptors with name, description, and inputSchema."""
        ...

    def call_tool(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        """Invoke a named tool and return an MCP tool-result payload."""
        ...


class MCPServerAdapter:
    """Adapter exposing a ToolRegistry via MCP-compatible list_tools/call_tool methods."""

    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def list_tools(self) -> list[dict[str, object]]:
        """Return MCP-formatted tool definitions for all registered tools."""
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.input_schema,
            }
            for tool in self._registry.list_tools()
        ]

    def call_tool(self, name: str, arguments: dict[str, object]) -> dict[str, object]:
        """Execute a registered tool and return an MCP-formatted response."""
        tool = self._registry.get(name)
        if tool is None:
            return {
                "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
                "isError": True,
            }

        result = tool.run(arguments)
        return {
            "content": [{"type": "text", "text": result.output}],
            "isError": result.is_error,
        }


class MCPToolProxy:
    """Tool implementation that delegates execution to an MCPClientTransport."""

    def __init__(
        self,
        *,
        transport: MCPClientTransport,
        name: str,
        description: str,
        input_schema: dict[str, object],
    ) -> None:
        self._transport = transport
        self._name = name
        self._description = description
        self._input_schema = input_schema

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return self._description

    @property
    def input_schema(self) -> dict[str, object]:
        return self._input_schema

    def run(self, arguments: dict[str, object]) -> ToolResult:
        """Invoke the remote/adapted MCP tool and normalize its result."""
        raw = self._transport.call_tool(self._name, arguments)
        content = raw.get("content")
        text_parts: list[str] = []
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    text_parts.append(str(item.get("text", "")))
        is_error = bool(raw.get("isError", False))
        return ToolResult(output="\n".join(text_parts), is_error=is_error)


def build_registry_from_mcp(transport: MCPClientTransport) -> ToolRegistry:
    """Discover tools from an MCP transport and register them as Tool proxies."""
    registry = ToolRegistry()
    for spec in transport.list_tools():
        name = str(spec["name"])
        description = str(spec.get("description", ""))
        raw_schema = spec.get("inputSchema", {"type": "object", "properties": {}})
        schema = dict(raw_schema) if isinstance(raw_schema, dict) else {"type": "object"}
        registry.register(
            MCPToolProxy(
                transport=transport,
                name=name,
                description=description,
                input_schema=schema,
            )
        )
    return registry


def create_mcp_server(registry: ToolRegistry, *, name: str = "ci-doctor") -> Any:
    """Create a live mcp.server.Server backed by registry (requires [mcp] extra)."""
    try:
        from mcp.server import Server
        from mcp.types import TextContent
        from mcp.types import Tool as MCPTool
    except ImportError as exc:
        msg = "Install the 'mcp' extra to run the MCP server: pip install -e '.[mcp]'"
        raise ImportError(msg) from exc

    adapter = MCPServerAdapter(registry)
    server = Server(name)

    @server.list_tools()  # type: ignore[untyped-decorator]
    async def handle_list_tools() -> list[MCPTool]:
        tools_out: list[MCPTool] = []
        for item in adapter.list_tools():
            raw_schema = item.get("inputSchema")
            schema = dict(raw_schema) if isinstance(raw_schema, dict) else {"type": "object"}
            tools_out.append(
                MCPTool(
                    name=str(item["name"]),
                    description=str(item["description"]),
                    inputSchema=schema,
                )
            )
        return tools_out

    @server.call_tool()  # type: ignore[untyped-decorator]
    async def handle_call_tool(tool_name: str, arguments: dict[str, object]) -> list[TextContent]:
        res = adapter.call_tool(tool_name, arguments)
        content = res.get("content", [])
        text = ""
        if isinstance(content, list) and content and isinstance(content[0], dict):
            text = str(content[0].get("text", ""))
        return [TextContent(type="text", text=text)]

    return server
