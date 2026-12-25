# Changelog

## 0.2.1 — 2026-12-23 (local, not yet released)
- `freebie-radar validate` data-quality command: reports *all* schema
  errors at once (instead of raising on the first) plus freshness
  warnings — stale `verified_date` (`--stale-days`, default 30),
  expired-but-still-listed deadlines, duplicate URLs, unknown
  categories (typo guard), future verification dates. `--format json`
  for tooling, `--strict` makes warnings fail for CI. Runs on broken
  data by design (bypasses the load-time gate). 4 new tests, 63 total.
  Current dataset: 0 errors, 1 warning (two Firebase products share
  one official pricing URL).
- Audit fixes (2026-12-17, external model audit + local review): vault
  atomic 0600 writes + cross-process lock, empty-password rejection,
  new-vault confirmation, entry date validation, separate enc/MAC keys
  (v2, v1 vaults still readable), malformed-vault errors; keepalive
  URL host parsing (localhost-prefix bypass closed), no credential
  forwarding on cross-origin/downgrade redirects, secret-safe error
  details, one bad entry no longer aborts the run; no-card filtering
  now means documented no-card only (13 unknown no longer labelled
  no-card); wizard all-"no" keeps binding filter; setup persists
  bindings (config.json, plan reuses) and today tasks filter to owned
  offers; share/RSS dates labelled as generation dates with per-entry
  verified_date; CSV formula-injection guard; HEAD 405/501 falls back
  to GET, 403 reported as restricted-not-dead; torn event-log lines
  skipped and only read for /api/events; dashboard sends has_card,
  uses backend days_left, refreshes timeline every minute, CSP/frame
  headers and DNS-rebinding Host check; MCP strict boolean/category/
  owned validation; installed CLI entry gets friendly errors; daily
  Action diffs against yesterday's cached snapshot (not itself) and
  no longer opens an expiring issue every day. Docs narrowed: daily
  link/deadline checks, not realtime official-page scanning.
- Dataset expanded 40 -> 91 offers (2026-12-17): 51 candidates verified
  against official pricing/docs pages before adding (AI API, cloud,
  database, domain, free AI chat). Dead offers dropped instead of added:
  GitHub Models (retired 2026-07-30), Hugging Face Inference free quota
  (none), Mistral API Experiment (no API on free mode), CockroachDB free
  tier (new orgs), Koyeb Starter (new users), Deno Deploy (sunsetting),
  deSEC dedyn.io (registration suspended). Card-required and
  card-unconfirmed entries labelled as such, never as no-card.

## 0.2.0 — 2026-12-17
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
