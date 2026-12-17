# Changelog

## 0.2.0-dev — 2026-12-17 (unreleased, automation maxed within red lines)
- Keepalive/check-in/grab system: structured `keepalive` (daily-checkin/
  weekly-ping/monthly-login/expiry-only/none/unknown) + `grab`
  (limited-time/limited-quota/first-come-first-served/none/unknown + window)
  on all 40 offers, unknown where undocumented. `today` one-page tasks,
  `keepalive` official-API health reads with the user's vault key
  (e.g. Qdrant GET /collections; remind-only otherwise, no auto-login),
  diary + daily Action include today tasks.
- `setup` first-run wizard (bindings + owned offers into vault + daily
  direct-links page); pure mode `plan --pure` + dashboard toggle
  (documented no-card, no prepay, no auto-renew/overage, verified, unexpired).
- Radar Live dashboard: radar sweep hero, staggered cards, count-up stats,
  expiring pulse, hover glow, timeline slide-in, particle/grid background,
  today-tasks section, mobile layout, empty/loading states, `/` search
  shortcut, prefers-reduced-motion support. Backend: `/api/today`, stricter
  param validation, cache/security headers, request logging, locked
  event reads on the threaded server.
- `export` JSON/CSV/RSS, `weekly` data report, `share` post drafts (real data).
- Eligibility scoring in `plan` (binding match + deadline urgency + card
  label) with per-offer reasons; fine-grained `card_requirement` enum
  (none/card-required/preauth/auto-renew/overage/unknown) in data+schema.
- Change event log: `update --events events.jsonl`; `diary` daily radar
  diary (added/changed/removed/expiring/expired/picks/tomorrow watch).
- Web dashboard: `freebie-radar serve` dark responsive single page
  (search/filter/no-card/bindings/plan/stats/live event timeline) +
  JSON API `/api/offers|plan|expiring|stats|events` (stdlib, validated).
- CLI `wizard` interactive bindings Q&A, `--help` examples, friendly errors.
- Daily Action also generates diary artifact and opens an issue when
  offers expire within 7 days. Real dashboard screenshot in README.

## 0.1.0 — 2026-12-17

- First release: 40 seed offers across ai-api, ai-compute, ai-agent,
  ai-subscription, cloud, database, devtools, domain, server and certificate,
  distilled from December 2026 research notes with verification dates and
  status labels (verified / conditional / unverified).
- CLI: `list`, `search`, `check` (with `--offline`), `plan`, `expiring`.
- Red lines documented: discovery and checklists only; claiming is done by
  the user on the official page.

## Unreleased (2026-12-17 polish)
- offers.json packaged into wheel; clean-venv install verified.
- All 12 unverified entries re-verified against official/vendor pages
  (35 verified / 5 conditional); Jules marked shutting down 2026-12-31.
- `requires` binding field on every offer; `list/plan --has` filtering.
- `update` command: link/deadline health + snapshot diff report;
  daily GitHub Actions workflow with issue-on-failure.
- Offline encrypted `vault add/list/expiry` + agent Skill.
- Real terminal screenshot in README.
- MCP server form factor: `freebie-radar-mcp` (stdlib JSON-RPC stdio,
  tools `list_offers` / `search_offers` / `claim_plan` / `expiring` /
  `update_check` / `vault_status` masked-only) + Claude Desktop / Codex
  config examples; README form-factor matrix (CLI / Skill / MCP / Action).
