# Email Notifications for New Concerts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** After each scrape, email an HTML digest of concerts whose Ticketmaster event_id wasn't already in the DB — opt-in via SMTP config, best-effort (never breaks a scrape).

**Architecture:** A new `notifier.py` builds an HTML digest (`build_digest`) and sends it over stdlib `smtplib` (`send_email`), orchestrated by `notify_new_concerts` (no-ops when unconfigured or empty, swallows send errors). `config.py` gains optional `SMTP_*`/`EMAIL_*` fields + a `smtp_configured` helper; `db.py` gains `all_event_ids`. `scraper.run` snapshots existing event_ids before the loop, collects newly-seen concerts, and notifies after `record_run` (skipping the first run on an empty DB).

**Tech Stack:** Python 3 stdlib (`smtplib`, `email.message`, `html`); Flask/SQLite unchanged; pytest with monkeypatch. Run tests with `.venv/bin/pytest`.

---

## Context for the implementer

`config.py` has a `Config` dataclass (fields: spotify_client_id, spotify_client_secret, spotify_refresh_token, ticketmaster_api_key, home_latlong, radius_miles, db_path) and `get_config()` that calls `load_dotenv()` then reads env. `tests/test_config.py` has a `BASE_ENV` dict of the required vars and an autouse fixture `no_dotenv_file` that neutralizes `load_dotenv` (so tests depend only on the patched env). `db.py` has `connect`, `init_db`, `upsert_concert`, `upcoming_concerts`, `all_event_ids`-NOT-yet, with `from typing import Dict, List, Optional, Set, Tuple`. `models.py` has `Concert(event_id, artist_name, venue, city, event_date, ticket_url, latitude=None, longitude=None)` and `LikedSong`. `scraper.py` has `run(conn, config, ran_at, sleep=time.sleep)` that imports `spotify_client`, `ticketmaster_client` as modules and loops artists upserting matched concerts, then `db.record_run(...)`. `tests/test_scraper.py` has helpers `fake_config(db_path)` (constructs a `Config`), `raw(event_id, attraction)` (a `RawEvent`), and imports `from models import Artist, Concert, RawEvent, LikedSong`. Run tests with `.venv/bin/pytest`.

## File structure (this change)
- **Modify** `config.py` — add SMTP/email fields + `smtp_configured`.
- **Modify** `db.py` — add `all_event_ids`.
- **Create** `notifier.py` — `build_digest`, `send_email`, `notify_new_concerts`.
- **Modify** `scraper.py` — new-event detection + first-run guard + notify call.
- **Modify** `.env.example`, `README.md` — SMTP config + app-password docs.
- **Modify/Create** tests: `tests/test_config.py`, `tests/test_db.py`, `tests/test_notifier.py`, `tests/test_scraper.py`.

---

## Task 1: Config SMTP fields + `smtp_configured` + `db.all_event_ids`

**Files:**
- Modify: `config.py`, `db.py`
- Test: `tests/test_config.py`, `tests/test_db.py`

- [ ] **Step 1: Write the failing config tests**

Append to `tests/test_config.py`:
```python
def test_get_config_smtp_defaults(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    for k in ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO", "SMTP_PORT"]:
        monkeypatch.delenv(k, raising=False)

    cfg = config_module.get_config()

    assert cfg.smtp_host == ""
    assert cfg.smtp_port == 587
    assert config_module.smtp_configured(cfg) is False


def test_smtp_configured_true_when_all_present(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    for k, v in {"SMTP_HOST": "smtp.x", "SMTP_USER": "u@x", "SMTP_PASSWORD": "p",
                 "EMAIL_FROM": "u@x", "EMAIL_TO": "me@x"}.items():
        monkeypatch.setenv(k, v)

    cfg = config_module.get_config()

    assert config_module.smtp_configured(cfg) is True
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/pytest tests/test_config.py -k "smtp" -v`
Expected: FAIL (`Config` has no `smtp_host`; no `smtp_configured`).

- [ ] **Step 3: Extend `config.py`**

