"""freebie-radar CLI: list / search / check / plan / expiring."""
from __future__ import annotations

import argparse
import sys

from .core import (
    append_events, audit_offers, build_plan, check_url, default_data_path,
    diary_report, diff_offers, expiring_offers, export_offers, filter_offers,
    grab_text, keepalive_report, keepalive_text, load_offers, pure_offers,
    read_events, run_keepalive, search_offers, setup_links, share_post,
    today_report, update_report, weekly_report,
)


def _print_offers(offers) -> None:
    if not offers:
        print("No offers match.")
        return
    for o in offers:
        card = ("no-card" if o["card_requirement"] == "none"
                else "card-unknown" if o["card_requirement"] == "unknown"
                else "card")
        deadline = f" until {o['deadline']}" if o["deadline"] else ""
        print(f"[{o['category']}] {o['name']} — {o['allowance']} ({card}, {o['status']}{deadline}; requires: {','.join(o['requires'])}; {keepalive_text(o)}; {grab_text(o)})")
        print(f"    {o['url']}")


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except FileNotFoundError as exc:
        print(f"找不到文件: {exc.filename}。检查 --data 路径，或先在仓库根目录运行。",
              file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"数据/参数有误: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"系统错误: {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:
        return 0


def _run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="freebie-radar",
        description="Discover official free tiers/credits/perks and build your own claim plan. "
                    "Never auto-registers accounts; you claim on the official page.",
        epilog="示例: freebie-radar wizard | freebie-radar serve | "
               "freebie-radar plan --has email,github | freebie-radar export --format rss --out feed.xml | "
               "freebie-radar diary --events events.jsonl",
    )
    parser.add_argument("--data", help="path to offers.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="list offers, optionally by category")
    p_list.add_argument("--category")
    p_list.add_argument("--no-card", action="store_true")
    p_list.add_argument("--status", choices=["verified", "conditional", "unverified"])
    p_list.add_argument("--has", default="", help="bindings you have, e.g. email,github,phone")

    p_search = sub.add_parser("search", help="search by keyword")
    p_search.add_argument("keyword")

    p_check = sub.add_parser("check", help="check official links are reachable")
    p_check.add_argument("--offline", action="store_true", help="skip network checks")
    p_check.add_argument("--category")

    p_val = sub.add_parser("validate",
                           help="数据校验: report ALL schema errors + stale/expired warnings")
    p_val.add_argument("--stale-days", type=int, default=30,
                       help="verified_date older than this many days warns (default 30)")
    p_val.add_argument("--format", choices=["text", "json"], default="text")
    p_val.add_argument("--strict", action="store_true",
                       help="warnings also fail (exit 1), for CI")

    p_plan = sub.add_parser("plan", help="generate a markdown claim checklist")
    p_plan.add_argument("--has-card", action="store_true")
    p_plan.add_argument("--owned", default="", help="comma-separated offer ids you already have")
    p_plan.add_argument("--category", action="append", dest="categories")
    p_plan.add_argument("--has", default="", help="bindings you have, e.g. email,github (filters plan)")
    p_plan.add_argument("--vault-path", default="",
                        help="locate saved setup config (bindings) next to the vault")
    p_plan.add_argument("--pure", action="store_true",
                        help="极致白嫖模式: only documented no-card, no prepay, no auto-renew/overage, verified, unexpired")

    p_exp = sub.add_parser("expiring", help="offers with deadlines soon")
    p_exp.add_argument("--within", type=int, default=30)

    p_upd = sub.add_parser("update", help="link/deadline health + diff vs snapshot report")
    p_upd.add_argument("--offline", action="store_true")
    p_upd.add_argument("--snapshot", help="previous offers.json to diff against")
    p_upd.add_argument("--write-snapshot", help="write current offers as snapshot JSON")
    p_upd.add_argument("--report", help="write report to this file instead of stdout")

    p_vault = sub.add_parser("vault", help="offline encrypted vault of claimed credentials")
    vsub = p_vault.add_subparsers(dest="vault_command", required=True)
    v_add = vsub.add_parser("add", help="add/update a claimed credential (secret via prompt/env)")
    v_add.add_argument("--name", required=True)
    v_add.add_argument("--offer-id", default="")
    v_add.add_argument("--allowance", default="")
    v_add.add_argument("--expiry", default="")
    v_add.add_argument("--keepalive-by", default="")
    v_add.add_argument("--note", default="")
    v_add.add_argument("--health-url", default="",
                       help="official API health endpoint for keepalive, e.g. https://<cluster>.cloud.qdrant.io/collections")
    v_add.add_argument("--health-auth", default="", choices=["", "bearer", "api-key", "none"])
    v_add.add_argument("--path", default="")
    v_list = vsub.add_parser("list", help="list vault entries (secrets masked)")
    v_list.add_argument("--path", default="")
    v_exp = vsub.add_parser("expiry", help="entries expiring / keepalive due soon")
    v_exp.add_argument("--within", type=int, default=30)
    v_exp.add_argument("--path", default="")

    p_upd.add_argument("--events", help="append diff events to this JSONL log")

    p_export = sub.add_parser("export", help="export offers as json/csv/rss for reuse")
    p_export.add_argument("--format", choices=["json", "csv", "rss"], default="json")
    p_export.add_argument("--out", help="write to file instead of stdout")
    p_export.add_argument("--category")
    p_export.add_argument("--no-card", action="store_true")

    p_weekly = sub.add_parser("weekly", help="generate weekly data report markdown")
    p_weekly.add_argument("--events", default="events.jsonl")
    p_weekly.add_argument("--out")

    p_diary = sub.add_parser("diary", help="generate today's radar diary markdown")
    p_diary.add_argument("--events", default="events.jsonl")
    p_diary.add_argument("--out")

    p_share = sub.add_parser("share", help="generate shareable post draft from real data")
    p_share.add_argument("--kind", choices=["no-card", "expiring"], default="no-card")
    p_share.add_argument("--out")

    sub.add_parser("wizard", help="interactive: answer bindings, get your claim plan")

    p_today = sub.add_parser("today", help="今日雷达: check-in/keepalive/grab one-page tasks")
    p_today.add_argument("--within", type=int, default=7)
    p_today.add_argument("--vault-path", default="")
    p_today.add_argument("--no-vault", action="store_true")
    p_today.add_argument("--out")

    p_ka = sub.add_parser("keepalive", help="official-API health reads with your vault key; others remind only")
    p_ka.add_argument("--vault-path", default="")
    p_ka.add_argument("--timeout", type=float, default=10.0)
    p_ka.add_argument("--dry-run", action="store_true")

    p_setup = sub.add_parser("setup", help="首次配置: bindings + owned offers into vault + daily links page")
    p_setup.add_argument("--has", default="", help="bindings you have, e.g. email,github,phone")
    p_setup.add_argument("--owned", default="", help="comma-separated offer ids already claimed")
    p_setup.add_argument("--vault-path", default="")
    p_setup.add_argument("--links-out", default="daily-links.md")
    p_setup.add_argument("--non-interactive", action="store_true")

    p_serve = sub.add_parser("serve", help="local web dashboard + API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--events", default="events.jsonl")

    args = parser.parse_args(argv)
    if args.command == "vault":  # vault works even if offers data is broken
        return _vault(args)
    if args.command == "validate":  # must run on broken data, so no load_offers gate
        return _validate(args)
    offers = load_offers(args.data)

    if args.command == "list":
        _print_offers(filter_offers(offers, args.category, args.no_card, args.status,
                                    has_bindings={x.strip() for x in args.has.split(",") if x.strip()} or None))
    elif args.command == "search":
        _print_offers(search_offers(offers, args.keyword))
    elif args.command == "check":
        targets = filter_offers(offers, category=args.category)
        if args.offline:
            print(f"Offline mode: {len(targets)} offers loaded, schema valid, network checks skipped.")
            return 0
        bad = 0
        for o in targets:
            ok, detail = check_url(o["url"])
            print(f"{'OK ' if ok else 'FAIL'} {o['name']} {o['url']} ({detail})")
            bad += 0 if ok else 1
        print(f"{len(targets) - bad}/{len(targets)} reachable")
        return 1 if bad else 0
    elif args.command == "plan":
        owned = {s.strip() for s in args.owned.split(",") if s.strip()}
        has = {x.strip() for x in args.has.split(",") if x.strip()}
        if not has:
            saved = _load_config(args.vault_path).get("bindings")
            if saved is not None:
                has = set(saved)
                print(f"（使用 setup 保存的绑定条件: {','.join(sorted(has)) or '无'}；"
                      "--has 可覆盖）", file=sys.stderr)
                print(build_plan(offers, has_card=args.has_card, owned=owned,
                                 categories=args.categories, has_bindings=has,
                                 pure=args.pure))
                return 0
        print(build_plan(offers, has_card=args.has_card, owned=owned, categories=args.categories,
                         has_bindings=has or None,
                         pure=args.pure))
    elif args.command == "expiring":
        if args.within < 0:
            raise ValueError("--within 不能为负数")
        rows = [o for o in expiring_offers(offers, within_days=args.within)
                if o["days_left"] >= 0]
        if not rows:
            print(f"Nothing expiring within {args.within} days.")
        for o in rows:
            print(f"{o['name']}: deadline {o['deadline']} ({o['days_left']} days left) — {o['url']}")
    elif args.command == "update":
        import json
        from pathlib import Path

        link_results = None
        if not args.offline:
            link_results = [(o, check_url(o["url"])) for o in offers]
        snapshot = None
        if args.snapshot:
            snapshot = json.loads(Path(args.snapshot).read_text(encoding="utf-8"))["offers"]
        report = update_report(offers, link_results=link_results, snapshot=snapshot)
        if args.events and snapshot is None:
            print("⚠️ --events 需要配合 --snapshot 才能算出变化事件，本次未追加。",
                  file=sys.stderr)
        if args.events and snapshot is not None:
            n = append_events(args.events, diff_offers(snapshot, offers))
            print(f"Appended {n} change events to {args.events}")
        if args.write_snapshot:
            Path(args.write_snapshot).write_text(
                json.dumps({"offers": offers}, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.report:
            Path(args.report).write_text(report, encoding="utf-8")
            print(f"Report written to {args.report}")
        else:
            print(report)
        if link_results and any(not ok for _, (ok, _) in link_results):
            return 1
    elif args.command in ("export", "weekly", "diary", "share"):
        from pathlib import Path
        if args.command == "export":
            text = export_offers(filter_offers(offers, args.category, args.no_card), args.format)
        elif args.command == "weekly":
            text = weekly_report(offers, read_events(args.events))
        elif args.command == "diary":
            text = diary_report(offers, read_events(args.events))
        else:
            text = share_post(offers, args.kind)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8")
            print(f"Written to {args.out}")
        else:
            print(text)
    elif args.command == "today":
        from pathlib import Path
        if args.within < 0:
            raise ValueError("--within 不能为负数")
        entries = [] if args.no_vault else _load_vault_entries(args.vault_path)
        if not entries and not args.no_vault:
            owned_cfg = _load_config(args.vault_path).get("owned") or []
            entries = [{"name": oid, "offer_id": oid} for oid in owned_cfg]
        text = today_report(offers, entries, within_days=args.within)
        if args.out:
            Path(args.out).write_text(text, encoding="utf-8"); print(f"Written to {args.out}")
        else:
            print(text)
    elif args.command == "keepalive":
        entries = _load_vault_entries(args.vault_path, required=True)
        result = run_keepalive(entries, offers, timeout=args.timeout, dry_run=args.dry_run)
        print(keepalive_report(result))
        if any(r["ok"] is False for r in result["checked"]):
            return 1
    elif args.command == "setup":
        return _setup(offers, args)
    elif args.command == "wizard":
        return _wizard(offers)
    elif args.command == "serve":
        from .web import serve
        if args.host not in ("127.0.0.1", "localhost", "::1"):
            print(f"⚠️ 仪表盘将监听 {args.host}（非本机）：无鉴权，"
                  "同网络设备可读福利与事件数据。", file=sys.stderr)
        return serve(offers, host=args.host, port=args.port, events_path=args.events)
    return 0


def _validate(args) -> int:
    import json
    from pathlib import Path

    if args.stale_days < 0:
        raise ValueError("--stale-days 不能为负数")
    path = Path(args.data) if args.data else default_data_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"❌ {path} 不是合法 JSON: {exc}", file=sys.stderr)
        return 1
    offers = data.get("offers") if isinstance(data, dict) else None
    issues = audit_offers(offers, stale_days=args.stale_days)
    errors = [i for i in issues if i["level"] == "error"]
    warnings = [i for i in issues if i["level"] == "warning"]
    count = len(offers) if isinstance(offers, list) else 0
    if args.format == "json":
        print(json.dumps({"data": str(path), "offers": count,
                          "errors": len(errors), "warnings": len(warnings),
                          "issues": issues}, ensure_ascii=False, indent=2))
    else:
        for i in issues:
            mark = "❌" if i["level"] == "error" else "⚠️"
            print(f"{mark} [{i['offer_id']}] {i['code']}: {i['message']}")
        print(f"{count} offers · {len(errors)} errors · {len(warnings)} warnings "
              f"(stale threshold {args.stale_days}d) — {path}")
        if not issues:
            print("✅ 数据干净：无 schema 错误、无过期/陈旧警告。")
    return 1 if errors or (args.strict and warnings) else 0


_WIZARD_BINDINGS = [("email", "邮箱"), ("phone", "手机"), ("real-name", "实名"),
                    ("bank-card", "银行卡"), ("github", "GitHub"), ("google", "Google"),
                    ("student", "学生身份")]


def wizard_answers(answers: dict) -> tuple[set, bool]:
    """Pure wizard logic: {binding: yes/no} -> (bindings, has_card)."""
    yes = {"y", "yes", "是", "有", "1", "true"}
    bindings = {k for k, v in answers.items() if str(v).strip().lower() in yes}
    return bindings, "bank-card" in bindings


def _wizard(offers, input_fn=input) -> int:
    print("📡 白嫖雷达向导：回答你已有的绑定条件（y/n），生成专属领取清单。")
    answers = {}
    for key, label in _WIZARD_BINDINGS:
        try:
            answers[key] = input_fn(f"你有{label}吗？[y/N] ")
        except (EOFError, KeyboardInterrupt):
            print("\n已取消。")
            return 130
    bindings, has_card = wizard_answers(answers)
    print(build_plan(offers, has_card=has_card, has_bindings=bindings))
    print("提示：领取在官方页面本人完成；freebie-radar serve 可开仪表盘。")
    return 0


def _load_vault_entries(vault_path: str = "", required: bool = False):
    import getpass
    import os
    from pathlib import Path

    from .vault import default_vault_path, load_vault

    path = Path(vault_path) if vault_path else default_vault_path()
    if not path.exists():
        if required:
            raise ValueError(f"金库不存在: {path}。先跑 freebie-radar setup 或 vault add。")
        return []
    password = os.environ.get("FREEBIE_VAULT_PASSWORD") or getpass.getpass("Vault password: ")
    return load_vault(path, password)


def _config_path(vault_path: str = ""):
    from pathlib import Path

    from .vault import default_vault_path

    vault = Path(vault_path) if vault_path else default_vault_path()
    return vault.parent / "config.json"


def _load_config(vault_path: str = "") -> dict:
    import json

    path = _config_path(vault_path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_config(vault_path: str, bindings, owned) -> None:
    import json

    path = _config_path(vault_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(
        {"bindings": sorted(bindings), "owned": list(owned)},
        ensure_ascii=False, indent=2), encoding="utf-8")


def _vault_password(path, non_interactive: bool = False) -> str:
    """Env first; prompt otherwise. New vaults get a confirmation prompt
    so a typo does not lock the user out of their own credentials."""
    import getpass
    import os

    password = os.environ.get("FREEBIE_VAULT_PASSWORD")
    if password:
        return password
    if non_interactive:
        raise ValueError("非交互模式需要先设置环境变量 FREEBIE_VAULT_PASSWORD")
    password = getpass.getpass("设置/输入金库密码（本地加密，不上传）: ")
    if not password:
        raise ValueError("金库密码不能为空")
    if not path.exists():
        again = getpass.getpass("再次输入金库密码确认: ")
        if again != password:
            raise ValueError("两次输入的金库密码不一致，未保存")
    return password


def _setup(offers, args, input_fn=input) -> int:
    """第一次配好: bindings -> pure/plan, owned -> vault placeholders, links page."""
    from pathlib import Path

    has = {x.strip() for x in args.has.split(",") if x.strip()}
    owned = [x.strip() for x in args.owned.split(",") if x.strip()]
    if not args.non_interactive and not has:
        print("📡 首次配置：勾选你已有的绑定条件（之后每天只需 today 一页）。")
        answers = {}
        for key, label in _WIZARD_BINDINGS:
            try:
                answers[key] = input_fn(f"你有{label}吗？[y/N] ")
            except (EOFError, KeyboardInterrupt):
                print("\n已取消。"); return 130
        has, _ = wizard_answers(answers)
    if not args.non_interactive and not owned:
        try:
            raw = input_fn("已领福利 id（逗号分隔，没有就回车，如 manus,qdrant）: ")
            owned = [x.strip() for x in raw.split(",") if x.strip()]
        except (EOFError, KeyboardInterrupt):
            owned = []
    by_id = {o["id"]: o for o in offers}
    unknown = [i for i in owned if i not in by_id]
    if unknown:
        raise ValueError(f"未知 offer id: {', '.join(unknown)}（freebie-radar list 查看）")
    if owned:
        import getpass
        import os

        from .vault import add_entry, default_vault_path, load_vault

        path = Path(args.vault_path) if args.vault_path else default_vault_path()
        password = _vault_password(path, non_interactive=args.non_interactive)
        existing = {e["name"] for e in load_vault(path, password)}
        for oid in owned:
            o = by_id[oid]
            if o["name"] in existing:
                continue
            secret = os.environ.get(f"FREEBIE_SECRET_{oid.upper().replace('-', '_')}") or \
                ("" if args.non_interactive else getpass.getpass(
                    f"{o['name']} 的 API key（没有就回车，只存本地金库）: "))
            health_url = ""
            if o.get("health_check") and not args.non_interactive:
                health_url = input_fn(
                    f"{o['name']} 官方健康端点（模板 {o['health_check']['url_template']}，没有就回车）: ").strip()
            add_entry(path, password, {
                "name": o["name"], "offer_id": oid, "secret": secret,
                "allowance": o["allowance"], "expiry": o["deadline"] or "",
                "keepalive_by": "", "note": keepalive_text(o),
                "health_url": health_url,
                "health_auth": o.get("health_check", {}).get("auth", "")})
        print(f"已领 {len(owned)} 条已入金库 {path}（加密本地存储）。")
    _save_config(args.vault_path, has, owned)
    Path(args.links_out).write_text(setup_links(offers, owned), encoding="utf-8")
    print(f"每日任务直达清单已生成: {args.links_out}")
    print(f"绑定条件: {','.join(sorted(has)) or '未填'} · 极致白嫖模式当前 {len(pure_offers(offers))} 条")
    # Explicit bindings (possibly empty) when the user answered; only an
    # untouched non-interactive run with no --has means "no filter".
    answered = bool(has) or not args.non_interactive or bool(args.has)
    print(build_plan(offers, owned=set(owned),
                     has_bindings=has if answered else None, pure=True))
    print("之后每天一下: freebie-radar today（签到/保活/抢额度一页直达）")
    return 0


def _vault(args) -> int:
    import getpass
    import os
    from pathlib import Path

    from .vault import add_entry, default_vault_path, expiring_entries, load_vault, mask

    path = Path(args.path) if args.path else default_vault_path()
    password = _vault_password(path)
    if args.vault_command == "add":
        secret = os.environ.get("FREEBIE_VAULT_SECRET") or getpass.getpass("Secret (API key): ")
        entry = {"name": args.name, "offer_id": args.offer_id, "secret": secret,
                 "allowance": args.allowance, "expiry": args.expiry,
                 "keepalive_by": args.keepalive_by, "note": args.note,
                 "health_url": args.health_url, "health_auth": args.health_auth}
        add_entry(path, password, entry)
        print(f"Saved {args.name} to local vault {path} (encrypted, never uploaded).")
    elif args.vault_command == "list":
        entries = load_vault(path, password)
        if not entries:
            print("Vault is empty.")
        for e in entries:
            print(f"{e.get('name','?')} [{e.get('offer_id','')}] {mask(e.get('secret',''))} "
                  f"allowance={e.get('allowance','')} expiry={e.get('expiry','') or '-'} "
                  f"keepalive_by={e.get('keepalive_by','') or '-'}")
    elif args.vault_command == "expiry":
        if args.within < 0:
            raise ValueError("--within 不能为负数")
        rows = expiring_entries(load_vault(path, password), within_days=args.within)
        if not rows:
            print(f"Nothing due within {args.within} days.")
        for e in rows:
            print(f"{e['name']}: {e['due_kind']} due in {e['days_left']} days")
    return 0


if __name__ == "__main__":
    sys.exit(main())
