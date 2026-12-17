"""MCP server tests: handshake, tools/list, every tool really called."""
import io
import json
from datetime import date, timedelta

import pytest

from freebie_radar.mcp_server import handle_message, serve
from freebie_radar.mcp_tools import TOOLS, ToolError, call_tool
from freebie_radar.vault import add_entry


def rpc(method, params=None, req_id=1):
    msg = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if req_id is not None:
        msg["id"] = req_id
    return handle_message(msg)


def call(name, arguments=None):
    resp = rpc("tools/call", {"name": name, "arguments": arguments or {}})
    return resp["result"]


def test_initialize_handshake_and_fallback():
    resp = rpc("initialize", {"protocolVersion": "2025-03-26"})
    result = resp["result"]
    assert result["protocolVersion"] == "2025-03-26"
    assert result["serverInfo"]["name"] == "freebie-radar-mcp"
    assert "never auto-register" in result["instructions"]
    resp = rpc("initialize", {"protocolVersion": "1999-01-01"})
    assert resp["result"]["protocolVersion"] == "2024-11-05"


def test_notification_no_reply_and_ping():
    assert rpc("notifications/initialized", req_id=None) is None
    assert rpc("ping")["result"] == {}


def test_tools_list_six_tools_with_schemas():
    tools = rpc("tools/list")["result"]["tools"]
    assert [t["name"] for t in tools] == [
        "list_offers", "search_offers", "claim_plan",
        "expiring", "update_check", "vault_status",
    ]
    assert all(t["inputSchema"]["type"] == "object" for t in tools)
    assert tools == TOOLS


def test_list_offers_filters():
    result = call("list_offers", {"category": "database", "no_card": True})
    assert not result["isError"]
    structured = result["structuredContent"]
    assert structured["count"] >= 1
    assert all(o["category"] == "database" and not o["card_required"]
               for o in structured["offers"])
    assert "official page" in result["content"][0]["text"]
    # binding filter: only offers reachable with email+github
    result = call("list_offers", {"has_bindings": ["email", "github"]})
    assert all(set(o["requires"]) <= {"email", "github"}
               for o in result["structuredContent"]["offers"])


def test_search_offers_real():
    result = call("search_offers", {"keyword": "vector"})
    ids = {o["id"] for o in result["structuredContent"]["offers"]}
    assert {"qdrant", "pinecone"} <= ids
    assert call("search_offers", {"keyword": "  "})["isError"]


def test_claim_plan_real():
    result = call("claim_plan", {"has_bindings": ["email", "github"],
                                 "owned": ["deepgram"]})
    assert not result["isError"]
    plan = result["structuredContent"]["plan_markdown"]
    assert result["structuredContent"]["count"] >= 1
    assert "Deepgram" not in plan
    assert "Claim each offer yourself" in plan


def test_expiring_real():
    result = call("expiring", {"within_days": 3650})
    assert result["structuredContent"]["count"] >= 1
    assert all("days_left" in o for o in result["structuredContent"]["offers"])


def test_update_check_offline_and_snapshot(tmp_path):
    result = call("update_check", {"offline": True})
    assert not result["isError"]
    assert result["structuredContent"]["total_offers"] >= 35
    assert "update report" in result["content"][0]["text"]
    # snapshot diff: empty snapshot -> everything added
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps({"offers": []}), encoding="utf-8")
    result = call("update_check", {"offline": True, "snapshot_path": str(snap)})
    assert len(result["structuredContent"]["diff"]["added"]) >= 35
    assert call("update_check", {"snapshot_path": str(tmp_path / "nope.json")})["isError"]


def test_vault_status_masked_only(tmp_path, monkeypatch):
    vault = tmp_path / "vault.json"
    soon = (date.today() + timedelta(days=5)).isoformat()
    add_entry(vault, "test-password", {
        "name": "Deepgram", "offer_id": "deepgram",
        "secret": "sk-super-secret-value-1234", "allowance": "$200",
        "expiry": soon, "keepalive_by": "", "note": ""})
    monkeypatch.setenv("FREEBIE_VAULT_PATH", str(vault))
    monkeypatch.setenv("FREEBIE_VAULT_PASSWORD", "test-password")
    result = call("vault_status", {"within_days": 30})
    assert not result["isError"]
    blob = json.dumps(result, ensure_ascii=False)
    assert "sk-super-secret-value-1234" not in blob  # plaintext never returned
    assert "****1234" in blob
    assert result["structuredContent"]["count"] == 1
    assert result["structuredContent"]["due"][0]["due_kind"] == "expiry"


def test_vault_status_no_password_and_no_vault(tmp_path, monkeypatch):
    vault = tmp_path / "vault.json"
    add_entry(vault, "pw", {"name": "X", "offer_id": "", "secret": "abcd1234",
                            "allowance": "", "expiry": "", "keepalive_by": "", "note": ""})
    monkeypatch.setenv("FREEBIE_VAULT_PATH", str(vault))
    monkeypatch.delenv("FREEBIE_VAULT_PASSWORD", raising=False)
    assert call("vault_status")["isError"]  # password never via arguments
    monkeypatch.setenv("FREEBIE_VAULT_PATH", str(tmp_path / "missing.json"))
    result = call("vault_status")
    assert not result["isError"] and result["structuredContent"]["count"] == 0


def test_unknown_tool_and_bad_bindings_are_errors_not_crashes():
    assert call("nope_tool")["isError"]
    assert call("list_offers", {"has_bindings": ["passport"]})["isError"]
    with pytest.raises(ToolError):
        call_tool("expiring", {"within_days": -1})


def test_stdio_full_chain():
    frames = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-03-26"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "expiring", "arguments": {"within_days": 30}}},
    ]
    stdin = io.StringIO("\n".join(json.dumps(f) for f in frames) + "\nnot-json\n")
    stdout = io.StringIO()
    assert serve(stdin=stdin, stdout=stdout) == 0
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [r.get("id") for r in replies] == [1, 2, 3, None]  # last = parse error
    assert replies[2]["result"]["isError"] is False