Add these fields to the `Config` dataclass (after `db_path`, all with defaults):
```python
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = ""
```
In `get_config()`, add these to the `Config(...)` call (after `db_path=...`):
```python
        smtp_host=os.environ.get("SMTP_HOST", ""),
        smtp_port=int(os.environ.get("SMTP_PORT", "587")),
        smtp_user=os.environ.get("SMTP_USER", ""),
        smtp_password=os.environ.get("SMTP_PASSWORD", ""),
        email_from=os.environ.get("EMAIL_FROM", ""),
        email_to=os.environ.get("EMAIL_TO", ""),
```
Add this module-level function:
```python
def smtp_configured(config: Config) -> bool:
    return all([
        config.smtp_host, config.smtp_user, config.smtp_password,
        config.email_from, config.email_to,
    ])
```

- [ ] **Step 4: Write the failing db test**

Append to `tests/test_db.py` (it already has `make_concert`):
```python
def test_all_event_ids(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.upsert_concert(conn, make_concert(event_id="a"))
    db.upsert_concert(conn, make_concert(event_id="b"))

    assert db.all_event_ids(conn) == {"a", "b"}
```

- [ ] **Step 5: Run it to verify it fails**

Run: `.venv/bin/pytest tests/test_db.py::test_all_event_ids -v`
Expected: FAIL (`db` has no `all_event_ids`).

- [ ] **Step 6: Add `all_event_ids` to `db.py`**

```python
def all_event_ids(conn: sqlite3.Connection) -> Set[str]:
    rows = conn.execute("SELECT event_id FROM concerts").fetchall()
    return {r["event_id"] for r in rows}
```
(`Set` is already imported in `db.py`.)

- [ ] **Step 7: Run the tests to verify they pass**

Run: `.venv/bin/pytest tests/test_config.py tests/test_db.py -v`
Expected: PASS (new smtp + all_event_ids tests, existing tests still green).

- [ ] **Step 8: Commit**

```bash
git add config.py db.py tests/test_config.py tests/test_db.py
git commit -m "feat: SMTP config fields + smtp_configured + db.all_event_ids"
```

---

## Task 2: `notifier.build_digest`

**Files:**
- Create: `notifier.py`
- Test: `tests/test_notifier.py`

- [ ] **Step 1: Write the failing test**

Create `tests/test_notifier.py`:
```python
import notifier
from models import Concert


def concert(event_id="e1", artist="Phoebe Bridgers", venue="Red Rocks",
            city="Morrison", date="2026-07-04", url="https://tm/e1"):
    return Concert(event_id=event_id, artist_name=artist, venue=venue, city=city,
                   event_date=date, ticket_url=url, latitude=None, longitude=None)


def test_build_digest_subject_and_links():
    subject, body = notifier.build_digest([
        concert(event_id="e1", artist="Phoebe Bridgers", venue="Red Rocks", url="https://tm/e1"),
        concert(event_id="e2", artist="boygenius", venue="Sinclair", city="Cambridge", url=""),
    ])

    assert subject == "Concert Radar: 2 new shows near you"
    assert "Phoebe Bridgers" in body
    assert "Red Rocks" in body
    assert 'href="https://tm/e1"' in body   # http url -> clickable
    assert "boygenius" in body
    assert "Sinclair" in body
    assert 'href=""' not in body            # empty url -> no anchor


def test_build_digest_singular_subject():
    subject, _ = notifier.build_digest([concert()])
    assert subject == "Concert Radar: 1 new show near you"


def test_build_digest_escapes_fields():
    subject, body = notifier.build_digest([concert(artist="A & B <x>")])
    assert "A &amp; B &lt;x&gt;" in body
    assert "<x>" not in body
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/bin/pytest tests/test_notifier.py -v`
Expected: FAIL (`No module named 'notifier'`).

- [ ] **Step 3: Create `notifier.py` with `build_digest`**

