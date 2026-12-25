"""Regression tests from the 2026-12-17 audit (gpt-6.1-sol + local review)."""
import base64
import hashlib
import hmac
import json
import urllib.error
from datetime import date

import pytest

from freebie_radar.cli import main
from freebie_radar.core import (
    build_plan, check_url, diff_offers, export_offers, filter_offers,
    load_offers, read_events, run_keepalive, share_post, validate_offers,
)
from freebie_radar.mcp_tools import ToolError, call_tool
from freebie_radar.vault import add_entry, load_vault, save_vault

TODAY = date(2026, 12, 17)


@pytest.fixture(scope="module")
def offers():
    return load_offers()


def test_no_card_excludes_unknown(offers):
    rows = filter_offers(offers, no_card=True)
    assert len(rows) == 69
    assert all(o["card_requirement"] == "none" for o in rows)
    plan = build_plan(offers, has_card=False)
    unknown_names = [o["name"] for o in offers
                     if o["card_requirement"] == "unknown"]
    assert unknown_names and not any(n in plan for n in unknown_names)


def test_wizard_all_no_means_no_bindings(offers):
    plan = build_plan(offers, has_card=False, has_bindings=set())
    assert "Deepgram" not in plan  # needs email


def test_vault_empty_password_and_bad_date(tmp_path):
    path = tmp_path / "vault.json"
    with pytest.raises(ValueError):
        save_vault(path, "", [])
    with pytest.raises(ValueError):
        add_entry(path, "pw", {"name": "X", "secret": "s", "expiry": "2026-02-30"})
    assert not path.exists()


def test_vault_tamper_rejected_and_atomic(tmp_path):
    path = tmp_path / "vault.json"
    add_entry(path, "pw", {"name": "X", "secret": "sekret", "expiry": "",
                           "keepalive_by": ""})
    assert load_vault(path, "pw")[0]["secret"] == "sekret"
    assert not list(tmp_path.glob("*.tmp"))
    payload = json.loads(path.read_text())
    blob = payload["blob"]
    if blob["cipher"].startswith("stdlib"):
        blob["mac"] = "0" * 64
    else:
        blob["ciphertext"] = blob["ciphertext"][:-4] + "AAAA"
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError):
        load_vault(path, "pw")


def test_vault_v1_legacy_still_decrypts(tmp_path):
    # Hand-build a v1 stdlib blob (single key for stream+MAC).
    salt, nonce = b"\x01" * 16, b"\x02" * 16
    key = hashlib.pbkdf2_hmac("sha256", b"pw", salt, 600_000, dklen=32)
    plain = json.dumps([{"name": "Old", "secret": "s"}]).encode()
    stream = b""
    counter = 0
    while len(stream) < len(plain):
        stream += hmac.new(key, nonce + counter.to_bytes(4, "big"),
                           hashlib.sha256).digest()
        counter += 1
    ct = bytes(a ^ b for a, b in zip(plain, stream))
    blob = {"cipher": "stdlib-hmac-stream(pbkdf2-sha256) - prefer freebie-radar[vault]",
            "salt": salt.hex(), "nonce": nonce.hex(),
            "ciphertext": base64.b64encode(ct).decode(),
            "mac": hmac.new(key, b"mac" + nonce + ct, hashlib.sha256).hexdigest()}
    path = tmp_path / "vault.json"
    path.write_text(json.dumps({"version": 1, "blob": blob}))
    assert load_vault(path, "pw")[0]["name"] == "Old"


def test_vault_malformed_friendly(tmp_path):
    path = tmp_path / "vault.json"
    path.write_text("{not json")
    with pytest.raises(ValueError):
        load_vault(path, "pw")
    path.write_text(json.dumps({"blob": {"cipher": "rot13", "salt": "00",
                                         "nonce": "00", "ciphertext": "",
                                         "mac": ""}}))
    with pytest.raises(ValueError):
        load_vault(path, "pw")


def test_health_url_host_parsing(offers):
    for url in ("http://localhost.evil.example/x",
                "http://127.0.0.1.evil.example/x",
                "https://user:pass@example.com/x"):
        result = run_keepalive(
            [{"name": "B", "offer_id": "", "secret": "sekret",
              "health_url": url, "health_auth": "bearer"}], offers)
        assert result["checked"][0]["ok"] is False
        assert "sekret" not in json.dumps(result)


