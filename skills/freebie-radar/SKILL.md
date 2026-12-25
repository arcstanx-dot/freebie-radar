---
name: freebie-radar
description: Discover official free tiers/credits, build claim checklists filtered by the user's bindings, track deadlines, and manage a local encrypted vault of claimed credentials. Use when the user asks what freebies to claim, what is expiring, or to inventory claimed quotas.
---

# FreebieRadar 白嫖雷达

CLI: `freebie-radar` (not on PyPI yet; install from source:
`pip install "git+https://github.com/arcstanx-dot/freebie-radar.git"`,
vault crypto extra: `pip install "freebie-radar[vault] @ git+https://github.com/arcstanx-dot/freebie-radar.git"`).

## Red lines (never cross)

- Never auto-register accounts, bypass captchas, farm multiple accounts,
  use fake identities, or fill in personal information.
- Never store website login passwords, never auto-login to claim.
- Claiming is always done by the user on the official page. The agent
  prepares the checklist, steps, links and reminders.
- Vault password and secrets are entered by the user locally
  (prompt or env vars `FREEBIE_VAULT_PASSWORD` / `FREEBIE_VAULT_SECRET`).
  Never ask the user to paste them into chat; never upload the vault file.

## Workflows

1. **What can I claim?** Ask which bindings the user has
   (email / phone / real-name / bank-card / github / google / student),
   then: `freebie-radar plan --has email,github > my-plan.md`
   Present the checklist grouped by category with official links.
2. **What is expiring?** `freebie-radar expiring --within 30`
3. **Health / changes:** `freebie-radar update --snapshot snapshot.json`
   then `--write-snapshot snapshot.json` to refresh the baseline.
   Report dead links, expired and changed entries honestly.
4. **Daily radar (第一次配好、之后每天一下):**
   - First run: `freebie-radar setup` (bindings + owned offers into the
     vault + daily direct-links page).
   - Every day: `freebie-radar today` — check-in / periodic keepalive /
     vault dues / expiring / grab windows, one page of official links.
     The user clicks check-in/grab themselves; never auto-login.
   - `freebie-radar keepalive` — official-API health reads with the
     user's own vault key (e.g. Qdrant collections); remind-only for
     entries without an official endpoint.
   - Pure mode: `freebie-radar plan --pure` — only documented no-card,
     no-prepay, no auto-renew/overage, verified, unexpired offers.
5. **Vault inventory (agent-managed, local):**
   - After the user claims something and stores the key themselves:
     `freebie-radar vault add --name X --offer-id ID --expiry YYYY-MM-DD --keepalive-by YYYY-MM-DD`
   - `freebie-radar vault list` — masked inventory of claimed quotas.
   - `freebie-radar vault expiry --within 30` — expiry + keepalive dues.
   - Remind before expiry/keepalive; suggest claiming replacements from
     `plan` excluding owned ids (`--owned id1,id2`).

## Honesty rules

- `status: unverified` entries must be flagged as such; amounts are as of
  `verified_date`, official pages win.
- A 403/timeout on `check` is not proof a link is dead; say so.