```python
import html as html_lib
from typing import List, Tuple

from models import Concert


def build_digest(concerts: List[Concert]) -> Tuple[str, str]:
    count = len(concerts)
    subject = f"Concert Radar: {count} new show{'s' if count != 1 else ''} near you"

    items = []
    for c in concerts:
        artist = html_lib.escape(c.artist_name)
        date = html_lib.escape(c.event_date)
        location = html_lib.escape(c.venue)
        if c.city:
            location += ", " + html_lib.escape(c.city)
        if c.ticket_url and c.ticket_url.startswith("http"):
            link = f' &middot; <a href="{html_lib.escape(c.ticket_url)}">Buy tickets</a>'
        else:
            link = ""
        items.append(
            f"<li><strong>{artist}</strong> &mdash; {date} &mdash; {location}{link}</li>"
        )

    body = (
        "<h2>New concerts near you</h2>\n<ul>\n"
        + "\n".join(items)
        + "\n</ul>"
    )
    return subject, body
```

- [ ] **Step 4: Run it to verify it passes**

Run: `.venv/bin/pytest tests/test_notifier.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add notifier.py tests/test_notifier.py
git commit -m "feat: notifier.build_digest renders HTML concert digest"
```

---

## Task 3: `notifier.send_email`

**Files:**
- Modify: `notifier.py`
- Test: `tests/test_notifier.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_notifier.py` (add `from config import Config` at the top):
```python
def smtp_config():
    return Config(
        spotify_client_id="x", spotify_client_secret="x", spotify_refresh_token="x",
        ticketmaster_api_key="x", home_latlong="0,0", radius_miles=50, db_path=":memory:",
        smtp_host="smtp.x", smtp_port=587, smtp_user="user@x", smtp_password="pw",
        email_from="user@x", email_to="me@x",
    )


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.calls = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        self.calls.append(("send", msg["Subject"], msg["From"], msg["To"]))


def test_send_email_uses_smtp_starttls_login_send(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(notifier.smtplib, "SMTP", FakeSMTP)

    notifier.send_email(smtp_config(), "Subj", "<p>hi</p>")

    s = FakeSMTP.instances[0]
    assert (s.host, s.port) == ("smtp.x", 587)
    assert "starttls" in s.calls
    assert ("login", "user@x", "pw") in s.calls
    assert ("send", "Subj", "user@x", "me@x") in s.calls
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/bin/pytest tests/test_notifier.py::test_send_email_uses_smtp_starttls_login_send -v`
Expected: FAIL (`notifier` has no `smtplib` / `send_email`).

- [ ] **Step 3: Add `send_email` to `notifier.py`**

Add these imports at the top of `notifier.py` (keep the existing `html` import):
```python
import smtplib
from email.message import EmailMessage

from config import Config
```
Add the function:
```python
def send_email(config: Config, subject: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = config.email_from
    msg["To"] = config.email_to
    msg.set_content("New concerts near you — view this email in an HTML-capable client.")
    msg.add_alternative(html, subtype="html")

    with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(config.smtp_user, config.smtp_password)
        smtp.send_message(msg)
```

- [ ] **Step 4: Run it to verify it passes**

Run: `.venv/bin/pytest tests/test_notifier.py -v`
Expected: PASS (build_digest tests + send_email test).

- [ ] **Step 5: Commit**

```bash
git add notifier.py tests/test_notifier.py
git commit -m "feat: notifier.send_email sends digest over SMTP/STARTTLS"
```

---

## Task 4: `notifier.notify_new_concerts` orchestrator

**Files:**
- Modify: `notifier.py`
- Test: `tests/test_notifier.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_notifier.py`:
```python
def unconfigured_config():
    cfg = smtp_config()
    cfg.smtp_host = ""  # missing one required field disables email
    return cfg


def test_notify_no_op_when_unconfigured(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda *a: sent.append(a))

    assert notifier.notify_new_concerts(unconfigured_config(), [concert()]) is False
    assert sent == []


def test_notify_no_op_when_no_concerts(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda *a: sent.append(a))

    assert notifier.notify_new_concerts(smtp_config(), []) is False
    assert sent == []


def test_notify_sends_when_configured(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda cfg, subj, html: sent.append((subj, html)))

    assert notifier.notify_new_concerts(smtp_config(), [concert()]) is True
    assert len(sent) == 1
    assert sent[0][0] == "Concert Radar: 1 new show near you"


def test_notify_swallows_send_failure(monkeypatch):
    def boom(*a):
        raise RuntimeError("smtp down")
    monkeypatch.setattr(notifier, "send_email", boom)

    assert notifier.notify_new_concerts(smtp_config(), [concert()]) is False
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/pytest tests/test_notifier.py -k "notify" -v`
Expected: FAIL (`notify_new_concerts` not defined).

