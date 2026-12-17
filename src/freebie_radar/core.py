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
    "region", "eligibility", "deadline", "keepalive", "grab", "verified_date",
    "status", "notes", "requires", "card_requirement",
}
VALID_STATUS = {"verified", "conditional", "unverified"}
VALID_BINDINGS = {"email", "phone", "real-name", "bank-card", "github", "google", "student"}
# Fine-grained card labels: none / card required / pre-authorisation hold /
# auto-renews into paid / overage billing risk / not confirmed yet.
VALID_CARD_REQUIREMENT = {"none", "card-required", "preauth", "auto-renew", "overage", "unknown"}
# Keepalive cadence / grab mechanics. "unknown" is honest: not documented,
# never guessed. No auto check-in / grab bots exist for any kind: the user
# clicks on the official page; official-API health reads use the user's key.
VALID_KEEPALIVE = {"none", "daily-checkin", "weekly-ping", "monthly-login", "expiry-only", "unknown"}
VALID_GRAB = {"none", "limited-time", "limited-quota", "first-come-first-served", "unknown"}
KEEPALIVE_LABELS = {"none": "无需保活", "daily-checkin": "每日签到", "weekly-ping": "每周保活",
                    "monthly-login": "每月登录/活动", "expiry-only": "只看到期", "unknown": "保活规则未核实"}
GRAB_LABELS = {"none": "常规领取", "limited-time": "限时", "limited-quota": "名额有限",
               "first-come-first-served": "先到先得", "unknown": "抢额度规则未核实"}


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
        ka, grab = offer["keepalive"], offer["grab"]
        if not isinstance(ka, dict) or ka.get("kind") not in VALID_KEEPALIVE or not isinstance(ka.get("note"), str):
            raise ValueError(f"{offer['id']}: bad keepalive {ka!r}")
        if not isinstance(grab, dict) or grab.get("kind") not in VALID_GRAB or not isinstance(grab.get("window"), str):
            raise ValueError(f"{offer['id']}: bad grab {grab!r}")
        if grab["kind"] not in ("none", "unknown") and not grab["window"]:
            raise ValueError(f"{offer['id']}: grab window required for {grab['kind']}")
        hc = offer.get("health_check")
        if hc is not None:
            if hc.get("method") != "GET" or not str(hc.get("url_template", "")).startswith("https://") \
                    or hc.get("auth") not in ("bearer", "api-key", "none"):
                raise ValueError(f"{offer['id']}: bad health_check {hc!r}")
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


def keepalive_text(offer) -> str:
    ka = offer["keepalive"]
    return f"{KEEPALIVE_LABELS[ka['kind']]}" + (f"（{ka['note']}）" if ka["note"] else "")


def grab_text(offer) -> str:
    g = offer["grab"]
    return f"{GRAB_LABELS[g['kind']]}" + (f"（{g['window']}）" if g["window"] else "")


def pure_offers(offers, today=None):
    """极致白嫖模式: only officially documented no-card, no prepay, no known
    auto-renew/overage billing, verified and not expired/shutting down."""
    today = today or date.today()
    return [o for o in offers
            if o["card_requirement"] == "none" and not o["card_required"]
            and o["status"] == "verified"
            and "SHUTTING DOWN" not in o["allowance"].upper()
            and (not o["deadline"] or date.fromisoformat(o["deadline"]) >= today)]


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
               has_bindings: set[str] | None = None, pure: bool = False) -> str:
    owned = owned or set()
    picks = [o for o in offers if o["id"] not in owned]
    if pure:
        picks = pure_offers(picks)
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
        f"{'极致白嫖模式 pure' if pure else 'card available' if has_card else 'no-card only'} · ranked by eligibility score",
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
        lines.append(f"  - Eligibility: {o['eligibility']} · Keepalive: {keepalive_text(o)} · Grab: {grab_text(o)}")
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
    if "SHUTTING DOWN" in offer["allowance"].upper():
        score -= 40; reasons.append("服务即将关停")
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
                  "keepalive_kind", "keepalive_note", "grab_kind", "grab_window",
                  "verified_date", "status", "requires", "notes"]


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
            w.writerow({**o, "requires": ";".join(o["requires"]),
                        "keepalive_kind": o["keepalive"]["kind"],
                        "keepalive_note": o["keepalive"]["note"],
                        "grab_kind": o["grab"]["kind"],
                        "grab_window": o["grab"]["window"]})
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
    t = today_tasks(offers, today=today)
    lines += ["", "## 今日签到/保活/抢额度"]
    lines += [f"- ✅ 签到 **{o['name']}** {o['url']}" for o in t["checkin"]] or ["- ✅ 今日无签到"]
    lines += [f"- 🔁 保活 **{o['name']}**（{keepalive_text(o)}）{o['url']}" for o in t["periodic"]]
    lines += [f"- 🎯 抢额度 **{o['name']}**（{grab_text(o)}）{o['url']}" for o in t["grabs"]]
    lines += ["", "## 明日关注"]
    lines += [f"- {o['name']} 明日截止 {o['deadline']}" for o in watch] or \
             ["- 明日无截止条目；继续每日核验链接与条件变化"]
    lines += ["", "> 领取由你本人在官方页面完成；额度以官方为准。"]
    return "\n".join(lines) + "\n"


