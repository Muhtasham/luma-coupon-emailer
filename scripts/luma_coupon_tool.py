#!/usr/bin/env python3
import argparse
import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


LEDGER_FIELDS = [
    "send_order",
    "name",
    "email",
    "ticket_name",
    "approval_status",
    "coupon_code",
    "subject",
    "body",
    "status",
    "attempted_at",
    "sent_at",
    "gmail_result",
    "error",
]


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def require_columns(rows, columns, label):
    if not rows:
        raise SystemExit(f"{label} has no rows")
    missing = [c for c in columns if c not in rows[0]]
    if missing:
        raise SystemExit(f"{label} missing required columns: {', '.join(missing)}")


def coupon_codes(coupon_rows):
    require_columns(coupon_rows, ["assigned_code_or_url"], "coupon CSV")
    codes = [r["assigned_code_or_url"].strip() for r in coupon_rows if r.get("assigned_code_or_url", "").strip()]
    dupes = [code for code, count in Counter(codes).items() if count > 1]
    if dupes:
        raise SystemExit(f"duplicate coupon codes found: {', '.join(dupes[:10])}")
    return codes


def approved_guests(luma_rows, approval_status):
    require_columns(luma_rows, ["email", "approval_status"], "Luma CSV")
    approved = []
    seen = set()
    duplicate_emails = []
    for row in luma_rows:
        if row.get("approval_status", "").strip().lower() != approval_status.lower():
            continue
        email = row.get("email", "").strip()
        key = email.lower()
        if not key:
            continue
        if key in seen:
            duplicate_emails.append(email)
            continue
        seen.add(key)
        approved.append(row)
    return approved, duplicate_emails


def render_body(coupon_code, event_name, event_date):
    return f"""Hi,

Here is your OpenAI API credit coupon for tomorrow, {event_date}, at the {event_name}:
{coupon_code}

How to redeem it:
1. Log in to or sign up at https://platform.openai.com
2. If this is your first time using the platform, click "Start building" in the top-right corner and complete setup.
3. When asked to name your organization, complete that step. You can skip adding members, generating an API key, and adding a credit card.
4. Visit https://platform.openai.com/settings/organization/billing/promotions
5. Enter the coupon code above.

This code is unique to you, so please do not share it.

sent from codex
you can build great things
"""


def cmd_prepare(args):
    luma_rows = read_csv(args.luma_csv)
    coupon_rows = read_csv(args.coupon_csv)
    guests, duplicate_emails = approved_guests(luma_rows, args.approval_status)
    codes = coupon_codes(coupon_rows)
    if len(codes) < len(guests):
        raise SystemExit(f"not enough coupons: {len(codes)} coupons for {len(guests)} approved unique guests")

    out = Path(args.output_dir)
    assignments = []
    ledgers = []
    for idx, (guest, code) in enumerate(zip(guests, codes), start=1):
        body = render_body(code, args.event_name, args.event_date)
        if "{{" in body or "}}" in body:
            raise SystemExit(f"unrendered template token for {guest.get('email')}")
        assignment = {
            "send_order": str(idx),
            "name": guest.get("name", ""),
            "email": guest.get("email", "").strip(),
            "ticket_name": guest.get("ticket_name", ""),
            "approval_status": guest.get("approval_status", ""),
            "coupon_code": code,
        }
        assignments.append(assignment)
        ledgers.append({
            **assignment,
            "subject": args.subject,
            "body": body,
            "status": "pending",
            "attempted_at": "",
            "sent_at": "",
            "gmail_result": "",
            "error": "",
        })

    assignment_fields = ["send_order", "name", "email", "ticket_name", "approval_status", "coupon_code"]
    write_csv(out / "coupon_assignments.csv", assignments, assignment_fields)
    write_csv(out / "send_ledger.csv", ledgers, LEDGER_FIELDS)
    (out / "email_preview.txt").write_text(f"Subject: {args.subject}\n\n{ledgers[0]['body'] if ledgers else ''}", encoding="utf-8")
    summary = {
        "luma_rows": len(luma_rows),
        "approved_unique": len(guests),
        "coupon_count": len(codes),
        "unused_coupon_count": len(codes) - len(guests),
        "duplicate_approved_emails_skipped": duplicate_emails,
        "outputs": {
            "assignments": str(out / "coupon_assignments.csv"),
            "ledger": str(out / "send_ledger.csv"),
            "preview": str(out / "email_preview.txt"),
        },
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


def load_ledger(path):
    rows = read_csv(path)
    require_columns(rows, ["send_order", "email", "coupon_code", "subject", "body", "status"], "ledger")
    return rows


def cmd_reserve(args):
    ledger = Path(args.ledger)
    rows = load_ledger(ledger)
    batch = []
    stamp = now_utc()
    for row in rows:
        if row.get("status") == "pending" and len(batch) < args.limit:
            row["status"] = "attempting"
            row["attempted_at"] = stamp
            batch.append({
                "send_order": row["send_order"],
                "email": row["email"],
                "coupon_code": row["coupon_code"],
                "subject": row["subject"],
                "body": row["body"],
            })
    write_csv(ledger, rows, rows[0].keys())
    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(batch, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(batch, indent=2, ensure_ascii=False))


def cmd_mark_sent(args):
    ledger = Path(args.ledger)
    rows = load_ledger(ledger)
    matched = False
    stamp = now_utc()
    for row in rows:
        if row["send_order"] == str(args.send_order):
            row["status"] = "sent"
            row["sent_at"] = stamp
            row["gmail_result"] = args.gmail_result
            row["error"] = ""
            matched = True
            break
    if not matched:
        raise SystemExit(f"send_order not found: {args.send_order}")
    write_csv(ledger, rows, rows[0].keys())
    print(json.dumps({"send_order": str(args.send_order), "status": "sent", "gmail_result": args.gmail_result}, indent=2))


def cmd_unused(args):
    codes = coupon_codes(read_csv(args.coupon_csv))
    used = set()
    for ledger_path in args.ledger:
        for row in read_csv(ledger_path):
            code = row.get("coupon_code", "").strip()
            if code:
                used.add(code)
    unused = [code for code in codes if code not in used]
    print(json.dumps({"unused_count": len(unused), "unused_codes": unused}, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Prepare and track Luma coupon email sends.")
    sub = parser.add_subparsers(dest="command", required=True)

    prepare = sub.add_parser("prepare")
    prepare.add_argument("--luma-csv", required=True)
    prepare.add_argument("--coupon-csv", required=True)
    prepare.add_argument("--output-dir", required=True)
    prepare.add_argument("--event-name", default="OpenAI Codex Community Build Meetup in Munich")
    prepare.add_argument("--event-date", default="April 30")
    prepare.add_argument("--approval-status", default="approved")
    prepare.add_argument("--subject", default="Your API credit coupon for tomorrow's Codex meetup")
    prepare.set_defaults(func=cmd_prepare)

    reserve = sub.add_parser("reserve")
    reserve.add_argument("--ledger", required=True)
    reserve.add_argument("--limit", type=int, default=10)
    reserve.add_argument("--output-json")
    reserve.set_defaults(func=cmd_reserve)

    mark_sent = sub.add_parser("mark-sent")
    mark_sent.add_argument("--ledger", required=True)
    mark_sent.add_argument("--send-order", required=True)
    mark_sent.add_argument("--gmail-result", required=True)
    mark_sent.set_defaults(func=cmd_mark_sent)

    unused = sub.add_parser("unused")
    unused.add_argument("--coupon-csv", required=True)
    unused.add_argument("--ledger", action="append", required=True)
    unused.set_defaults(func=cmd_unused)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
