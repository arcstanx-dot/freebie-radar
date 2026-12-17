"""Core logic: load, filter, search, plan and expiry checks over offers.json.

Red lines: this tool only discovers and organises official public free
tiers/credits/perks. It never registers accounts, bypasses captchas,
farms multiple accounts, uses fake identities, or fills in personal
information. Claiming always happens by the user on the official page.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import date, datetime
from pathlib import Path

REQUIRED_FIELDS = {
    "id", "name", "category", "url", "allowance", "card_required",
    "region", "eligibility", "deadline", "keepalive", "verified_date",
    "status", "notes", "requires", "card_requirement",
}
VALID_STATUS = {"verified", "conditional", "unverified"}
VALID_BINDINGS = {"email", "phone", "real-name", "bank-card", "github", "google", "student"}
# Fine-grained card labels: none / card required / pre-authorisation hold /
# auto-renews into paid / overage billing risk / not confirmed yet.
VALID_CARD_REQUIREMENT = {"none", "card-required", "preauth", "auto-renew", "overage", "unknown"}


def default_data_path() -> Path:
    # Packaged data first (works from a wheel install anywhere),
    # then repo layout (data/offers.json at project root).
    try:
        from importlib.resources import files

        packaged = Path(str(files("freebie_radar") / "data" / "offers.json"))
        if packaged.exists():
            return packaged
    except Exception:
        pass
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "data" / "offers.json"
        if candidate.exists():
            return candidate
    return Path.cwd() / "data" / "offers.json"


def load_offers(path: str | Path | None = None) -> list[dict]:
    data = json.loads(Path(path or default_data_path()).read_text(encoding="utf-8"))
    offers = data["offers"]
    validate_offers(offers)
    return offers


def validate_offers(offers: list[dict]) -> None:
    seen: set[str] = set()
    for offer in offers:
        missing = REQUIRED_FIELDS - offer.keys()
        if missing:
            raise ValueError(f"{offer.get('id', '?')}: missing fields {sorted(missing)}")
        if offer["id"] in seen:
            raise ValueError(f"duplicate id: {offer['id']}")
        seen.add(offer["id"])
        if offer["status"] not in VALID_STATUS:
            raise ValueError(f"{offer['id']}: bad status {offer['status']}")
        if not str(offer["url"]).startswith("https://"):
            raise ValueError(f"{offer['id']}: url must be https")
        if offer["card_requirement"] not in VALID_CARD_REQUIREMENT:
            raise ValueError(f"{offer['id']}: bad card_requirement {offer['card_requirement']}")
        if offer["card_required"] and offer["card_requirement"] == "none":
            raise ValueError(f"{offer['id']}: card_required but card_requirement=none")
        bad = set(offer["requires"]) - VALID_BINDINGS
        if bad:
            raise ValueError(f"{offer['id']}: bad bindings {sorted(bad)}")
        if offer["deadline"]:
            date.fromisoformat(offer["deadline"])
        date.fromisoformat(offer["verified_date"])


def filter_offers(offers, category=None, no_card=False, status=None, has_bindings=None):
    out = offers
    if category:
        out = [o for o in out if o["category"] == category]
    if no_card:
        out = [o for o in out if not o["card_required"]]
    if status:
        out = [o for o in out if o["status"] == status]
    if has_bindings is not None:
        out = [o for o in out if set(o["requires"]) <= set(has_bindings)]
    return out


def search_offers(offers, keyword: str):
    kw = keyword.lower()
    return [
        o for o in offers
        if kw in o["name"].lower()
        or kw in o["category"].lower()
        or kw in o["allowance"].lower()
        or kw in o["notes"].lower()
    ]


def expiring_offers(offers, within_days: int = 30, today: date | None = None):
    today = today or date.today()
    out = []
    for o in offers:
        if not o["deadline"]:
            continue
        days = (date.fromisoformat(o["deadline"]) - today).days
        if days <= within_days:
            out.append({**o, "days_left": days})
    return sorted(out, key=lambda o: o["days_left"])


def build_plan(offers, has_card: bool = False, owned: set[str] | None = None,
               categories: list[str] | None = None,
               has_bindings: set[str] | None = None) -> str:
    owned = owned or set()
    picks = [o for o in offers if o["id"] not in owned]
    if not has_card:
        picks = [o for o in picks if not o["card_required"]]
    if categories:
        picks = [o for o in picks if o["category"] in categories]
    if has_bindings is not None:
        picks = [o for o in picks if set(o["requires"]) <= set(has_bindings)]
    ranked = ranked_offers(picks, has_bindings=has_bindings)
    lines = [
        "# Freebie claim plan",
        "",
        f"Generated {datetime.now().date().isoformat()} · {len(ranked)} offers · "
        f"{'card available' if has_card else 'no-card only'} · ranked by eligibility score",
        "",
        "> Claim each offer yourself on the official page. This tool never "
        "registers accounts or fills in personal information.",
        "",
    ]
    for o in ranked:
        deadline = f" · deadline {o['deadline']}" if o["deadline"] else ""
        lines.append(f"- [ ] **{o['name']}** [{o['category']}] — {o['allowance']} "
                     f"(score {o['score']}: {'; '.join(o['reasons'])}{deadline})")
        lines.append(f"  - Official: {o['url']}")
        lines.append(f"  - Eligibility: {o['eligibility']} · Keepalive: {o['keepalive']}")
        lines.append(f"  - Requires binding: {', '.join(o['requires'])}")
    lines.append("")
    return "\n".join(lines)


def check_url(url: str, timeout: float = 8.0) -> tuple[bool, str]:
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "freebie-radar/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return True, str(resp.status)
    except Exception as exc:  # network errors are data, not crashes
        return False, f"{type(exc).__name__}: {exc}"


def diff_offers(old: list[dict], new: list[dict]) -> dict:
    """Identify added / removed / changed entries between two snapshots."""
    old_by = {o["id"]: o for o in old}
    new_by = {o["id"]: o for o in new}
    changed = []
    for oid in sorted(old_by.keys() & new_by.keys()):
        fields = [f for f in new_by[oid] if old_by[oid].get(f) != new_by[oid].get(f)]
        if fields:
            changed.append({"id": oid, "fields": fields})
    return {
        "added": sorted(new_by.keys() - old_by.keys()),
        "removed": sorted(old_by.keys() - new_by.keys()),
        "changed": changed,
    }


def update_report(offers, link_results=None, snapshot=None, today=None) -> str:
    """Markdown diff/health report: dead links, expiring, expired, changes."""
    today = today or date.today()
    lines = [f"# FreebieRadar update report {today.isoformat()}", ""]
    if link_results is not None:
        bad = [(o, d) for o, (ok, d) in link_results if not ok]
        lines.append(f"## Links: {len(link_results) - len(bad)}/{len(link_results)} reachable")
        for o, detail in bad:
            lines.append(f"- FAIL {o['name']} {o['url']} ({detail})")
        lines.append("")
    expired = [o for o in offers if o["deadline"] and date.fromisoformat(o["deadline"]) < today]
    lines.append(f"## Expired entries: {len(expired)}")
    lines += [f"- {o['name']} deadline {o['deadline']}" for o in expired]
    lines.append("")
    soon = expiring_offers(offers, within_days=30, today=today)
    lines.append("## Expiring within 30 days")
    lines += [f"- {o['name']}: {o['deadline']} ({o['days_left']} days left)" for o in soon]
    lines.append("")
    if snapshot is not None:
        d = diff_offers(snapshot, offers)
        lines.append("## Changes vs snapshot")
        lines.append(f"- added: {', '.join(d['added']) or 'none'}")
        lines.append(f"- removed: {', '.join(d['removed']) or 'none'}")
        for c in d["changed"]:
            lines.append(f"- changed: {c['id']} ({', '.join(c['fields'])})")
        if not d["changed"]:
            lines.append("- changed: none")
    return "\n".join(lines) + "\n"


# --- eligibility scoring -------------------------------------------------

_CARD_SCORE = {"none": 25, "unknown": 8, "overage": 5, "preauth": 2,
               "card-required": 0, "auto-renew": 0}
_CARD_REASON = {"none": "免绑卡", "unknown": "绑卡要求未确认", "overage": "注意超额计费",
                "preauth": "需预授权", "card-required": "需绑卡", "auto-renew": "注意自动续费"}


def score_offer(offer, has_bindings=None, today=None):
    """0-100 eligibility score + human reasons. Deterministic, no guessing."""
    today = today or date.today()
    reasons, score = [], 0
    score += {"verified": 20, "conditional": 10, "unverified": 0}[offer["status"]]
    if offer["status"] == "verified":
        reasons.append("已核验")
    cr = offer.get("card_requirement", "unknown")
    score += _CARD_SCORE.get(cr, 8)
    reasons.append(_CARD_REASON.get(cr, cr))
    req = set(offer["requires"])
    if has_bindings is not None:
        have = req & set(has_bindings)
        score += round(30 * len(have) / len(req)) if req else 30
        missing = sorted(req - set(has_bindings))
        reasons.append("绑定已齐" if not missing else f"还缺绑定: {','.join(missing)}")
    else:
        score += max(0, 15 - 2 * len(req))
        reasons.append(f"需绑定: {','.join(sorted(req)) or '无'}")
    if offer["deadline"]:
        days = (date.fromisoformat(offer["deadline"]) - today).days
        if days < 0:
            score -= 50; reasons.append("已过期")
        elif days <= 7:
            score += 25; reasons.append(f"仅剩{days}天")
        elif days <= 30:
            score += 18; reasons.append(f"{days}天内截止")
        elif days <= 90:
            score += 8; reasons.append(f"截止 {offer['deadline']}")
    else:
        score += 5; reasons.append("无截止日期")
    return max(0, min(100, score)), reasons


def ranked_offers(offers, has_bindings=None, today=None):
    rows = []
    for o in offers:
        score, reasons = score_offer(o, has_bindings=has_bindings, today=today)
        rows.append({**o, "score": score, "reasons": reasons})
    return sorted(rows, key=lambda o: (-o["score"], o["name"]))


# --- export / weekly / share ---------------------------------------------

_EXPORT_FIELDS = ["id", "name", "category", "url", "allowance", "card_required",
                  "card_requirement", "region", "eligibility", "deadline",
                  "keepalive", "verified_date", "status", "requires", "notes"]


def export_offers(offers, fmt: str = "json", today=None) -> str:
    today = today or date.today()
    if fmt == "json":
        return json.dumps({"generated": today.isoformat(), "count": len(offers),
                           "offers": offers}, ensure_ascii=False, indent=2) + "\n"
    if fmt == "csv":
        import csv, io
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=_EXPORT_FIELDS, extrasaction="ignore")
        w.writeheader()
        for o in offers:
            w.writerow({**o, "requires": ";".join(o["requires"])})
        return buf.getvalue()
    if fmt == "rss":
        from email.utils import format_datetime
        from xml.sax.saxutils import escape
        items = []
        for o in offers:
            pub = format_datetime(datetime.fromisoformat(o["verified_date"]))
            desc = (f"{o['allowance']} · card: {o['card_requirement']} · "
                    f"status: {o['status']}" + (f" · deadline {o['deadline']}" if o["deadline"] else ""))
            items.append(f"    <item><title>{escape(o['name'])} ({escape(o['category'])})</title>"
                         f"<link>{escape(o['url'])}</link><guid>{escape(o['id'])}</guid>"
                         f"<pubDate>{pub}</pubDate><description>{escape(desc)}</description></item>")
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
                f"<title>FreebieRadar 白嫖雷达</title><link>https://github.com/arcstanx-dot/freebie-radar</link>"
                f"<description>Official free tiers/credits, verified {today.isoformat()}</description>\n"
                + "\n".join(items) + "\n</channel></rss>\n")
    raise ValueError(f"unknown export format: {fmt} (use json/csv/rss)")


def append_events(path, diff: dict, today=None) -> int:
    """Append update-diff events to a local JSONL log. Returns count."""
    today = (today or date.today()).isoformat()
    rows = ([{"date": today, "type": "added", "id": i} for i in diff["added"]]
            + [{"date": today, "type": "removed", "id": i} for i in diff["removed"]]
            + [{"date": today, "type": "changed", "id": c["id"], "fields": c["fields"]}
               for c in diff["changed"]])
    if rows:
        with open(path, "a", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(rows)


def read_events(path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def weekly_report(offers, events=None, today=None) -> str:
    today = today or date.today()
    from datetime import timedelta
    since = today - timedelta(days=7)
    recent = [e for e in (events or []) if date.fromisoformat(e["date"]) >= since]
    by_id = {o["id"]: o for o in offers}
    soon = expiring_offers(offers, within_days=30, today=today)
    expired = [o for o in offers if o["deadline"] and date.fromisoformat(o["deadline"]) < today]
    picks = [o for o in ranked_offers(offers, today=today)
             if o["card_requirement"] == "none"][:8]
    lines = [f"# 📡 白嫖雷达数据周报 {today.isoformat()}", "",
             f"库内 {len(offers)} 条 · 免绑卡 {sum(1 for o in offers if o['card_requirement']=='none')} 条 · "
             f"已核验 {sum(1 for o in offers if o['status']=='verified')} 条", "",
             "## 本周变化"]
    if recent:
        for e in recent:
            name = by_id.get(e["id"], {}).get("name", e["id"])
            lines.append(f"- {e['date']} {e['type']}: {name}"
                         + (f" ({', '.join(e['fields'])})" if e.get("fields") else ""))
    else:
        lines.append("- 本周无记录变化（update --events 积累事件后自动生成）")
    lines += ["", "## 30 天内截止，别错过"]
    lines += [f"- **{o['name']}** {o['deadline']}（剩 {o['days_left']} 天）{o['url']}"
              for o in soon if o["days_left"] >= 0] or ["- 无"]
    lines += ["", "## 已过期"]
    lines += [f"- {o['name']}（{o['deadline']}）" for o in expired] or ["- 无"]
    lines += ["", "## 免绑卡精选"]
    lines += [f"- **{o['name']}** — {o['allowance']}（评分 {o['score']}）{o['url']}" for o in picks]
    lines += ["", "> 领取由你本人在官方页面完成；额度以官方为准。"]
    return "\n".join(lines) + "\n"


def share_post(offers, kind: str = "no-card", today=None) -> str:
    today = today or date.today()
    if kind == "expiring":
        rows = [o for o in expiring_offers(offers, 30, today) if o["days_left"] >= 0]
        title = f"⏰ 这些免费权益 30 天内截止（{today.isoformat()}）"
        body = [f"{i}. **{o['name']}** — {o['allowance']}，{o['deadline']} 截止（剩 {o['days_left']} 天）\n   {o['url']}"
                for i, o in enumerate(rows, 1)] or ["暂无临期条目。"]
    elif kind == "no-card":
        rows = [o for o in ranked_offers(offers, today=today) if o["card_requirement"] == "none"][:10]
        title = f"🎁 不用绑卡的免费权益精选（{today.isoformat()} 核验）"
        body = [f"{i}. **{o['name']}** — {o['allowance']}（需绑定: {','.join(o['requires'])}）\n   {o['url']}"
                for i, o in enumerate(rows, 1)]
    else:
        raise ValueError(f"unknown share kind: {kind} (use no-card/expiring)")
    return "\n".join([f"# {title}", ""] + body + ["",
             "数据来自开源项目 FreebieRadar 白嫖雷达，全部官方链接、标注绑卡与截止。",
             "领取请在官方页面本人完成，额度以官方为准。"]) + "\n"


def diary_report(offers, events=None, today=None) -> str:
    """Daily radar diary: today's changes, deadlines, picks, tomorrow watch."""
    from datetime import timedelta
    today = today or date.today()
    by_id = {o["id"]: o for o in offers}
    todays = [e for e in (events or []) if e["date"] == today.isoformat()]
    soon = [o for o in expiring_offers(offers, 30, today) if o["days_left"] >= 0]
    urgent = [o for o in soon if o["days_left"] <= 7]
    expired = [o for o in offers if o["deadline"] and date.fromisoformat(o["deadline"]) < today]
    picks = [o for o in ranked_offers(offers, today=today)
             if o["card_requirement"] == "none"][:5]
    tomorrow = today + timedelta(days=1)
    watch = [o for o in offers if o["deadline"] == tomorrow.isoformat()]
    def fmt(e):
        name = by_id.get(e["id"], {}).get("name", e["id"])
        return f"- {name}" + (f"（{', '.join(e['fields'])}）" if e.get("fields") else "")
    lines = [f"# 📡 雷达日记 {today.isoformat()}", "",
             f"库内 {len(offers)} 条 · 免绑卡 {sum(1 for o in offers if o['card_requirement']=='none')} 条 · "
             f"30 天内截止 {len(soon)} 条", ""]
    for title, kind in [("今日新增", "added"), ("今日条件变化", "changed"), ("今日移除", "removed")]:
        rows = [fmt(e) for e in todays if e["type"] == kind]
        lines += [f"## {title}"] + (rows or ["- 无变化"]) + [""]
    lines += ["## 临期通报（≤7 天）"]
    lines += [f"- ⚠️ **{o['name']}** {o['deadline']} 截止（剩 {o['days_left']} 天）{o['url']}"
              for o in urgent] or ["- 无"]
    lines += ["", "## 30 天内截止"]
    lines += [f"- {o['name']} {o['deadline']}（剩 {o['days_left']} 天）" for o in soon] or ["- 无"]
    lines += ["", "## 已过期"]
    lines += [f"- {o['name']}（{o['deadline']}）" for o in expired] or ["- 无"]
    lines += ["", "## 免绑卡精选"]
    lines += [f"- **{o['name']}** — {o['allowance']}（评分 {o['score']}）{o['url']}" for o in picks]
    lines += ["", "## 明日关注"]
    lines += [f"- {o['name']} 明日截止 {o['deadline']}" for o in watch] or \
             ["- 明日无截止条目；继续每日核验链接与条件变化"]
    lines += ["", "> 领取由你本人在官方页面完成；额度以官方为准。"]
    return "\n".join(lines) + "\n"