# --- today tasks / keepalive / setup --------------------------------------
# 第一次配好、之后每天一下: setup records bindings + owned offers once,
# then `today` is one page of direct official links. Check-in / grab /
# panel keepalive clicks always happen by the user on the official page.
# The only automated network action is an official-API health read with
# the user's own key from their local vault (e.g. Qdrant GET /collections).

def today_tasks(offers, vault_entries=None, today=None, within_days: int = 7) -> dict:
    today = today or date.today()
    by_id = {o["id"]: o for o in offers}
    owned_ids = {e.get("offer_id") for e in (vault_entries or []) if e.get("offer_id")}
    checkin = [o for o in offers if o["keepalive"]["kind"] == "daily-checkin"]
    periodic = [o for o in offers if o["keepalive"]["kind"] in ("weekly-ping", "monthly-login")]
    due = []
    for e in vault_entries or []:
        for field, label in (("keepalive_by", "保活到期"), ("expiry", "权益到期")):
            if e.get(field):
                days = (date.fromisoformat(e[field]) - today).days
                if days <= within_days:
                    due.append({"name": e["name"], "offer_id": e.get("offer_id", ""),
                                "kind": label, "date": e[field], "days_left": days,
                                "url": by_id.get(e.get("offer_id"), {}).get("url", "")})
    due.sort(key=lambda r: r["days_left"])
    expiring = [o for o in expiring_offers(offers, within_days, today) if o["days_left"] >= 0]
    grabs = []
    for o in offers:
        if o["grab"]["kind"] in ("limited-time", "limited-quota", "first-come-first-served"):
            days = (date.fromisoformat(o["deadline"]) - today).days if o["deadline"] else None
            if days is None or 0 <= days <= 30:
                grabs.append({**o, "days_left": days})
    grabs.sort(key=lambda o: (o["days_left"] is None, o["days_left"]))
    return {"date": today.isoformat(), "checkin": checkin, "periodic": periodic,
            "vault_due": due, "expiring": expiring, "grabs": grabs,
            "owned_ids": sorted(owned_ids)}


def today_report(offers, vault_entries=None, today=None, within_days: int = 7) -> str:
    t = today_tasks(offers, vault_entries, today, within_days)
    lines = [f"# 📡 今日雷达 {t['date']}（第一次配好，之后每天一下）", ""]
    lines += ["## ✅ 今日签到（点开官方页本人签到）"]
    lines += [f"- [ ] **{o['name']}** — {o['allowance']} · {keepalive_text(o)}\n  - {o['url']}"
              for o in t["checkin"]] or ["- 无每日签到条目"]
    lines += ["", "## 🔁 周期保活（每周/每月活动一下防闲置回收）"]
    lines += [f"- [ ] **{o['name']}** — {keepalive_text(o)}\n  - {o['url']}"
              for o in t["periodic"]] or ["- 无"]
    lines += ["", f"## ⏰ 金库到期/保活到期（{within_days} 天内）"]
    lines += [f"- [ ] **{r['name']}** {r['kind']} {r['date']}（剩 {r['days_left']} 天）"
              + (f"\n  - {r['url']}" if r["url"] else "") for r in t["vault_due"]] \
        or ["- 无（金库未配置或无临期；`freebie-radar setup` 首次配置）"]
    lines += ["", f"## ⚠️ 临期截止（{within_days} 天内）"]
    lines += [f"- **{o['name']}** {o['deadline']} 截止（剩 {o['days_left']} 天）{o['url']}"
              for o in t["expiring"]] or ["- 无"]
    lines += ["", "## 🎯 抢额度窗口（限时/名额，本人去官方页领）"]
    lines += [f"- **{o['name']}** — {grab_text(o)}"
              + (f"，剩 {o['days_left']} 天" if o["days_left"] is not None else "")
              + f"\n  - {o['url']}" for o in t["grabs"]] or ["- 当前无抢额度窗口"]
    lines += ["", "> 签到/保活/抢额度都由你本人在官方页面点一下；工具只备好直达链接与提醒，不自动登录、不抢购机器人、不绕验证码。"]
    return "\n".join(lines) + "\n"


