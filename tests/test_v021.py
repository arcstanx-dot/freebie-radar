"""Keepalive/check-in/grab, setup, pure mode, Radar Live dashboard."""
import json
from datetime import date

import pytest

from freebie_radar.cli import main
from freebie_radar.core import (
    VALID_GRAB, VALID_KEEPALIVE, diary_report, load_offers, pure_offers,
    run_keepalive, setup_links, today_report, today_tasks, validate_offers,
)
from freebie_radar.web import dashboard_html, handle_api

TODAY = date(2026, 12, 17)


@pytest.fixture(scope="module")
def offers():
    return load_offers()


def test_keepalive_grab_schema(offers):
    assert len(offers) == 91
    assert all(o["keepalive"]["kind"] in VALID_KEEPALIVE for o in offers)
    assert all(o["grab"]["kind"] in VALID_GRAB for o in offers)
    by_id = {o["id"]: o for o in offers}
    assert by_id["manus"]["keepalive"]["kind"] == "daily-checkin"
    assert by_id["supabase"]["keepalive"]["kind"] == "weekly-ping"
    assert by_id["mongodb-atlas"]["keepalive"]["kind"] == "monthly-login"
    assert by_id["enzonic"]["keepalive"]["kind"] == "unknown"  # honest, not guessed
    assert by_id["tencent-tokenhub"]["grab"]["kind"] == "limited-time"
    assert by_id["claude-oss"]["grab"]["kind"] == "limited-quota"
    assert by_id["qdrant"]["health_check"]["auth"] == "api-key"
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], keepalive={"kind": "hourly", "note": ""})])
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], grab={"kind": "limited-time", "window": ""})])


def test_today_tasks_and_report(offers):
    entries = [{"name": "Qdrant Cloud Free", "offer_id": "qdrant", "secret": "x",
                "keepalive_by": "2026-12-18", "expiry": ""}]
    t = today_tasks(offers, entries, today=TODAY)
    # Owned set known (qdrant): today tasks are personal, not the full list.
    assert t["checkin"] == []
    assert [o["id"] for o in t["periodic"]] == ["qdrant"]
    discovery = today_tasks(offers, None, today=TODAY)
    assert [o["id"] for o in discovery["checkin"]] == ["manus", "poe-free"]
    assert {o["id"] for o in discovery["periodic"]} >= {"supabase", "qdrant", "mongodb-atlas"}
    assert t["vault_due"][0]["days_left"] == 1
    assert {o["id"] for o in t["grabs"]} >= {"tencent-tokenhub", "modelscope-amd"}
    report = today_report(offers, entries, today=TODAY)
    for marker in ("今日雷达", "今日签到", "周期保活", "抢额度窗口", "Qdrant",
                   "不自动登录"):
        assert marker in report
    diary = diary_report(offers, [], today=TODAY)
    assert "今日签到/保活/抢额度" in diary and "Manus" in diary


class _Resp:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_keepalive_official_api_only(offers):
    seen = {}

    def opener(req, timeout=None):
        seen["url"] = req.full_url
        seen["api_key"] = req.headers.get("Api-key")
        return _Resp()

    entries = [
        {"name": "Qdrant Cloud Free", "offer_id": "qdrant", "secret": "sekret-key",
         "health_url": "https://abc.cloud.qdrant.io/collections", "health_auth": "api-key"},
        {"name": "Manus", "offer_id": "manus", "secret": "nope"},
        {"name": "Qdrant no endpoint", "offer_id": "qdrant", "secret": "x"},
    ]
    result = run_keepalive(entries, offers, opener=opener)
    assert seen == {"url": "https://abc.cloud.qdrant.io/collections", "api_key": "sekret-key"}
    assert result["checked"][0]["ok"] is True
    assert {r["name"] for r in result["reminders"]} == {"Manus", "Qdrant no endpoint"}
    assert "sekret-key" not in json.dumps(result)  # secret never in report
    dry = run_keepalive(entries, offers, dry_run=True)
    assert dry["checked"][0]["ok"] is None
    # One bad entry fails alone; it must not abort the whole run.
    bad = run_keepalive([{"name": "Bad", "offer_id": "", "secret": "x",
                          "health_url": "http://evil.example.com/x"}], offers)
    assert bad["checked"][0]["ok"] is False


def test_pure_mode(offers):
    pure = pure_offers(offers, TODAY)
    assert 0 < len(pure) < len(offers)
    assert all(o["card_requirement"] == "none" and o["status"] == "verified" for o in pure)
    ids = {o["id"] for o in pure}
    assert "jules" not in ids and "oracle-always-free" not in ids
    assert "manus" in ids


def test_setup_links_and_cli(tmp_path, monkeypatch, capsys):
    links = setup_links(load_offers(), owned_ids=["manus"])
    assert "每日任务直达清单" in links and "https://manus.im" in links and "已领" in links
    monkeypatch.setenv("FREEBIE_VAULT_PASSWORD", "test-pw")
    vault = tmp_path / "vault.json"
    links_out = tmp_path / "daily-links.md"
    assert main(["setup", "--non-interactive", "--has", "email,github",
                 "--owned", "manus,qdrant", "--vault-path", str(vault),
                 "--links-out", str(links_out)]) == 0
    out = capsys.readouterr().out
    assert "已入金库" in out and "极致白嫖" in out and links_out.exists()
    assert main(["today", "--vault-path", str(vault)]) == 0
    assert "今日签到" in capsys.readouterr().out
    assert main(["keepalive", "--vault-path", str(vault), "--dry-run"]) == 0
    assert "保活报告" in capsys.readouterr().out
    assert main(["plan", "--pure"]) == 0
    assert "极致白嫖模式" in capsys.readouterr().out


def test_api_today_pure_validation(offers):
    status, payload = handle_api("/api/today", {}, offers, today=TODAY)
    assert status == 200 and payload["checkin"][0]["id"] == "manus"
    status, payload = handle_api("/api/offers", {"pure": ["1"]}, offers, today=TODAY)
    assert status == 200 and payload["count"] == len(pure_offers(offers, TODAY))
    assert handle_api("/api/offers", {"category": ["nope"]}, offers)[0] == 400
    assert handle_api("/api/offers", {"pure": ["maybe"]}, offers)[0] == 400
    assert handle_api("/api/today", {"within": ["9999"]}, offers)[0] == 400
    status, payload = handle_api("/api/stats", {}, offers, today=TODAY)
    assert payload["pure"] > 0 and payload["checkin"] == 2


def test_dashboard_radar_live():
    html = dashboard_html()
    for marker in ("Radar Live", "今日任务", "极致白嫖模式", "/api/today",
                   "prefers-reduced-motion", "sweep", "cardIn", "soonPulse",
                   "countUp", "Escape", "empty", "spinner"):
        assert marker in html