def test_health_secret_newline_rejected_not_leaked(offers):
    secret = "abc\r\nInjected: 1"
    result = run_keepalive(
        [{"name": "B", "offer_id": "", "secret": secret,
          "health_url": "https://example.com/x", "health_auth": "bearer"}],
        offers)
    assert result["checked"][0]["ok"] is False
    assert "Injected" not in json.dumps(result)


def test_redirect_never_forwards_credentials():
    import urllib.request

    from freebie_radar.core import _NoCredentialRedirect

    handler = _NoCredentialRedirect()
    req = urllib.request.Request("https://a.example/x",
                                 headers={"Authorization": "Bearer s"})
    with pytest.raises(ValueError):
        handler.redirect_request(req, None, 302, "Found", {},
                                 "https://b.example/x")
    with pytest.raises(ValueError):
        handler.redirect_request(req, None, 302, "Found", {},
                                 "http://a.example/x")


class _Resp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_check_url_head_fallback_and_restricted():
    def opener(req, timeout=None):
        if req.get_method() == "HEAD":
            raise urllib.error.HTTPError(req.full_url, 405, "no", {}, None)
        return _Resp()

    assert check_url("https://example.com", opener=opener) == (True, "200")

    def blocked(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 403, "no", {}, None)

    ok, detail = check_url("https://example.com", opener=blocked)
    assert ok and "403" in detail


def test_diff_detects_removed_optional_field(offers):
    old = [dict(offers[0], health_check={"method": "GET"})]
    new = [dict(offers[0])]
    assert diff_offers(old, new)["changed"][0]["fields"] == ["health_check"]


def test_read_events_skips_torn_line(tmp_path):
    path = tmp_path / "events.jsonl"
    path.write_text('{"date": "2026-12-17", "type": "added", "id": "x"}\n'
                    '{"date": "2026-12-17", "type": "add\n')
    assert len(read_events(path)) == 1


def test_share_post_honest_dates_and_verified_only(offers):
    post = share_post(offers, "no-card", today=date(2027, 1, 1))
    assert "2027-01-01 生成" in post and "2027-01-01 核验" not in post
    assert "核验 2026-12-" in post


def test_csv_formula_injection(offers):
    evil = [dict(offers[0], name="=cmd|' /C calc'!A0", allowance="+2+2")]
    csv_text = export_offers(evil, "csv", today=TODAY)
    assert "'=cmd" in csv_text and "'+2+2" in csv_text


def test_validate_types(offers):
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], requires="email")])
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], card_required="no")])
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], health_check="https://x")])


def test_mcp_bool_and_category_validation():
    with pytest.raises(ToolError):
        call_tool("claim_plan", {"has_card": "false"})
    with pytest.raises(ToolError):
        call_tool("update_check", {"offline": "false"})
    with pytest.raises(ToolError):
        call_tool("list_offers", {"category": "nope"})
    with pytest.raises(ToolError):
        call_tool("claim_plan", {"owned": ["no-such-id"]})


def test_cli_friendly_errors_and_expiring(capsys):
    assert main(["--data", "/nonexistent/offers.json", "list"]) == 2
    assert "找不到文件" in capsys.readouterr().err
    assert main(["expiring", "--within", "-1"]) == 2


def test_setup_non_interactive_requires_password_env(tmp_path, monkeypatch):
    monkeypatch.delenv("FREEBIE_VAULT_PASSWORD", raising=False)
    rc = main(["setup", "--non-interactive", "--has", "email",
               "--owned", "manus", "--vault-path", str(tmp_path / "v.json"),
               "--links-out", str(tmp_path / "links.md")])
    assert rc == 2


def test_setup_persists_bindings_for_plan(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("FREEBIE_VAULT_PASSWORD", "test-pw")
    vault = tmp_path / "vault.json"
    assert main(["setup", "--non-interactive", "--has", "email",
                 "--owned", "manus", "--vault-path", str(vault),
                 "--links-out", str(tmp_path / "links.md")]) == 0
    config = json.loads((tmp_path / "config.json").read_text())
    assert config == {"bindings": ["email"], "owned": ["manus"]}
    capsys.readouterr()
    assert main(["plan", "--vault-path", str(vault)]) == 0
    out = capsys.readouterr()
    assert "setup 保存的绑定条件" in out.err
    assert "腾讯 TokenHub" not in out.out  # needs phone + real-name
