# Contractor Grievance Redressal Portal

A grievance redressal portal for contractors working on infrastructure
projects, with a **working-day SLA engine**, **automatic L1 -> L2 -> L3
escalation**, **duplicate detection**, **auditable history** and strict
**internal-note privacy** (contractors never see staff-only notes).

Built as an adaptation layer on top of
[django-helpdesk](https://github.com/django-helpdesk/django-helpdesk)
(BSD-3-Clause, ~1.7k stars, actively maintained) - a mature ticketing core
that provides the ticket model, public submission portal, follow-ups
(comments) with a public/private flag, and a field-level change history.
Everything Rodic-specific - the business calendar, SLA clocks, escalation,
outbox notifications, ageing dashboard and the privacy-safe contractor
API/export - lives in the `sla/` Django app.

## Quick start (one command)

```bash
docker compose up --build
```

Then open:

| URL | What | Access |
|---|---|---|
| http://localhost:8000/helpdesk/tickets/submit/ | Submit a grievance | public (contractors) |
| http://localhost:8000/dashboard/ | SLA dashboard with ageing buckets | staff |
| http://localhost:8000/audit/ | SLA audit trail | staff |
| http://localhost:8000/helpdesk/ | Full helpdesk (ticket handling) | staff |
| http://localhost:8000/admin/ | Django admin (holidays, queues, users) | staff |

Seeded staff login: **admin / rodic1234**. Sample data (queues, holidays,
grievances in every interesting state) is loaded automatically on first boot.

`docker compose up` starts three services: `web` (Django + gunicorn), `db`
(Postgres) and `escalator` (the escalation daemon - see below).

### Without Docker

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver            # web
python manage.py escalation_daemon    # second terminal
```

### Tests

```bash
pytest            # 27 tests: calendar math, SLA engine, escalation
                  # idempotency/restart-safety, pause semantics,
                  # contractor privacy (API + public view + export), dedupe
```

## SLA rules implemented

| Level | Acknowledge within | Resolve within |
|---|---|---|
| L1 (default) | 2 working days | 7 working days |
| L2 | 5 working days | 5 working days |
| L3 | 5 working days | 5 working days |

Business calendar (`sla/calendar.py`, pure functions, heavily tested):

- **Working days**: Monday-Friday, plus 1st/3rd/5th Saturdays.
  Sundays, 2nd/4th Saturdays and dates in the `Holiday` table are skipped.
- **Working window**: 09:00-18:00. A grievance raised after 18:00 (or on a
  non-working day) starts its clock at 09:00 on the next working day.
- **Pause**: while a grievance is in status **Awaiting contractor**, the SLA
  clock freezes. Pause intervals are stored as rows (`PauseInterval`) and
  excluded from elapsed-time math; on resume the countdown continues from
  where it stopped.

### Escalation engine (`sla/engine.py`)

- The `escalator` container runs `run_escalation_pass` every 60 seconds
  (interval configurable in `settings.RODIC_SLA`).
- A breach of the acknowledgement **or** resolution SLA at the current level
  escalates the grievance one level up (L1 -> L2 -> L3) and restarts the
  clock with the new level's limits.
- **Idempotent**: the `EscalationLog` table has a unique constraint on
  (grievance, target level); re-running a pass never double-escalates or
  double-notifies (outbox rows are deduplicated by a unique key).
- **Restart-safe**: all state lives in Postgres. Killing and restarting the
  daemon (or the whole stack) loses nothing - verified by tests that run
  repeated passes and assert a single escalation log.

### Notifications: transactional outbox

Every user-facing notification (received / escalated / resolved / status)
is first written as an `OutboxNotification` row (unique `dedup_key`).
`python manage.py send_outbox` delivers pending rows and stamps `sent_at`.
The web request that submits a grievance never blocks on email, and a mail
failure can never drop a notification.

### Duplicate detection

On submission, the title is compared (`rapidfuzz.token_set_ratio`) against
currently open grievances; a score >= 85 links the new grievance as a
possible duplicate and flags it on the dashboard for staff review. Titles
carry the signal; long free-text descriptions dilute fuzzy matching, so
they are intentionally excluded from the score.

### Internal-note privacy

Staff follow-ups default to **private** (`public=False`). The rule "a
contractor must never see an internal note" is enforced and tested on every
surface:

- the contractor JSON API (`/api/ticket/<id>.json?email=...`) serializes
  only public follow-ups;
- django-helpdesk's public ticket view filters private notes;
- the CSV export (`/export/tickets.csv`, staff-only) contains ticket and
  SLA fields only - no follow-up text at all;
- dashboard, audit and export are behind staff login.

### Audit trail

Two layers: django-helpdesk records every field change on a ticket
(`TicketChange`), and the SLA engine appends its own `SLAEvent` rows
(registration, breaches, pauses, resumes, escalations, acknowledgements,
resolutions). `/audit/` renders the SLA event log.

## Architecture

```
contractor (public web)            staff (authenticated)
        |                                 |
  submit / view ticket            dashboard / audit / export / helpdesk
        |                                 |
        +----------- Django --------------+
                    |            \
            helpdesk (ticketing)  sla/ (Rodic layer)
                    |              - calendar.py  business-day math
                    |              - engine.py    SLA clocks, escalation
                    |              - dedupe.py    duplicate detection
                    |              - models.py    SLA/audit/outbox state
                    v
                 Postgres  <---  escalator daemon (60s sweep)
```

## Data model (Rodic layer)

- `GrievanceProfile` 1-1 `helpdesk.Ticket`: level, clock_start, ack_due,
  resolve_due, acknowledged_at, resolved_at, possible_duplicate_of.
- `PauseInterval` - profile: started_at / ended_at (open = currently frozen).
- `EscalationLog` - profile: from/to level, reason, at. UNIQUE(profile, to_level).
- `SLAEvent` - profile: kind, at, details (append-only audit).
- `OutboxNotification` - ticket: kind, payload, dedup_key UNIQUE, sent_at.
- `Holiday`: date, name (drives the business calendar).

Ticket statuses (configured in `config/settings.py`): Open, Reopened,
**Awaiting Contractor** (custom, pauses the clock), Resolved, Closed,
Duplicate.

## Assumptions

1. Working hours are 09:00-18:00; "after 18:00 counts from the next working
   day" implies the SLA day is the 9-hour working window, so "2 working
   days" = 18 working hours.
2. New grievances enter at L1; escalation to L2/L3 gives the next level its
   own full SLA window from the moment of escalation.
3. Breaching either the acknowledgement or the resolution SLA triggers
   escalation; at L3 breaches are still recorded and shown on the dashboard.
4. Contractors access their grievance read-only via ticket id + submitter
   email (same trust model as django-helpdesk's public view).
5. Email delivery is a console/log backend in the demo; set standard Django
   EMAIL_HOST and related settings for real SMTP. The outbox contract is
   unchanged.
6. Sample holidays are demonstrative; the admin manages the real list.

## Base project and license

Adapted from django-helpdesk 2.6.1 (BSD-3-Clause); see
`THIRD_PARTY_LICENSES`. This repository's adaptation layer (`sla/`,
`config/`, tests, templates) is MIT-licensed.