- [ ] **Step 3: Add `notify_new_concerts` to `notifier.py`**

Update the config import to also bring in `smtp_configured`:
```python
from config import Config, smtp_configured
```
Add the function:
```python
def notify_new_concerts(config: Config, concerts: List[Concert]) -> bool:
    if not concerts or not smtp_configured(config):
        return False
    subject, html = build_digest(concerts)
    try:
        send_email(config, subject, html)
    except Exception as exc:  # best-effort: never propagate to the scrape
        print(f"[notifier] email send failed: {exc}")
        return False
    return True
```

- [ ] **Step 4: Run the notifier suite**

Run: `.venv/bin/pytest tests/test_notifier.py -v`
Expected: PASS (all notifier tests).

- [ ] **Step 5: Commit**

```bash
git add notifier.py tests/test_notifier.py
git commit -m "feat: notify_new_concerts orchestrator (no-op unconfigured, best-effort)"
```

---

## Task 5: Scraper integration — new-event detection + first-run guard

**Files:**
- Modify: `scraper.py`
- Test: `tests/test_scraper.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_scraper.py` (it already imports `db`, `scraper`, `Concert`, `LikedSong`, and has `fake_config`/`raw`):
```python
def test_run_notifies_only_new_events(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    # pre-existing concert: table is non-empty (passes first-run guard) and "known" is already seen
    db.upsert_concert(conn, Concert("known", "Phoebe Bridgers", "V", "C",
                                    "2099-01-01", "https://x", None, None))

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "S", "u", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())
    monkeypatch.setattr(scraper.ticketmaster_client, "search_events",
                        lambda name, latlong, radius, key, **kw: [
                            raw("known", "Phoebe Bridgers"), raw("fresh", "Phoebe Bridgers")])
    captured = []
    monkeypatch.setattr(scraper.notifier, "notify_new_concerts",
                        lambda config, concerts: captured.append([c.event_id for c in concerts]))

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    assert captured == [["fresh"]]  # only the brand-new event, not the known one


def test_run_skips_notify_on_first_run(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)  # empty concerts table -> first run

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "S", "u", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())
    monkeypatch.setattr(scraper.ticketmaster_client, "search_events",
                        lambda name, latlong, radius, key, **kw: [raw("fresh", "Phoebe Bridgers")])
    called = []
    monkeypatch.setattr(scraper.notifier, "notify_new_concerts",
                        lambda config, concerts: called.append(concerts))

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    assert called == []  # empty DB at start -> no notification
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/pytest tests/test_scraper.py -k "notif or first_run" -v`
Expected: FAIL (`scraper` has no `notifier` attribute; new-event logic absent).

- [ ] **Step 3: Wire the notifier into `scraper.py`**

Add `import notifier` with the other module imports at the top of `scraper.py` (alongside `import spotify_client`, `import ticketmaster_client`).

In `run`, immediately before the `for artist in artists:` loop, add:
```python
    pre_existing = db.all_event_ids(conn)
    new_by_id = {}
```
Inside the loop, where concerts are upserted, change:
```python
            for concert in matcher.filter_by_artist(artist.name, raw_events):
                db.upsert_concert(conn, concert)
                concert_count += 1
```
to:
```python
            for concert in matcher.filter_by_artist(artist.name, raw_events):
                db.upsert_concert(conn, concert)
                concert_count += 1
                if concert.event_id not in pre_existing and concert.event_id not in new_by_id:
                    new_by_id[concert.event_id] = concert
```
After the existing `db.record_run(...)` call (keep it as-is), add:
```python
    if pre_existing and new_by_id:  # skip notification on first run (empty DB)
        notifier.notify_new_concerts(config, list(new_by_id.values()))
```

