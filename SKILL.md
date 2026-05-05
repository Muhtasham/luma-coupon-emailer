---
name: luma-coupon-emailer
description: Prepare and safely send one-unique-coupon-per-person email campaigns from Luma guest CSV exports and coupon/API-code CSVs. Use when Codex needs to parse Luma approval statuses, assign coupons to approved participants, draft coupon redemption emails, send individual Gmail messages with idempotent ledgers, handle spare coupon sends, or audit whether a recipient/domain received a coupon.
---

# Luma Coupon Emailer

## Overview

Use this skill for event coupon operations where mistakes are expensive: wrong recipients, duplicate codes, literal template variables, or non-resumable sends. The default flow is preview first, send only approved rows, and update a ledger after each confirmed Gmail send.

## Core Rules

- Check for Gmail send capability before any email operation. If Gmail tools are not available, use tool discovery first; if the Gmail plugin can be installed, guide the user to install/connect it. Do not simulate sending with local files.
- Treat `approval_status == approved` as the only bulk-send population unless the user explicitly names extra recipients.
- Deduplicate approved guests by lowercased email, preserving the first Luma row.
- Send one email per recipient. Do not use CC, BCC, or a blast for unique coupons.
- Never send literal template tokens such as `{{first_name}}` or `{{coupon_code}}`.
- Use a neutral greeting like `Hi,` unless name parsing is clearly reliable.
- Mark rows as `attempting` before sending, and mark `sent` only after Gmail returns a message ID.
- Treat the ledger as the checkpoint. After every batch, report `sent`, `pending`, `attempting`, and `error` counts before continuing.
- If a run stops with `attempting` rows, do not resend them automatically. Inspect Gmail Sent or ask the user.
- Keep spare-code sends in a separate ledger and record when a code is a resend of an existing assignment.

## Workflow

1. Verify prerequisites:
   - Luma guest CSV is present and readable.
   - Coupon/API-code CSV is present and readable.
   - Gmail send tools are available and connected.
2. If Gmail is missing, search for Gmail tools. If still unavailable and a Gmail plugin/connector install is supported in the environment, ask the user to install/connect Gmail. Continue with CSV parsing and preview only if useful, but do not proceed to send.
3. Load source files. Expect a Luma CSV with `email`, `approval_status`, `name`, optional `first_name`, `last_name`, `ticket_name`, and a coupon CSV with `assigned_code_or_url`.
4. Run `scripts/luma_coupon_tool.py prepare` to create:
   - `coupon_assignments.csv`
   - `send_ledger.csv`
   - `email_preview.txt`
   - `summary.json`
5. Report approved unique count, available coupon count, duplicate emails, unused-code count, and a short recipient preview. Show the rendered email body.
6. Ask for approval before bulk sending unless the user already approved the exact recipient list and rendered email in this turn.
7. For sending, reserve a small batch with `scripts/luma_coupon_tool.py reserve --ledger ... --limit N --output-json batch-001.json`; this writes JSON payloads and flips those rows to `attempting`.
8. Send each payload with Gmail `send_email`.
9. Immediately record each Gmail message ID with `scripts/luma_coupon_tool.py mark-sent --ledger ... --send-order ... --gmail-result ...`.
10. Checkpoint after each batch by counting ledger statuses and verifying no duplicate sent coupon codes or sent emails.
11. Repeat until no `pending` rows remain. Finish with ledger counts and links to the ledger artifacts.

## Parallel Batch Sending

Use multiple agents only when the user explicitly approves parallel sending. Prefer batches of about 50 recipients for large sends.

- Keep one coordinator agent responsible for the canonical `send_ledger.csv`.
- The coordinator must reserve all parallel batches serially before delegation, for example:
  - `reserve --ledger send_ledger.csv --limit 50 --output-json batch-001.json`
  - `reserve --ledger send_ledger.csv --limit 50 --output-json batch-002.json`
- Give every worker read-only context for the canonical ledger, assignments, and summary so they can look up their rows, confirm codes, and understand checkpoint state.
- Assign each worker one disjoint batch JSON file. Workers must not reserve rows, edit the canonical ledger, or reuse another worker's batch.
- Instruct each worker to cross-check every payload against the ledger before sending: `send_order`, `email`, and `coupon_code` must match, and the ledger row must be `attempting`.
- Each worker sends only the payloads in its batch and returns a result table with `send_order`, `email`, `coupon_code`, `gmail_result`, and any error.
- The coordinator updates the canonical ledger with `mark-sent` after reviewing worker results.
- Workers can report interim progress, but the canonical checkpoint is only the coordinator-updated ledger.
- If a worker fails partway through, leave unsent or unknown rows as `attempting` and inspect Gmail Sent before retrying. Do not turn `attempting` rows back to `pending` unless the coordinator verifies no Gmail message was sent.
- After all workers return, run a final checkpoint: all expected rows are `sent`, no `pending` remains, no unexpected `attempting` remains, and sent email/coupon pairs are unique.

## Spare And Resend Handling

- To list spare codes, run `scripts/luma_coupon_tool.py unused --coupon-csv ... --ledger send_ledger.csv [--ledger spare.csv]`.
- To send a spare code to a named recipient, reserve the first unused code in a spare ledger before sending.
- If the user says "resend the one sent to X to Y", locate X in the main ledger, reuse the same coupon code, and write a resend ledger row with `original_recipient`, `resend_recipient`, `coupon_code`, status, timestamps, and Gmail message ID.
- Do not consume a new spare code for a resend.

## Audits

When asked whether a person or domain received a coupon:

- Search the Luma CSV, assignment CSV, main send ledger, spare ledger, and resend ledger.
- Search Gmail Sent by exact recipient or domain and coupon subject.
- State both source-file results and Gmail results. Do not rely on memory.

## Email Copy

Use the template in `references/email-template.md` unless the user provides different copy. Keep redemption steps exact and ensure the code is rendered inline for each recipient.
