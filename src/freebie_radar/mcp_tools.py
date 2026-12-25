"""MCP tool definitions and dispatch for FreebieRadar (stdlib only).

Red lines, same as the CLI: discovery, checklists and vault inventory
only. No auto-registration, no captcha bypass, no multi-account farming,
no fake identities, no filling in personal information, and the vault
tool never returns plaintext secrets — masked inventory and due dates
only. Claiming always happens by the user on the official page.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .core import (
    VALID_BINDINGS, build_plan, check_url, expiring_offers, filter_offers,
    load_offers, search_offers, update_report,
)

_BINDINGS = {"type": "array", "items": {"type": "string", "enum": sorted(VALID_BINDINGS)},
             "description": "Bindings the user already has, e.g. [\"email\", \"github\"]. "
                            "Only offers whose requirements are a subset are returned."}

TOOLS = [
    {
        "name": "list_offers",
        "description": "List official free tiers/credits/perks, optionally filtered by "
                       "category, card requirement, verification status, or the bindings "
                       "(email/phone/real-name/bank-card/github/google/student) the user "
                       "already has. Discovery only — the user claims on the official page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {"type": "string",
                             "description": "e.g. ai-api, cloud, database, devtools, domain"},
                "no_card": {"type": "boolean", "description": "Only offers needing no bank card"},
                "status": {"type": "string", "enum": ["verified", "conditional", "unverified"]},
                "has_bindings": _BINDINGS,
            },
        },
    },
    {
        "name": "search_offers",
        "description": "Search offers by keyword across name, category, allowance and notes.",
        "inputSchema": {
            "type": "object",
            "properties": {"keyword": {"type": "string"}},
            "required": ["keyword"],
        },
    },
    {
        "name": "claim_plan",
        "description": "Generate a markdown claim checklist (official links, eligibility, "
                       "binding requirements, keepalive rules) filtered by card availability, "
                       "already-owned offer ids, categories and existing bindings. "
                       "The user claims each offer themselves on the official page.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "has_card": {"type": "boolean", "description": "Include card-required offers"},
                "owned": {"type": "array", "items": {"type": "string"},
                          "description": "Offer ids the user already has"},
                "categories": {"type": "array", "items": {"type": "string"}},
                "has_bindings": _BINDINGS,
            },
        },
    },
    {
        "name": "expiring",
        "description": "Offers whose claim deadline is within N days (default 30), "
                       "soonest first, including already-expired entries.",
        "inputSchema": {
            "type": "object",
            "properties": {"within_days": {"type": "integer", "minimum": 0}},
        },
    },
    {
        "name": "update_check",
        "description": "Health/diff summary: expired and expiring entries, plus added/"
                       "removed/changed vs an optional previous snapshot file. Offline by "
                       "default; set offline=false to also check official links are reachable.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "offline": {"type": "boolean", "default": True},
                "snapshot_path": {"type": "string",
                                  "description": "Path to a previous offers.json snapshot"},
            },
        },
    },
    {
        "name": "vault_status",
        "description": "Masked inventory of the user's local encrypted vault: entry names, "
                       "allowances, expiry/keepalive due dates. Secrets are NEVER returned "
                       "in plaintext (masked tail only). Password comes from the "
                       "FREEBIE_VAULT_PASSWORD environment variable, never from tool arguments.",
        "inputSchema": {
            "type": "object",
            "properties": {"within_days": {"type": "integer", "minimum": 0}},
        },
    },
]


class ToolError(Exception):
    """User-facing tool failure; reported as isError, never a crash."""


def _bindings(args: dict) -> set[str] | None:
    raw = args.get("has_bindings")
    if raw is None:
        return None
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ToolError("has_bindings must be an array of strings")
    bad = set(raw) - VALID_BINDINGS
    if bad:
        raise ToolError(f"unknown bindings {sorted(bad)}; valid: {sorted(VALID_BINDINGS)}")
    return set(raw)


def _bool_arg(args: dict, name: str, default: bool = False) -> bool:
    value = args.get(name, default)
    if not isinstance(value, bool):
        raise ToolError(f"{name} must be a boolean")
    return value


def _within(args: dict) -> int:
    days = args.get("within_days", 30)
    if not isinstance(days, int) or isinstance(days, bool) or days < 0:
        raise ToolError("within_days must be a non-negative integer")
    return days


def _offers_markdown(offers: list[dict], title: str) -> str:
    lines = [f"# {title} ({len(offers)})", ""]
    for o in offers:
        card = ("no card" if o["card_requirement"] == "none"
                else "card requirement unconfirmed"
                if o["card_requirement"] == "unknown" else "card required")
        deadline = f" · deadline {o['deadline']}" if o["deadline"] else ""
        lines.append(f"- **{o['name']}** [{o['category']}] — {o['allowance']} "
                     f"({card}, {o['status']}{deadline}; requires: {', '.join(o['requires'])})")
        lines.append(f"  - Official: {o['url']}")
    if not offers:
        lines.append("No offers match.")
    lines += ["", "> Claim each offer yourself on the official page. "
                  "This tool never registers accounts or fills in personal information."]
    return "\n".join(lines)


def _public(offer: dict) -> dict:
    return {k: offer[k] for k in (
        "id", "name", "category", "url", "allowance", "card_required", "region",
        "eligibility", "deadline", "keepalive", "grab", "card_requirement",
        "verified_date", "status", "requires")}


def call_tool(name: str, args: dict) -> tuple[dict, str]:
    """Return (structuredContent, markdown). Raises ToolError on bad input."""
    if not isinstance(args, dict):
        raise ToolError("arguments must be an object")

    if name == "vault_status":
        return _vault_status(args)

    offers = load_offers()

    if name == "list_offers":
        category, status = args.get("category"), args.get("status")
        if category is not None and category not in {o["category"] for o in offers}:
            raise ToolError(f"unknown category: {category}")
        if status is not None and status not in ("verified", "conditional", "unverified"):
            raise ToolError(f"unknown status: {status}")
        rows = filter_offers(offers, category=category,
                             no_card=_bool_arg(args, "no_card"),
                             status=status,
                             has_bindings=_bindings(args))
        return ({"count": len(rows), "offers": [_public(o) for o in rows]},
                _offers_markdown(rows, "Free offers"))

    if name == "search_offers":
        keyword = args.get("keyword")
        if not isinstance(keyword, str) or not keyword.strip():
            raise ToolError("search_offers requires a non-empty keyword")
        rows = search_offers(offers, keyword)
        return ({"count": len(rows), "offers": [_public(o) for o in rows]},
                _offers_markdown(rows, f"Search: {keyword}"))

    if name == "claim_plan":
        owned = args.get("owned") or []
        categories = args.get("categories") or None
        if not isinstance(owned, list) or not all(isinstance(x, str) for x in owned):
            raise ToolError("owned must be an array of offer id strings")
        if categories is not None and (
                not isinstance(categories, list)
                or not all(isinstance(x, str) for x in categories)):
            raise ToolError("categories must be an array of strings")
        unknown = set(owned) - {o["id"] for o in offers}
        if unknown:
            raise ToolError(f"unknown owned offer ids: {sorted(unknown)}")
        plan = build_plan(offers, has_card=_bool_arg(args, "has_card"),
                          owned=set(owned), categories=categories,
                          has_bindings=_bindings(args))
        count = plan.count("- [ ]")
        return {"count": count, "plan_markdown": plan}, plan

    if name == "expiring":
        days = _within(args)
        rows = expiring_offers(offers, within_days=days)
        lines = [f"# Expiring within {days} days ({len(rows)})", ""]
        lines += [f"- **{o['name']}**: deadline {o['deadline']} "
                  f"({o['days_left']} days left) — {o['url']}" for o in rows]
        if not rows:
            lines.append("Nothing expiring in that window.")
        structured = {"count": len(rows),
                      "offers": [{**_public(o), "days_left": o["days_left"]} for o in rows]}
        return structured, "\n".join(lines)

    if name == "update_check":
        offline = _bool_arg(args, "offline", default=True)
        snapshot = None
        if args.get("snapshot_path"):
            path = Path(str(args["snapshot_path"]))
            if not path.exists():
                raise ToolError(f"snapshot not found: {path}")
            try:
                snapshot = json.loads(path.read_text(encoding="utf-8"))["offers"]
                if not isinstance(snapshot, list) or \
                        not all(isinstance(o, dict) and "id" in o for o in snapshot):
                    raise ValueError("snapshot offers must be a list of objects with id")
            except (ValueError, KeyError, TypeError) as exc:
                raise ToolError(f"bad snapshot file: {exc}") from exc
        link_results = None if offline else [(o, check_url(o["url"])) for o in offers]
        report = update_report(offers, link_results=link_results, snapshot=snapshot)
        structured: dict = {"offline": bool(offline), "total_offers": len(offers),
                            "report_markdown": report}
        if link_results is not None:
            structured["links_reachable"] = sum(1 for _, (ok, _) in link_results if ok)
            structured["links_failed"] = [
                {"id": o["id"], "url": o["url"], "detail": d}
                for o, (ok, d) in link_results if not ok]
        if snapshot is not None:
            from .core import diff_offers

            structured["diff"] = diff_offers(snapshot, offers)
        return structured, report

    raise ToolError(f"unknown tool: {name}")


def _vault_status(args: dict) -> tuple[dict, str]:
    from .vault import default_vault_path, expiring_entries, load_vault, mask

    days = _within(args)
    path = default_vault_path()
    if not path.exists():
        return ({"count": 0, "entries": [], "due": []},
                "# Vault status\n\nNo vault file yet. Create one with "
                "`freebie-radar vault add` (secrets stay local and encrypted).")
    password = os.environ.get("FREEBIE_VAULT_PASSWORD")
    if not password:
        raise ToolError("FREEBIE_VAULT_PASSWORD environment variable is not set; "
                        "the vault password is never accepted as a tool argument")
    try:
        entries = load_vault(path, password)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    # Masked inventory only: plaintext secrets never leave this function.
    public = [{
        "name": e.get("name", ""), "offer_id": e.get("offer_id", ""),
        "secret_masked": mask(e.get("secret", "")),
        "allowance": e.get("allowance", ""), "expiry": e.get("expiry", ""),
        "keepalive_by": e.get("keepalive_by", ""),
    } for e in entries]
    try:
        due = [{"name": e.get("name", ""), "due_kind": e["due_kind"],
                "days_left": e["days_left"]}
               for e in expiring_entries(entries, within_days=days)]
    except ValueError as exc:
        raise ToolError(str(exc)) from exc
    lines = [f"# Vault status ({len(public)} entries, secrets masked)", ""]
    lines += [f"- **{e['name']}** [{e['offer_id']}] {e['secret_masked']} "
              f"allowance={e['allowance'] or '-'} expiry={e['expiry'] or '-'} "
              f"keepalive_by={e['keepalive_by'] or '-'}" for e in public]
    lines += ["", f"## Due within {days} days ({len(due)})"]
    lines += [f"- {d['name']}: {d['due_kind']} due in {d['days_left']} days" for d in due]
    return {"count": len(public), "entries": public, "due": due}, "\n".join(lines)