- [ ] **Step 4: Run them to verify they pass**

Run: `.venv/bin/pytest tests/test_scraper.py -v`
Expected: PASS — the two new tests AND all existing scraper tests (the existing ones seed empty DBs, so the first-run guard means they never invoke the notifier).

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/pytest -q`
Expected: everything green.

- [ ] **Step 6: Commit**

```bash
git add scraper.py tests/test_scraper.py
git commit -m "feat: scraper emails digest of newly-seen concerts (first-run guarded)"
```

---

## Task 6: Config docs — `.env.example` + README

No automated tests (docs only).

- [ ] **Step 1: Add the SMTP block to `.env.example`**

Append to `.env.example`:
```
# Email notifications (optional — leave blank to disable).
# Use an app password (see README), not your normal account password.
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
EMAIL_FROM=
EMAIL_TO=
```

- [ ] **Step 2: Add an "Email notifications" section to `README.md`**

Insert after the credentials list in `README.md`:
````markdown
## Email notifications (optional)

After each scrape, Concert Radar can email you an HTML digest of concerts that
are newly listed since the last run. It's off until you fill in the `SMTP_*` /
`EMAIL_*` values in `.env`.

You need an **app password** (a dedicated password your email provider generates
for scripts when 2-factor auth is on — not your normal password):

- **Gmail:** enable 2-Step Verification, then create one at
  https://myaccount.google.com/apppasswords. Use `SMTP_HOST=smtp.gmail.com`,
  `SMTP_PORT=587`, `SMTP_USER`/`EMAIL_FROM` = your address, `SMTP_PASSWORD` = the
  16-char app password, `EMAIL_TO` = where digests go.
- **Outlook.com:** enable two-step verification at account.microsoft.com, create
  an app password under Advanced security options, and use
  `SMTP_HOST=smtp-mail.outlook.com`, `SMTP_PORT=587`.

If any of `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO` is
blank, notifications are silently disabled. The first scrape on a brand-new
`data.db` does not email (so you aren't blasted with your whole backlog).
````

- [ ] **Step 3: Verify the suite still passes**

Run: `.venv/bin/pytest -q`
Expected: green (docs-only change, nothing broken).

- [ ] **Step 4: Commit**

```bash
git add .env.example README.md
git commit -m "docs: document optional SMTP email notifications + app passwords"
```

---

## Self-Review Notes

- **Spec coverage:** SMTP config fields + `smtp_configured` (Task 1); `db.all_event_ids` (Task 1); `build_digest` HTML+escaping (Task 2); `send_email` STARTTLS/login/send (Task 3); `notify_new_concerts` no-op/best-effort (Task 4); scraper new-event detection + first-run guard + notify call (Task 5); `.env.example` + README app-password docs (Task 6). Every spec section maps to a task.
- **Placeholder scan:** none — all steps have concrete code/commands.
- **Type consistency:** `Config` gains defaulted SMTP fields so existing `fake_config(...)`/`cfg(...)` constructors (which omit them) still work. `build_digest(concerts) -> (subject, html)` is produced in Task 2 and consumed identically by `notify_new_concerts` (Task 4) and the scraper (Task 5). `send_email(config, subject, html)` signature matches its monkeypatched stand-ins in Task 4 (`lambda cfg, subj, html`). `notify_new_concerts(config, concerts)` matches the scraper call (Task 5) and the test stubs. `all_event_ids(conn) -> Set[str]` defined Task 1, used Task 5. `notifier` is imported as a module in `scraper.py` so `scraper.notifier.notify_new_concerts` is monkeypatchable.
- **Cross-task safety:** existing scraper tests seed empty DBs, so the first-run guard (`if pre_existing and new_by_id`) means they never call the notifier — no changes needed to them, and no real SMTP is ever hit in tests.
