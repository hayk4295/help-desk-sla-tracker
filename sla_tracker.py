"""Calculate first-response and resolution SLAs from a help desk CSV export."""
import argparse
import csv
import json
import math
import re
import sys
from datetime import datetime, timedelta, timezone

# Minutes of elapsed time. These example policies intentionally assume 24x7 coverage.
TARGETS = {"P1": (15, 240), "P2": (60, 480), "P3": (240, 1440), "P4": (480, 2880)}
HEADERS = {"ticket_id", "priority", "opened_at", "first_response_at", "resolved_at"}

def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value)
    except (ValueError, TypeError):
        raise ValueError("use an ISO 8601 timestamp with a UTC offset") from None
    if parsed.tzinfo is None:
        raise ValueError("the timestamp needs a UTC offset")
    return parsed.astimezone(timezone.utc)

def tickets(source):
    reader = csv.DictReader(source, strict=True)
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)) or not HEADERS <= set(reader.fieldnames):
        raise ValueError("expected CSV columns: " + ", ".join(sorted(HEADERS)))
    seen = set()
    for row in reader:
        try:
            if any(row.get(key) is None for key in HEADERS) or None in row:
                raise ValueError("wrong number of columns")
            ticket_id = row["ticket_id"].strip()
            if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", ticket_id) or ticket_id in seen:
                raise ValueError("missing, invalid or duplicate ticket ID")
            priority = row["priority"].strip().upper()
            if priority not in TARGETS:
                raise ValueError("priority must be P1 through P4")
            opened = timestamp(row["opened_at"].strip())
            response = timestamp(row["first_response_at"].strip()) if row["first_response_at"].strip() else None
            resolved = timestamp(row["resolved_at"].strip()) if row["resolved_at"].strip() else None
            if response is not None and response < opened:
                raise ValueError("first response predates opening")
            if resolved is not None and (response is None or resolved < response):
                raise ValueError("resolution needs an earlier or simultaneous first response")
        except ValueError as exc:
            raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
        seen.add(ticket_id)
        yield ticket_id, priority, opened, response, resolved

def stage(opened, activity, as_of, limit, warn):
    due = opened + timedelta(minutes=limit)
    if activity is not None and activity <= as_of:
        status = "met" if activity <= due else "breached"
        minutes = math.ceil(max(0, (activity - due).total_seconds()) / 60)
    else:
        extra = (as_of - due).total_seconds() / 60
        status = "breached" if extra > 0 else "due_soon" if extra >= -warn else "pending"
        minutes = math.ceil(max(0, extra))
    return {"due_at": due.isoformat(timespec="seconds"), "status": status, "minutes_late": minutes}

def report(records, as_of, warn):
    rows = []
    for ticket_id, priority, opened, response, resolved in records:
        if opened > as_of:
            continue
        response_limit, resolution_limit = TARGETS[priority]
        rows.append({
            "ticket_id": ticket_id, "priority": priority,
            "open": not (resolved and resolved <= as_of),
            "response": stage(opened, response, as_of, response_limit, warn),
            "resolution": stage(opened, resolved, as_of, resolution_limit, warn),
        })
    order = {"breached": 0, "due_soon": 1, "pending": 2, "met": 3}
    rows.sort(key=lambda row: (min(order[row[s]["status"]] for s in ("response", "resolution")),
                               row["priority"], row["ticket_id"]))
    return rows

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", help="CSV export, or - for stdin")
    parser.add_argument("--now", help="time of the report (ISO 8601 with offset)")
    parser.add_argument("--warn-minutes", type=int, default=30)
    parser.add_argument("--breaches-only", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not 0 <= args.warn_minutes <= 1440:
        parser.error("--warn-minutes needs to be between 0 and 1440")
    try:
        as_of = timestamp(args.now) if args.now else datetime.now(timezone.utc)
        if args.csv_file == "-":
            rows = report(tickets(sys.stdin), as_of, args.warn_minutes)
        else:
            with open(args.csv_file, newline="", encoding="utf-8-sig") as stream:
                rows = report(tickets(stream), as_of, args.warn_minutes)
    except (OSError, csv.Error, ValueError, OverflowError) as exc:
        print(f"SLA tracker: {exc}", file=sys.stderr)
        return 2
    if args.breaches_only:
        rows = [row for row in rows if any(row[key]["status"] == "breached" for key in ("response", "resolution"))]
    if args.json:
        print(json.dumps(rows, indent=2))
    elif not rows:
        print("No matching tickets.")
    else:
        for row in rows:
            status = "open" if row["open"] else "closed"
            print(f'{row["ticket_id"]:16} {row["priority"]} {status:6} '
                  f'response={row["response"]["status"]:8} resolution={row["resolution"]["status"]}')
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
