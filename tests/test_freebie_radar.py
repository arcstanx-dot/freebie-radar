from datetime import date

import pytest

from freebie_radar.cli import main
from freebie_radar.core import (
    build_plan, expiring_offers, filter_offers, load_offers, search_offers,
    validate_offers,
)


@pytest.fixture(scope="module")
def offers():
    return load_offers()


def test_seed_data_schema_valid(offers):
    validate_offers(offers)
    assert len(offers) >= 35
    cats = {o["category"] for o in offers}
    assert {"ai-api", "cloud", "database", "devtools"} <= cats


def test_no_personal_data_in_seed(offers):
    blob = str(offers).lower()
    for forbidden in ("arcstan", "gmail.com", "workers.dev", "@im.wechat"):
        assert forbidden not in blob


def test_list_filter_no_card(offers):
    rows = filter_offers(offers, category="ai-api", no_card=True)
    assert rows and all(not o["card_required"] for o in rows)
    assert all(o["category"] == "ai-api" for o in rows)


def test_search(offers):
    rows = search_offers(offers, "vector")
    assert {o["id"] for o in rows} >= {"qdrant", "pinecone"}
    assert search_offers(offers, "nonexistent-keyword-xyz") == []


def test_expiring(offers):
    rows = expiring_offers(offers, within_days=30, today=date(2026, 12, 17))
    ids = {o["id"] for o in rows}
    assert "modelscope-amd" in ids
    assert all(o["days_left"] <= 30 for o in rows)


def test_plan_excludes_card_and_owned(offers):
    plan = build_plan(offers, has_card=False, owned={"deepgram"})
    assert "Deepgram" not in plan
    assert "Oracle Cloud" not in plan  # card required
    assert "Claim each offer yourself" in plan
    plan_card = build_plan(offers, has_card=True)
    assert "Oracle Cloud" in plan_card


def test_cli_commands(capsys):
    assert main(["list", "--category", "database"]) == 0
    assert "Supabase" in capsys.readouterr().out
    assert main(["search", "credit"]) == 0
    assert main(["check", "--offline"]) == 0
    assert "schema valid" in capsys.readouterr().out
    assert main(["plan", "--owned", "deepgram,supabase"]) == 0
    assert "Freebie claim plan" in capsys.readouterr().out
    assert main(["expiring", "--within", "3650"]) == 0


def test_packaged_data_matches_repo_data():
    import json
    from importlib.resources import files
    from pathlib import Path

    packaged = json.loads(
        (files("freebie_radar") / "data" / "offers.json").read_text(encoding="utf-8")
    )
    repo = Path(__file__).resolve().parents[1] / "data" / "offers.json"
    if repo.exists():
        assert packaged == json.loads(repo.read_text(encoding="utf-8"))


def test_validate_rejects_bad_status(offers):
    bad = [dict(offers[0], status="definitely-real")]
    with pytest.raises(ValueError):
        validate_offers(bad)


def test_binding_filter(offers):
    rows = filter_offers(offers, has_bindings={"email", "github"})
    assert rows and all(set(o["requires"]) <= {"email", "github"} for o in rows)
    assert not any("phone" in o["requires"] for o in rows)
    plan = build_plan(offers, has_bindings={"email"})
    assert "Requires binding:" in plan
    assert "腾讯 TokenHub" not in plan  # needs phone + real-name


def test_diff_offers(offers):
    from freebie_radar.core import diff_offers

    new = [dict(o) for o in offers[1:]] + [dict(offers[0], id="brand-new")]
    new[0] = dict(new[0], allowance="changed allowance")
    d = diff_offers(offers, new)
    assert d["added"] == ["brand-new"]
    assert d["removed"] == [offers[0]["id"]]
    assert d["changed"] and "allowance" in d["changed"][0]["fields"]


def test_vault_roundtrip(tmp_path):
    from freebie_radar.vault import add_entry, expiring_entries, load_vault, mask

    path = tmp_path / "vault.json"
    entry = {"name": "Demo", "offer_id": "deepgram", "secret": "sk-test-12345678",
             "allowance": "$200", "expiry": "2026-12-25", "keepalive_by": "", "note": ""}
    add_entry(path, "user-set-password", entry)
    assert "sk-test" not in path.read_text()  # encrypted at rest
    loaded = load_vault(path, "user-set-password")
    assert loaded[0]["secret"] == "sk-test-12345678"
    assert mask(loaded[0]["secret"]) == "****5678"
    with pytest.raises(ValueError):
        load_vault(path, "wrong-password")
    due = expiring_entries(loaded, within_days=30, today=date(2026, 12, 17))
    assert due and due[0]["due_kind"] == "expiry" and due[0]["days_left"] == 8
