# Contributing

## Adding an offer

Edit `data/offers.json` and add one entry with all fields:

- `id` (kebab-case, unique), `name`, `category`, `url` (**official page only**, https)
- `allowance` — exactly what you get, as documented on the official page
- `card_required` (bool), `region`, `eligibility`
- `deadline` (`YYYY-MM-DD` or `null`), `keepalive` (idle pause / check-in / reset rules)
- `verified_date` — the date you checked the official page
- `status`: `verified` (official page or first-hand), `conditional` (eligibility-gated), `unverified` (secondary source)
- `notes` — traps worth knowing (auto-charge, data policy, reclaim rules)

## Red lines

Entries must be official public offers claimed by the user themselves.
We do not accept: auto-registration, captcha bypass, multi-account farming,
fake identities, leaked/promo-code abuse, or anything that violates the
provider's terms. PRs adding such entries will be closed.

## Other ways to contribute

- **Re-verify stale entries** (most needed): run
  `freebie-radar validate --stale-days 14`, pick an entry, check the
  official page, and update `verified_date` (plus any changed fields).
  13 entries still have `card_requirement: unknown` — confirming any
  one of them against the official page is a real contribution.
- **Report dead/shrunk offers**: open an issue with the official-page
  evidence. No code needed.

## Tests

```bash
PYTHONPATH=src python3 -m freebie_radar validate   # data self-check first
PYTHONPATH=src python3 -m pytest tests -q
```
