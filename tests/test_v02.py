import json
from datetime import date

import pytest

from freebie_radar.cli import main, wizard_answers
from freebie_radar.core import (
    append_events, diary_report, export_offers, load_offers, read_events,
    score_offer, share_post, validate_offers, weekly_report,
)
from freebie_radar.web import dashboard_html, handle_api

TODAY = date(2026, 12, 17)


@pytest.fixture(scope="module")
def offers():
    return load_offers()


def test_card_requirement_enum(offers):
    assert all(o["card_requirement"] in
               {"none", "card-required", "preauth", "auto-renew", "overage", "unknown"}
               for o in offers)
    assert sum(1 for o in offers if o["card_requirement"] == "none") >= 30
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], card_requirement="free-forever")])
    with pytest.raises(ValueError):
        validate_offers([dict(offers[0], card_required=True, card_requirement="none")])


def test_score_ranking_reasons(offers):
    no_card = next(o for o in offers if o["card_requirement"] == "none")
    score, reasons = score_offer(no_card, has_bindings=set(no_card["requires"]), today=TODAY)
    assert score >= 60 and "免绑卡" in reasons and "绑定已齐" in reasons
    card = next(o for o in offers if o["card_requirement"] == "card-required")
    cscore, creasons = score_offer(card, has_bindings=set(), today=TODAY)
    assert cscore < score and "需绑卡" in creasons


def test_export_formats(offers):
    data = json.loads(export_offers(offers, "json", today=TODAY))
    assert data["count"] == len(offers)
    csv_text = export_offers(offers, "csv", today=TODAY)
    assert csv_text.splitlines()[0].startswith("id,name,category")
    assert len(csv_text.splitlines()) == len(offers) + 1
    rss = export_offers(offers, "rss", today=TODAY)
    assert "<rss" in rss and offers[0]["name"] in rss
    with pytest.raises(ValueError):
        export_offers(offers, "yaml")


def test_events_and_weekly_diary(tmp_path, offers):
    path = tmp_path / "events.jsonl"
    diff = {"added": [offers[0]["id"]], "removed": [],
            "changed": [{"id": offers[1]["id"], "fields": ["allowance"]}]}
    assert append_events(path, diff, today=TODAY) == 2
    events = read_events(path)
    assert [e["type"] for e in events] == ["added", "changed"]
    weekly = weekly_report(offers, events, today=TODAY)
    assert "数据周报" in weekly and offers[0]["name"] in weekly and "免绑卡精选" in weekly
    diary = diary_report(offers, events, today=TODAY)
    assert "雷达日记 2026-12-17" in diary and offers[0]["name"] in diary
    assert "明日关注" in diary and "临期通报" in diary
    empty = diary_report(offers, [], today=TODAY)
    assert "无变化" in empty  # honest when nothing changed


def test_share_post(offers):
    post = share_post(offers, "no-card", today=TODAY)
    assert "不用绑卡" in post and "https://" in post
    exp = share_post(offers, "expiring", today=TODAY)
    assert "30 天内截止" in exp
    with pytest.raises(ValueError):
        share_post(offers, "spam")


def test_api_endpoints(offers):
    status, payload = handle_api("/api/offers", {"no_card": ["1"]}, offers, today=TODAY)
    assert status == 200 and payload["count"] > 0
    assert all(not o["card_required"] for o in payload["offers"])
    assert payload["offers"][0]["score"] >= payload["offers"][-1]["score"]
    status, payload = handle_api("/api/stats", {}, offers, today=TODAY)
    assert status == 200 and payload["total"] == len(offers) and payload["no_card"] >= 30
    status, payload = handle_api("/api/expiring", {"within": ["30"]}, offers, today=TODAY)
    assert status == 200 and payload["count"] >= 1
    status, payload = handle_api("/api/plan", {"has": ["email,github"]}, offers, today=TODAY)
    assert status == 200 and "score" in payload["plan_markdown"]
    status, payload = handle_api("/api/events", {}, offers,
                                 events=[{"date": "2026-12-17", "type": "added",
                                          "id": offers[0]["id"]}], today=TODAY)
    assert status == 200 and payload["events"][0]["name"] == offers[0]["name"]
    # parameter validation -> error JSON
    assert handle_api("/api/offers", {"has": ["passport"]}, offers)[0] == 400
    assert handle_api("/api/expiring", {"within": ["abc"]}, offers)[0] == 400
    assert handle_api("/api/nope", {}, offers)[0] == 404


def test_dashboard_html():
    html = dashboard_html()
    for marker in ("白嫖雷达", "实时通报", "/api/offers", "生成我的领取清单", "只看免绑卡"):
        assert marker in html


def test_wizard_logic():
    bindings, has_card = wizard_answers({"email": "y", "github": "是", "phone": "n"})
    assert bindings == {"email", "github"} and has_card is False
    bindings, has_card = wizard_answers({"bank-card": "yes"})
    assert has_card is True


def test_cli_new_commands(capsys, tmp_path):
    assert main(["export", "--format", "csv", "--no-card"]) == 0
    assert "card_requirement" in capsys.readouterr().out
    assert main(["weekly", "--events", str(tmp_path / "none.jsonl")]) == 0
    assert "数据周报" in capsys.readouterr().out
    assert main(["diary", "--events", str(tmp_path / "none.jsonl")]) == 0
    assert "雷达日记" in capsys.readouterr().out
    assert main(["share", "--kind", "expiring"]) == 0
    assert "截止" in capsys.readouterr().out
