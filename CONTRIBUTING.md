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

## Tests

```bash
PYTHONPATH=src python3 -m pytest tests -q
```
