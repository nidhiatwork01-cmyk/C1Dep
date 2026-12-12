# ADR 0006: Exposing `ToolRegistry` Over MCP via an Adapter

## Context
CI Doctor defines its diagnostic tools (`get_logs`, `read_file`, `search_failures`) behind the `Tool` protocol in `ToolRegistry`. We also want to expose those exact tools over the Model Context Protocol (MCP) without duplicating validation, redaction, or path-traversal logic, and without requiring the `mcp` package for offline unit tests.

## Decision
`mcp_server/server.py` provides `MCPServerAdapter` (translating any `ToolRegistry` to MCP `list_tools` / `call_tool` semantics), `build_registry_from_mcp()` (wrapping an `MCPClientTransport` into `Tool` proxies), and `create_mcp_server()` (wiring the optional `mcp` SDK).

## Consequences
The agent uses the same `ToolRegistry` abstraction whether tools run in-process or over MCP, and the full MCP round-trip is testable offline with zero external dependencies.