def _health_request(entry, offer):
    """(url, headers) for an official-API health read, or None = remind only."""
    url = (entry.get("health_url") or "").strip()
    auth = (entry.get("health_auth") or "").strip()
    if not url and offer and offer.get("health_check"):
        return None  # template needs the user's own cluster host; remind instead
    if not url:
        return None
    if not (url.startswith("https://") or url.startswith("http://127.0.0.1")
            or url.startswith("http://localhost")):
        raise ValueError(f"{entry['name']}: health_url 必须是官方 https 端点")
    if not auth and offer and offer.get("health_check"):
        auth = offer["health_check"]["auth"]
    headers = {"User-Agent": "freebie-radar-keepalive/0.2"}
    secret = entry.get("secret", "")
    if auth == "bearer" and secret:
        headers["Authorization"] = f"Bearer {secret}"
    elif auth == "api-key" and secret:
        headers["api-key"] = secret
    elif auth not in ("", "none", "bearer", "api-key"):
        raise ValueError(f"{entry['name']}: health_auth 只能是 bearer/api-key/none")
    return url, headers


def run_keepalive(entries, offers, timeout: float = 10.0, opener=None, dry_run: bool = False) -> dict:
    """Lightweight official-API reads with the user's own key; others remind.

    Returns {checked:[{name,url,ok,detail}], reminders:[{name,reason,url}]}.
    Secrets are never included in results.
    """
    by_id = {o["id"]: o for o in offers}
    checked, reminders = [], []
    for e in entries:
        offer = by_id.get(e.get("offer_id"))
        target = _health_request(e, offer)
        if target is None:
            reason = (keepalive_text(offer) if offer else "无官方健康检查端点记录")
            if offer and offer.get("health_check"):
                reason += f"；官方端点模板 {offer['health_check']['url_template']}，"
                reason += "入金库时用 --health-url 填你自己的完整端点后可自动保活"
            reminders.append({"name": e["name"], "reason": reason,
                              "url": offer["url"] if offer else ""})
            continue
        url, headers = target
        if dry_run:
            checked.append({"name": e["name"], "url": url, "ok": None, "detail": "dry-run 未发送"})
            continue
        req = urllib.request.Request(url, method="GET", headers=headers)
        try:
            open_fn = opener or urllib.request.urlopen
            with open_fn(req, timeout=timeout) as resp:
                checked.append({"name": e["name"], "url": url,
                                "ok": 200 <= resp.status < 300, "detail": f"HTTP {resp.status}"})
        except Exception as exc:
            checked.append({"name": e["name"], "url": url, "ok": False,
                            "detail": f"{type(exc).__name__}: {exc}"})
    return {"checked": checked, "reminders": reminders}


def keepalive_report(result: dict, today=None) -> str:
    today = today or date.today()
    lines = [f"# 🔁 保活报告 {today.isoformat()}", "", "## 官方 API 健康检查（你自己的 key，轻量读）"]
    for r in result["checked"]:
        mark = "⏭️" if r["ok"] is None else "✅" if r["ok"] else "❌"
        lines.append(f"- {mark} **{r['name']}** {r['url']}（{r['detail']}）")
    if not result["checked"]:
        lines.append("- 无带官方健康检查端点的金库条目")
    lines += ["", "## 只能提醒、本人点一下（不自动登录）"]
    lines += [f"- **{r['name']}** — {r['reason']}" + (f"\n  - {r['url']}" if r["url"] else "")
              for r in result["reminders"]] or ["- 无"]
    return "\n".join(lines) + "\n"


def setup_links(offers, owned_ids=None) -> str:
    """每日任务页链接清单: direct official links for check-in/keepalive/grab."""
    owned = set(owned_ids or [])
    t = today_tasks(offers)
    lines = ["# 🔗 每日任务直达清单（收藏这一页，每天点一遍）", ""]
    for title, rows in [("每日签到", t["checkin"]), ("周期保活", t["periodic"]),
                        ("抢额度窗口", t["grabs"])]:
        lines.append(f"## {title}")
        for o in rows:
            tag = "（已领）" if o["id"] in owned else ""
            lines.append(f"- [{o['name']}]({o['url']}){tag} — "
                         f"{keepalive_text(o)}；{grab_text(o)}")
        if not rows:
            lines.append("- 无")
        lines.append("")
    lines.append("> 全部官方页面，本人点一下完成签到/保活/领取；工具不自动登录。")
    return "\n".join(lines) + "\n"
