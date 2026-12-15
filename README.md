# Help Desk SLA Tracker

Read an ordinary ticket export and see which incidents need attention before the next shift. The tool evaluates first response and resolution separately, shows approaching deadlines, and keeps missed deadlines visible after tickets close.

Requires Python 3.10 or newer. No packages to install.

```sh
python sla_tracker.py sample-tickets.csv --now 2026-01-10T10:00:00+04:00
python sla_tracker.py sample-tickets.csv --now 2026-01-10T10:00:00+04:00 --breaches-only --json
```

The sample has a P1 waiting on first response, a closed P2 that responded on time, and another P1 nearing its resolution deadline. CSV columns: `ticket_id,priority,opened_at,first_response_at,resolved_at`. Use ISO 8601 timestamps with offsets and leave unfinished stages blank. Supply `-` for stdin. Bad input exits 2 and identifies the bad row when possible.

| Priority | First response | Resolution |
|---|---:|---:|
| P1 | 15 min | 4 h |
| P2 | 1 h | 8 h |
| P3 | 4 h | 24 h |
| P4 | 8 h | 48 h |

These example targets count elapsed time 24/7. They do not pause for nights, weekends, or time waiting on a customer. A stage finished exactly at its deadline is on time. Without `--now`, the report uses the current UTC time; `--warn-minutes` defaults to 30.

### Test and extend

Run `python -m unittest -v`. Add a `--open-only` filter and test that it hides closed breaches without hiding an overdue open ticket.
