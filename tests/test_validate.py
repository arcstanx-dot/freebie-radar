"""validate command / audit_offers: collect-all data quality report."""
import copy
import json
from datetime import date

from freebie_radar.cli import main
from freebie_radar.core import audit_offers, load_offers

TODAY = date(2026, 12, 23)


def _offer(**over):
    base = {
        "id": "demo", "name": "Demo", "category": "cloud",
        "url": "https://example.com/pricing", "allowance": "free tier",
        "card_required": False, "card_requirement": "none",
        "region": "global", "eligibility": "new account", "deadline": None,
        "keepalive": {"kind": "none", "note": ""},
        "grab": {"kind": "none", "window": ""},
        "verified_date": "2026-12-20", "status": "verified",
        "notes": "n", "requires": ["email"],
    }
    base.update(over)
    return base


def test_real_dataset_has_no_errors():
    issues = audit_offers(load_offers(), today=TODAY)
    assert [i for i in issues if i["level"] == "error"] == []
    # firebase-firestore / firebase-hosting share one pricing URL: warning only
    assert any(i["code"] == "duplicate-url" for i in issues)


def test_collects_all_errors_not_first_only():
    bad = [
        _offer(id="Bad ID!", url="http://insecure.example", status="maybe"),
        _offer(id="demo", card_required=True),  # card contradiction
        _offer(id="demo", url="https://example.com/other"),  # duplicate id
        {"id": "half"},  # missing fields, must not crash the rest
        "not-an-object",
    ]
    issues = audit_offers(bad, today=TODAY)
    codes = {i["code"] for i in issues if i["level"] == "error"}
    assert {"bad-id", "non-https-url", "bad-status", "duplicate-id",
            "card-contradiction", "missing-fields", "not-an-object"} <= codes


def test_stale_expired_future_and_unknown_category_warn():
    offers = [
        _offer(id="old", verified_date="2026-11-01"),
        _offer(id="gone", url="https://example.com/gone", deadline="2026-12-01"),
        _offer(id="future", url="https://example.com/f", verified_date="2027-01-01"),
        _offer(id="typo", url="https://example.com/t", category="clodu"),
    ]
    issues = audit_offers(offers, today=TODAY, stale_days=30)
    by_id = {i["offer_id"]: i["code"] for i in issues}
    assert by_id == {"old": "stale-verification", "gone": "expired-listed",
                     "future": "verified-in-future", "typo": "unknown-category"}
    assert all(i["level"] == "warning" for i in issues)
    # a wider stale threshold clears the stale warning
    fresh = audit_offers(offers[:1], today=TODAY, stale_days=90)
    assert fresh == []


def test_cli_validate_exit_codes(tmp_path, capsys):
    good = tmp_path / "offers.json"
    good.write_text(json.dumps({"offers": [_offer()]}), encoding="utf-8")
    assert main(["--data", str(good), "validate"]) == 0
    assert "0 errors · 0 warnings" in capsys.readouterr().out

    stale = tmp_path / "stale.json"
    stale.write_text(json.dumps(
        {"offers": [_offer(verified_date="2026-01-01")]}), encoding="utf-8")
    assert main(["--data", str(stale), "validate"]) == 0  # warning only
    assert main(["--data", str(stale), "validate", "--strict"]) == 1
    capsys.readouterr()

    assert main(["--data", str(stale), "validate", "--format", "json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["offers"] == 1 and report["warnings"] == 1
    assert report["issues"][0]["code"] == "stale-verification"

    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    assert main(["--data", str(broken), "validate"]) == 1

    invalid = tmp_path / "invalid.json"
    bad = copy.deepcopy(_offer())
    bad["status"] = "nope"
    invalid.write_text(json.dumps({"offers": [bad]}), encoding="utf-8")
    assert main(["--data", str(invalid), "validate"]) == 1
