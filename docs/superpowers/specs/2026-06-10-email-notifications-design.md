# Email Notifications for New Concerts — Design

**Date:** 2026-06-10
**Status:** Approved (design phase)
**Builds on:** the shipped Concert Radar scraper + dashboard.

## Goal

When a scrape discovers concerts whose Ticketmaster event_id was not already in
the database, email a single HTML digest of those new shows. Notifications are
opt-in: disabled until SMTP is configured, and never break a scrape if sending
fails.

## Decisions

| Question | Decision |
| --- | --- |
| Email format | Simple HTML with clickable "Buy tickets" links |
| Delivery | Python stdlib `smtplib` (STARTTLS) + generic SMTP config in `.env` |
| "New" definition | A matched concert whose `event_id` was not in the DB at the start of the run (deduped by event_id) |
| First-run guard | Skip the email if the concerts table was empty at the start of the run (avoids blasting a fresh DB) |
| Failure handling | Best-effort — a send failure is logged but never aborts the scrape |
| Unconfigured | If any required `SMTP_*`/`EMAIL_*` value is missing, notifications are silently disabled |

## New-Concert Detection

At the **start** of `scraper.run`, snapshot the existing event_ids via a new
`db.all_event_ids(conn) -> Set[str]`. During the artist loop, when a matched
concert is upserted, if its `event_id` is **not** in the snapshot and hasn't
already been collected this run, add it to a `new_concerts` list. This captures
genuinely newly-listed shows — including those from artists the owner only just
started following (their event_ids are new too).

## Components

### `notifier.py` (new module)
- `build_digest(concerts) -> (subject, html)` — pure function.
  - Subject: `"Concert Radar: N new show(s) near you"` (N = len(concerts)).
  - HTML body: one row per concert with artist, date, venue + city, and a
    clickable **Buy tickets** link (only when `ticket_url` starts with `http`).
  - HTML-escape all concert fields (defense against odd characters in names).
- `send_email(smtp, subject, html) -> None` — builds a MIME `email.message`
  (`Subject`, `From`, `To`, HTML body) and sends via `smtplib.SMTP` with
  `starttls()` + `login()` + `send_message()`. `smtp` is a small config object
  carrying host/port/user/password/from/to.
- `notify_new_concerts(config, concerts) -> bool` — orchestrator. Returns False
  (no-op) when `concerts` is empty or SMTP is not configured; otherwise builds
  the digest, sends it, and returns True. Catches and logs send exceptions
  (returns False on failure) so callers never see an error.

### `config.py` (extend)
Add optional fields: `smtp_host`, `smtp_port` (int, default 587), `smtp_user`,
`smtp_password`, `email_from`, `email_to` (all default `""`). A helper
`smtp_configured(config) -> bool` is True only when host, user, password,
email_from, and email_to are all non-empty.

### `db.py` (extend)
- `all_event_ids(conn) -> Set[str]` — `SELECT event_id FROM concerts`.

### `scraper.py` (extend `run`)
1. `pre_existing = db.all_event_ids(conn)` before the loop.
2. In the loop, collect `new_concerts` (event_id not in `pre_existing`, deduped).
3. After `record_run`, unless `pre_existing` was empty (first-run guard), call
   `notifier.notify_new_concerts(config, new_concerts)`.

## Config / Env additions

```
SMTP_HOST=        # e.g. smtp.gmail.com
SMTP_PORT=587
SMTP_USER=        # full email address
SMTP_PASSWORD=    # app password (see README)
EMAIL_FROM=       # usually same as SMTP_USER
EMAIL_TO=         # where digests go
```
All blank by default in `.env.example`; leaving them blank disables email.

## Error Handling

- Missing/partial SMTP config → `notify_new_concerts` no-ops (returns False).
- SMTP exceptions (auth, network) → caught in `notify_new_concerts`, logged via
  `print`, returns False. The scrape has already persisted concerts and recorded
  the run, so nothing is lost.
- Empty `new_concerts` → no email.
- First run on an empty DB → no email (guard).

## Testing

- **notifier.build_digest** — subject reflects count; each concert's artist,
  venue, and ticket URL appear in the HTML; a concert with a non-http ticket_url
  renders text without an anchor.
- **notifier.send_email** — monkeypatch `smtplib.SMTP` with a fake recording
  object; assert `starttls`, `login(user, password)`, and `send_message` were
  called, and the message has the right `Subject`/`From`/`To`.
- **notify_new_concerts** — no-op (returns False) when concerts empty or SMTP
  unconfigured; returns True and calls send when configured; returns False
  (swallows) when the sender raises.
- **db.all_event_ids** — returns the set of stored event_ids.
- **scraper new-event detection** — seed a pre-existing concert; run a scrape
  that yields one already-known + one brand-new event; assert the notifier is
  called with exactly the new one. Separately assert the first-run guard: when
  the concerts table started empty, the notifier is NOT called.
- **config.smtp_configured** — True only when all required fields present.

## Non-Goals (YAGNI)

- No per-concert emails (one digest per run).
- No retry/queue for failed sends (best-effort).
- No unsubscribe/templating engine — a small inline HTML string.
- No email for removed/updated concerts (new listings only).
