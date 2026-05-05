# Luma Coupon Emailer

Codex skill for preparing and safely sending unique coupon emails to approved Luma guests.

The workflow is built around a resend-safe ledger:

- Parse a Luma guest CSV and include only approved guests by default.
- Deduplicate guests by email.
- Pair each approved participant with one unique coupon/API code.
- Generate a preview, assignment CSV, send ledger, and summary.
- Reserve batches as `attempting` before sending.
- Mark rows `sent` only after Gmail returns a message ID.
- Support spare-code sends, resends, and recipient/domain audits.

This repository contains the skill files only. Do not commit real event exports, send ledgers, coupon codes, or participant data.

## Files

- `SKILL.md` - Codex skill instructions.
- `scripts/luma_coupon_tool.py` - deterministic CSV parsing, assignment, batch reservation, and ledger update helper.
- `references/email-template.md` - default coupon email template.
- `agents/openai.yaml` - Codex UI metadata.

## Example

```bash
scripts/luma_coupon_tool.py prepare \
  --luma-csv guests.csv \
  --coupon-csv api.csv \
  --output-dir outputs/event-run
```

```bash
scripts/luma_coupon_tool.py reserve \
  --ledger outputs/event-run/send_ledger.csv \
  --limit 50 \
  --output-json outputs/event-run/batch-001.json
```
