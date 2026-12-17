# Changelog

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
