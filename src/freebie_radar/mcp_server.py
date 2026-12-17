"""MCP stdio server for FreebieRadar: newline-delimited JSON-RPC 2.0.

Stdlib only, same pattern as tenderguard-mcp. Implements the subset of
the Model Context Protocol an agent host needs to discover and call
tools: initialize, ping, tools/list, tools/call. Notifications (no id)
never get a reply. Stdout carries protocol frames only; diagnostics go
to stderr.

Red lines: discovery, checklists and masked vault inventory only. No
auto-registration, no captcha bypass, no plaintext vault secrets.
"""

from __future__ import annotations

import json
import sys

from . import __version__
from .mcp_tools import TOOLS, ToolError, call_tool

SUPPORTED_PROTOCOLS = ["2025-03-26", "2024-11-05"]
DEFAULT_PROTOCOL = "2024-11-05"

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603


def _result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(message) -> dict | None:
    """Handle one decoded JSON-RPC message; None means no reply."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, INVALID_REQUEST, "Invalid Request: expected JSON-RPC 2.0 object")
    method = message.get("method")
    req_id = message.get("id")
    is_notification = "id" not in message
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return None if is_notification else _error(req_id, INVALID_PARAMS, "params must be an object")

    if method == "initialize":
        requested = params.get("protocolVersion")
        protocol = requested if requested in SUPPORTED_PROTOCOLS else DEFAULT_PROTOCOL
        return _result(req_id, {
            "protocolVersion": protocol,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "freebie-radar-mcp", "version": __version__},
            "instructions": (
                "Discover official free tiers/credits/perks and build claim "
                "checklists. Red lines: never auto-register accounts, bypass "
                "captchas, farm multiple accounts, or fill in personal "
                "information — the user claims each offer themselves on the "
                "official page. Offer data carries verification dates and "
                "status labels; stale or unverified entries must be reported "
                "as such, never dressed up. vault_status returns masked "
                "inventory only; plaintext secrets are never returned."
            ),
        })
    if is_notification:
        return None  # notifications/initialized and friends
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str):
            return _error(req_id, INVALID_PARAMS, "tools/call requires a tool name")
        try:
            structured, markdown = call_tool(name, params.get("arguments") or {})
        except ToolError as exc:
            return _result(req_id, {
                "content": [{"type": "text", "text": f"错误：{exc}"}],
                "isError": True,
            })
        except Exception as exc:  # bug: surface, never crash the server
            print(f"freebie-radar-mcp: tool {name} failed: {exc!r}", file=sys.stderr)
            return _result(req_id, {
                "content": [{"type": "text", "text": f"内部错误：{exc}"}],
                "isError": True,
            })
        return _result(req_id, {
            "content": [{"type": "text", "text": markdown}],
            "structuredContent": structured,
            "isError": False,
        })
    return _error(req_id, METHOD_NOT_FOUND, f"Method not found: {method}")


def serve(stdin=None, stdout=None) -> int:
    """Read newline-delimited JSON-RPC from stdin until EOF."""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = _error(None, PARSE_ERROR, "Parse error")
        else:
            response = handle_message(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (["--version"], ["-V"]):
        print(f"freebie-radar-mcp {__version__}")
        return 0
    if argv in (["--help"], ["-h"]):
        print(
            "freebie-radar-mcp — MCP stdio server for FreebieRadar （白嫖雷达）\n"
            "Usage: freebie-radar-mcp [--version|--help]\n"
            "With no arguments it speaks MCP (JSON-RPC 2.0) over stdio.\n"
            "Tools: list_offers, search_offers, claim_plan, expiring,\n"
            "update_check, vault_status (masked only). Vault password via\n"
            "FREEBIE_VAULT_PASSWORD env var. No auto-registration, ever."
        )
        return 0
    if argv:
        print(f"未知参数：{' '.join(argv)}（--help 查看用法）", file=sys.stderr)
        return 2
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    return serve()


if __name__ == "__main__":
    sys.exit(main())
