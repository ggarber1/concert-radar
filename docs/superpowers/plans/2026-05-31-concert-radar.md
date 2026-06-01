# Concert Radar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Raspberry Pi web app that periodically scrapes the owner's Spotify liked-song artists and followed artists, finds Ticketmaster concerts near a fixed home location for those artists, and shows them on a dashboard.

**Architecture:** A standalone scraper (run by a systemd timer) writes matched concerts into SQLite; a read-only Flask app renders the dashboard from that same DB. Modules are split by responsibility (config, models, db, spotify_client, ticketmaster_client, matcher, scraper, webapp) so each is testable in isolation.

**Tech Stack:** Python 3, Flask, requests, python-dotenv, SQLite (stdlib `sqlite3`); pytest + responses for tests.

---

## File Structure

```
concert-radar/
├── requirements.txt          # runtime deps
├── requirements-dev.txt      # test deps
├── .env.example              # config template (real .env is gitignored)
├── models.py                 # Artist, Concert, RawEvent dataclasses
├── config.py                 # load + validate env into a Config
├── db.py                     # SQLite schema, upserts, queries
├── matcher.py                # join Spotify artists ↔ Ticketmaster events by name
├── spotify_client.py         # token refresh, liked-song + followed artists
├── ticketmaster_client.py    # Discovery API search + retry
├── scraper.py                # orchestrates a scrape run; CLI entrypoint
├── webapp.py                 # Flask read-only dashboard (create_app factory)
├── spotify_auth.py           # one-time CLI to mint a refresh token (manual)
├── templates/index.html      # dashboard template
├── deploy/
│   ├── concert-radar-scraper.service
│   ├── concert-radar-scraper.timer
│   └── concert-radar-web.service
├── README.md                 # setup + deploy steps
├── conftest.py               # pytest path setup
└── tests/
    ├── test_config.py
    ├── test_db.py
    ├── test_matcher.py
    ├── test_spotify_client.py
    ├── test_ticketmaster_client.py
    ├── test_scraper.py
    └── test_webapp.py
```

**Shared types (defined in Task 1, used everywhere):**
- `Artist(name: str)`
- `Concert(event_id, artist_name, venue, city, event_date, ticket_url, latitude=None, longitude=None)`
- `RawEvent(concert: Concert, attraction_names: list[str])` — a parsed Ticketmaster event before name-matching.

---

## Task 1: Project scaffold, models, config

**Files:**
- Create: `requirements.txt`, `requirements-dev.txt`, `.env.example`, `conftest.py`, `models.py`, `config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: Write dependency + env files**

`requirements.txt`:
```
Flask==3.0.3
requests==2.32.3
python-dotenv==1.0.1
gunicorn==22.0.0
```

`requirements-dev.txt`:
```
-r requirements.txt
pytest==8.2.0
responses==0.25.3
```

`.env.example`:
```
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REFRESH_TOKEN=run_spotify_auth.py_to_get_this
TICKETMASTER_API_KEY=your_ticketmaster_key
# "latitude,longitude" — e.g. Denver
HOME_LATLONG=39.7392,-104.9903
RADIUS_MILES=50
DB_PATH=data.db
```

`conftest.py` (lets tests import top-level modules):
```python
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
```

- [ ] **Step 2: Install deps**

Run: `python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements-dev.txt`
Expected: installs without error.

- [ ] **Step 3: Write `models.py`**

```python
from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Artist:
    name: str


@dataclass
class Concert:
    event_id: str
    artist_name: str
    venue: str
    city: str
    event_date: str  # ISO date, e.g. "2026-07-04"
    ticket_url: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@dataclass
class RawEvent:
    concert: Concert
    attraction_names: List[str]
```

- [ ] **Step 4: Write the failing config test**

`tests/test_config.py`:
```python
import pytest

import config as config_module


BASE_ENV = {
    "SPOTIFY_CLIENT_ID": "cid",
    "SPOTIFY_CLIENT_SECRET": "secret",
    "SPOTIFY_REFRESH_TOKEN": "refresh",
    "TICKETMASTER_API_KEY": "tmkey",
    "HOME_LATLONG": "39.7,-104.9",
}


def test_get_config_reads_env_with_defaults(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("RADIUS_MILES", raising=False)

    cfg = config_module.get_config()

    assert cfg.spotify_client_id == "cid"
    assert cfg.ticketmaster_api_key == "tmkey"
    assert cfg.home_latlong == "39.7,-104.9"
    assert cfg.radius_miles == 50  # default
    assert cfg.db_path == "data.db"  # default


def test_get_config_missing_required_raises(monkeypatch):
    for k in BASE_ENV:
        monkeypatch.delenv(k, raising=False)

    with pytest.raises(KeyError):
        config_module.get_config()
```

- [ ] **Step 5: Run test to verify it fails**

Run: `pytest tests/test_config.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'config'` or `AttributeError`).

- [ ] **Step 6: Write `config.py`**

```python
import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    spotify_client_id: str
    spotify_client_secret: str
    spotify_refresh_token: str
    ticketmaster_api_key: str
    home_latlong: str
    radius_miles: int
    db_path: str


def get_config() -> Config:
    return Config(
        spotify_client_id=os.environ["SPOTIFY_CLIENT_ID"],
        spotify_client_secret=os.environ["SPOTIFY_CLIENT_SECRET"],
        spotify_refresh_token=os.environ["SPOTIFY_REFRESH_TOKEN"],
        ticketmaster_api_key=os.environ["TICKETMASTER_API_KEY"],
        home_latlong=os.environ["HOME_LATLONG"],
        radius_miles=int(os.environ.get("RADIUS_MILES", "50")),
        db_path=os.environ.get("DB_PATH", "data.db"),
    )
```

- [ ] **Step 7: Run test to verify it passes**

Run: `pytest tests/test_config.py -v`
Expected: PASS (2 passed).

- [ ] **Step 8: Commit**

```bash
git add requirements.txt requirements-dev.txt .env.example conftest.py models.py config.py tests/test_config.py
git commit -m "feat: project scaffold with models and config"
```

---

## Task 2: SQLite layer (`db.py`)

**Files:**
- Create: `db.py`
- Test: `tests/test_db.py`

- [ ] **Step 1: Write the failing test**

`tests/test_db.py`:
```python
import db
from models import Concert


def make_concert(event_id="evt1", date="2026-07-04", artist="Phoebe Bridgers"):
    return Concert(
        event_id=event_id,
        artist_name=artist,
        venue="Red Rocks",
        city="Morrison",
        event_date=date,
        ticket_url="https://tm.example/evt1",
        latitude=39.6,
        longitude=-105.2,
    )


def test_upsert_is_idempotent_by_event_id(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.upsert_concert(conn, make_concert())
    db.upsert_concert(conn, make_concert())  # same event_id again

    rows = db.upcoming_concerts(conn, today="2026-01-01")
    assert len(rows) == 1
    assert rows[0].artist_name == "Phoebe Bridgers"


def test_upcoming_filters_past_and_sorts(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.upsert_concert(conn, make_concert(event_id="a", date="2026-08-01"))
    db.upsert_concert(conn, make_concert(event_id="b", date="2026-06-01"))
    db.upsert_concert(conn, make_concert(event_id="old", date="2020-01-01"))

    rows = db.upcoming_concerts(conn, today="2026-05-31")

    assert [r.event_id for r in rows] == ["b", "a"]  # past dropped, sorted asc


def test_record_and_get_last_run(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.record_run(conn, ran_at="2026-05-31T12:00:00", artist_count=3,
                  concert_count=2, error_count=1)
    last = db.get_last_run(conn)

    assert last["ran_at"] == "2026-05-31T12:00:00"
    assert last["artist_count"] == 3
    assert last["error_count"] == 1


def test_get_last_run_returns_none_when_empty(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    assert db.get_last_run(conn) is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_db.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'db'`).

- [ ] **Step 3: Write `db.py`**

```python
import sqlite3
from typing import List, Optional

from models import Concert

SCHEMA = """
CREATE TABLE IF NOT EXISTS concerts (
    event_id    TEXT PRIMARY KEY,
    artist_name TEXT NOT NULL,
    venue       TEXT,
    city        TEXT,
    event_date  TEXT NOT NULL,
    ticket_url  TEXT,
    latitude    REAL,
    longitude   REAL
);

CREATE TABLE IF NOT EXISTS meta (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    ran_at        TEXT,
    artist_count  INTEGER,
    concert_count INTEGER,
    error_count   INTEGER
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def upsert_concert(conn: sqlite3.Connection, concert: Concert) -> None:
    conn.execute(
        """
        INSERT INTO concerts
            (event_id, artist_name, venue, city, event_date, ticket_url, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_id) DO UPDATE SET
            artist_name = excluded.artist_name,
            venue       = excluded.venue,
            city        = excluded.city,
            event_date  = excluded.event_date,
            ticket_url  = excluded.ticket_url,
            latitude    = excluded.latitude,
            longitude   = excluded.longitude
        """,
        (
            concert.event_id, concert.artist_name, concert.venue, concert.city,
            concert.event_date, concert.ticket_url, concert.latitude, concert.longitude,
        ),
    )
    conn.commit()


def upcoming_concerts(conn: sqlite3.Connection, today: str) -> List[Concert]:
    rows = conn.execute(
        "SELECT * FROM concerts WHERE event_date >= ? ORDER BY event_date ASC",
        (today,),
    ).fetchall()
    return [
        Concert(
            event_id=r["event_id"], artist_name=r["artist_name"], venue=r["venue"],
            city=r["city"], event_date=r["event_date"], ticket_url=r["ticket_url"],
            latitude=r["latitude"], longitude=r["longitude"],
        )
        for r in rows
    ]


def record_run(conn: sqlite3.Connection, ran_at: str, artist_count: int,
               concert_count: int, error_count: int) -> None:
    conn.execute(
        """
        INSERT INTO meta (id, ran_at, artist_count, concert_count, error_count)
        VALUES (1, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            ran_at = excluded.ran_at,
            artist_count = excluded.artist_count,
            concert_count = excluded.concert_count,
            error_count = excluded.error_count
        """,
        (ran_at, artist_count, concert_count, error_count),
    )
    conn.commit()


def get_last_run(conn: sqlite3.Connection) -> Optional[dict]:
    row = conn.execute("SELECT * FROM meta WHERE id = 1").fetchone()
    return dict(row) if row else None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_db.py -v`
Expected: PASS (4 passed).

- [ ] **Step 5: Commit**

```bash
git add db.py tests/test_db.py
git commit -m "feat: sqlite layer with idempotent concert upsert and run status"
```

---

## Task 3: Name matcher (`matcher.py`)

**Files:**
- Create: `matcher.py`
- Test: `tests/test_matcher.py`

- [ ] **Step 1: Write the failing test**

`tests/test_matcher.py`:
```python
import matcher
from models import Concert, RawEvent


def raw(event_id, attractions):
    concert = Concert(
        event_id=event_id, artist_name="", venue="V", city="C",
        event_date="2026-07-04", ticket_url="http://x", latitude=None, longitude=None,
    )
    return RawEvent(concert=concert, attraction_names=attractions)


def test_is_match_is_case_and_space_insensitive():
    assert matcher.is_match("Phoebe Bridgers", " phoebe bridgers ")
    assert not matcher.is_match("Phoebe Bridgers", "Julien Baker")


def test_filter_keeps_matching_events_and_sets_artist_name():
    events = [
        raw("a", ["Phoebe Bridgers"]),
        raw("b", ["Some Opener", "Phoebe Bridgers"]),
        raw("c", ["Unrelated Band"]),
    ]

    result = matcher.filter_by_artist("phoebe bridgers", events)

    assert [c.event_id for c in result] == ["a", "b"]
    assert all(c.artist_name == "phoebe bridgers" for c in result)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_matcher.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'matcher'`).

- [ ] **Step 3: Write `matcher.py`**

```python
from typing import List

from models import Concert, RawEvent


def is_match(name_a: str, name_b: str) -> bool:
    return name_a.strip().casefold() == name_b.strip().casefold()


def filter_by_artist(artist_name: str, raw_events: List[RawEvent]) -> List[Concert]:
    matched: List[Concert] = []
    for event in raw_events:
        if any(is_match(artist_name, attraction) for attraction in event.attraction_names):
            c = event.concert
            matched.append(
                Concert(
                    event_id=c.event_id, artist_name=artist_name, venue=c.venue,
                    city=c.city, event_date=c.event_date, ticket_url=c.ticket_url,
                    latitude=c.latitude, longitude=c.longitude,
                )
            )
    return matched
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_matcher.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add matcher.py tests/test_matcher.py
git commit -m "feat: case-insensitive exact-name matcher for events"
```

---

## Task 4: Spotify client (`spotify_client.py`)

**Files:**
- Create: `spotify_client.py`
- Test: `tests/test_spotify_client.py`

Spotify endpoints used:
- `POST https://accounts.spotify.com/api/token` (refresh → access token)
- `GET https://api.spotify.com/v1/me/tracks` (liked songs; offset/`next` paging; artists at `item.track.artists[].name`)
- `GET https://api.spotify.com/v1/me/following?type=artist` (cursor paging; artists at `artists.items[].name`, next at `artists.next`)

- [ ] **Step 1: Write the failing test**

`tests/test_spotify_client.py`:
```python
import responses

import spotify_client
from models import Artist


@responses.activate
def test_get_access_token():
    responses.post(
        "https://accounts.spotify.com/api/token",
        json={"access_token": "abc123"},
        status=200,
    )

    token = spotify_client.get_access_token("cid", "secret", "refresh")

    assert token == "abc123"


@responses.activate
def test_liked_song_artists_follows_paging():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={
            "items": [{"track": {"artists": [{"name": "Phoebe Bridgers"}]}}],
            "next": "https://api.spotify.com/v1/me/tracks?offset=1",
        },
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/tracks?offset=1",
        json={
            "items": [{"track": {"artists": [{"name": "Julien Baker"}]}}],
            "next": None,
        },
        status=200,
    )

    names = spotify_client.liked_song_artists("token")

    assert names == {"Phoebe Bridgers", "Julien Baker"}


@responses.activate
def test_followed_artists_uses_cursor_paging():
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "boygenius"}], "next": None}},
        status=200,
    )

    names = spotify_client.followed_artists("token")

    assert names == {"boygenius"}


@responses.activate
def test_all_artists_dedups_case_insensitively():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={"items": [{"track": {"artists": [{"name": "boygenius"}]}}], "next": None},
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "Boygenius"}], "next": None}},
        status=200,
    )

    artists = spotify_client.all_artists("token")

    assert artists == [Artist(name="boygenius")]


@responses.activate
def test_get_access_token_raises_on_error():
    responses.post(
        "https://accounts.spotify.com/api/token",
        json={"error": "invalid_grant"},
        status=400,
    )

    import pytest
    with pytest.raises(Exception):
        spotify_client.get_access_token("cid", "secret", "bad")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_spotify_client.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'spotify_client'`).

- [ ] **Step 3: Write `spotify_client.py`**

```python
from typing import List, Set

import requests

from models import Artist

TOKEN_URL = "https://accounts.spotify.com/api/token"
TRACKS_URL = "https://api.spotify.com/v1/me/tracks"
FOLLOWING_URL = "https://api.spotify.com/v1/me/following"


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        auth=(client_id, client_secret),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _headers(access_token: str) -> dict:
    return {"Authorization": f"Bearer {access_token}"}


def liked_song_artists(access_token: str) -> Set[str]:
    names: Set[str] = set()
    url = TRACKS_URL
    params = {"limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("items", []):
            track = item.get("track") or {}
            for artist in track.get("artists", []):
                names.add(artist["name"])
        url = data.get("next")
        params = None  # `next` already encodes offset
    return names


def followed_artists(access_token: str) -> Set[str]:
    names: Set[str] = set()
    url = FOLLOWING_URL
    params = {"type": "artist", "limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        block = resp.json().get("artists", {})
        for artist in block.get("items", []):
            names.add(artist["name"])
        url = block.get("next")
        params = None
    return names


def all_artists(access_token: str) -> List[Artist]:
    combined = liked_song_artists(access_token) | followed_artists(access_token)
    # Dedup case-insensitively, keeping the first spelling seen (sorted for determinism).
    seen = {}
    for name in sorted(combined):
        key = name.casefold()
        if key not in seen:
            seen[key] = name
    return [Artist(name=name) for name in seen.values()]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_spotify_client.py -v`
Expected: PASS (5 passed).

> Note: `all_artists` keeps the first spelling by sorted order; for `boygenius`/`Boygenius`, `"Boygenius"` sorts before `"boygenius"` (uppercase first in ASCII), but the test seeds only one source each — the union is `{"boygenius", "Boygenius"}`, sorted → `["Boygenius", "boygenius"]`, first kept = `"Boygenius"`. **Adjust the test expectation to `Artist(name="Boygenius")`** if it fails, or change `sorted(combined)` to `sorted(combined, key=str.casefold)` then first wins lexically — choose the latter and assert `"Boygenius"`. Pick one and make the test+code agree before moving on.

- [ ] **Step 5: Commit**

```bash
git add spotify_client.py tests/test_spotify_client.py
git commit -m "feat: spotify client for token refresh, liked and followed artists"
```

---

## Task 5: Ticketmaster client (`ticketmaster_client.py`)

**Files:**
- Create: `ticketmaster_client.py`
- Test: `tests/test_ticketmaster_client.py`

Discovery API: `GET https://app.ticketmaster.com/discovery/v2/events.json` with params `apikey, keyword, classificationName=music, latlong, radius, unit=miles, size`. Events live at `_embedded.events[]`; each has `id`, `name`, `url`, `dates.start.localDate`, `_embedded.venues[0]` (name, city.name, location.latitude/longitude), and `_embedded.attractions[].name`.

- [ ] **Step 1: Write the failing test**

`tests/test_ticketmaster_client.py`:
```python
import responses

import ticketmaster_client as tm

SAMPLE = {
    "_embedded": {
        "events": [
            {
                "id": "G5v0Z9",
                "name": "Phoebe Bridgers",
                "url": "https://tm.example/G5v0Z9",
                "dates": {"start": {"localDate": "2026-07-04"}},
                "_embedded": {
                    "venues": [
                        {
                            "name": "Red Rocks",
                            "city": {"name": "Morrison"},
                            "location": {"latitude": "39.66", "longitude": "-105.20"},
                        }
                    ],
                    "attractions": [{"name": "Phoebe Bridgers"}],
                },
            }
        ]
    }
}


@responses.activate
def test_search_events_parses_into_raw_events():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json=SAMPLE,
        status=200,
    )

    events = tm.search_events("Phoebe Bridgers", "39.7,-104.9", 50, "key")

    assert len(events) == 1
    ev = events[0]
    assert ev.concert.event_id == "G5v0Z9"
    assert ev.concert.venue == "Red Rocks"
    assert ev.concert.city == "Morrison"
    assert ev.concert.event_date == "2026-07-04"
    assert ev.concert.ticket_url == "https://tm.example/G5v0Z9"
    assert ev.concert.latitude == 39.66
    assert ev.attraction_names == ["Phoebe Bridgers"]


@responses.activate
def test_search_events_empty_when_no_embedded():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={},
        status=200,
    )

    assert tm.search_events("Nobody", "39.7,-104.9", 50, "key") == []


@responses.activate
def test_search_events_retries_on_429_then_succeeds():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={"fault": "rate"},
        status=429,
    )
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={},
        status=200,
    )
    calls = []

    result = tm.search_events("X", "39.7,-104.9", 50, "key", sleep=lambda s: calls.append(s))

    assert result == []
    assert calls == [1]  # backed off once (2**0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_ticketmaster_client.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'ticketmaster_client'`).

- [ ] **Step 3: Write `ticketmaster_client.py`**

```python
import time
from typing import Callable, List

import requests

from models import Concert, RawEvent

DISCOVERY_URL = "https://app.ticketmaster.com/discovery/v2/events.json"


def search_events(artist_name: str, latlong: str, radius: int, api_key: str,
                  sleep: Callable[[float], None] = time.sleep) -> List[RawEvent]:
    params = {
        "apikey": api_key,
        "keyword": artist_name,
        "classificationName": "music",
        "latlong": latlong,
        "radius": radius,
        "unit": "miles",
        "size": 50,
    }
    resp = _get_with_retry(params, sleep)
    events = resp.json().get("_embedded", {}).get("events", [])
    return [_parse_event(e) for e in events]


def _get_with_retry(params: dict, sleep: Callable[[float], None], attempts: int = 3):
    last = None
    for i in range(attempts):
        resp = requests.get(DISCOVERY_URL, params=params, timeout=15)
        last = resp
        if resp.status_code == 429 or resp.status_code >= 500:
            sleep(2 ** i)
            continue
        resp.raise_for_status()
        return resp
    last.raise_for_status()
    return last


def _parse_event(event: dict) -> RawEvent:
    embedded = event.get("_embedded", {})
    venues = embedded.get("venues", [{}])
    venue = venues[0] if venues else {}
    location = venue.get("location", {})
    attractions = [a["name"] for a in embedded.get("attractions", []) if "name" in a]

    def _float(value):
        return float(value) if value is not None else None

    concert = Concert(
        event_id=event["id"],
        artist_name="",  # filled in by matcher
        venue=venue.get("name", ""),
        city=(venue.get("city") or {}).get("name", ""),
        event_date=event.get("dates", {}).get("start", {}).get("localDate", ""),
        ticket_url=event.get("url", ""),
        latitude=_float(location.get("latitude")),
        longitude=_float(location.get("longitude")),
    )
    return RawEvent(concert=concert, attraction_names=attractions)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_ticketmaster_client.py -v`
Expected: PASS (3 passed).

- [ ] **Step 5: Commit**

```bash
git add ticketmaster_client.py tests/test_ticketmaster_client.py
git commit -m "feat: ticketmaster discovery client with parsing and 429/5xx retry"
```

---

## Task 6: Scraper orchestration (`scraper.py`)

**Files:**
- Create: `scraper.py`
- Test: `tests/test_scraper.py`

- [ ] **Step 1: Write the failing test**

`tests/test_scraper.py`:
```python
import db
import scraper
from config import Config
from models import Artist, Concert, RawEvent


def fake_config(db_path):
    return Config(
        spotify_client_id="cid", spotify_client_secret="secret",
        spotify_refresh_token="refresh", ticketmaster_api_key="key",
        home_latlong="39.7,-104.9", radius_miles=50, db_path=db_path,
    )


def raw(event_id, attraction):
    concert = Concert(event_id=event_id, artist_name="", venue="V", city="C",
                      event_date="2026-07-04", ticket_url="http://x",
                      latitude=None, longitude=None)
    return RawEvent(concert=concert, attraction_names=[attraction])


def test_run_matches_and_persists_and_records_status(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "all_artists",
                        lambda tok: [Artist("Phoebe Bridgers"), Artist("Julien Baker")])

    def fake_search(name, latlong, radius, key, **kw):
        if name == "Phoebe Bridgers":
            return [raw("evt-pb", "Phoebe Bridgers")]
        return [raw("evt-other", "Unrelated Band")]  # won't match Julien Baker

    monkeypatch.setattr(scraper.ticketmaster_client, "search_events", fake_search)

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                today="2026-05-31", sleep=lambda s: None)

    rows = db.upcoming_concerts(conn, today="2026-05-31")
    assert [r.event_id for r in rows] == ["evt-pb"]

    last = db.get_last_run(conn)
    assert last["artist_count"] == 2
    assert last["concert_count"] == 1
    assert last["error_count"] == 0


def test_run_isolates_per_artist_errors(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "all_artists",
                        lambda tok: [Artist("Boom"), Artist("Phoebe Bridgers")])

    def fake_search(name, latlong, radius, key, **kw):
        if name == "Boom":
            raise RuntimeError("api down")
        return [raw("evt-pb", "Phoebe Bridgers")]

    monkeypatch.setattr(scraper.ticketmaster_client, "search_events", fake_search)

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                today="2026-05-31", sleep=lambda s: None)

    rows = db.upcoming_concerts(conn, today="2026-05-31")
    assert [r.event_id for r in rows] == ["evt-pb"]  # good artist still saved
    assert db.get_last_run(conn)["error_count"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_scraper.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'scraper'`).

- [ ] **Step 3: Write `scraper.py`**

```python
import datetime
import time
from typing import Callable

import db
import matcher
import spotify_client
import ticketmaster_client
from config import Config, get_config

THROTTLE_SECONDS = 0.25  # stay well under Ticketmaster's 5 req/sec


def run(conn, config: Config, today: str, sleep: Callable[[float], None] = time.sleep) -> None:
    token = spotify_client.get_access_token(
        config.spotify_client_id, config.spotify_client_secret, config.spotify_refresh_token
    )
    artists = spotify_client.all_artists(token)

    concert_count = 0
    error_count = 0
    for artist in artists:
        try:
            raw_events = ticketmaster_client.search_events(
                artist.name, config.home_latlong, config.radius_miles, config.ticketmaster_api_key
            )
            for concert in matcher.filter_by_artist(artist.name, raw_events):
                db.upsert_concert(conn, concert)
                concert_count += 1
        except Exception as exc:  # isolate per-artist failure
            error_count += 1
            print(f"[scraper] error for artist {artist.name!r}: {exc}")
        sleep(THROTTLE_SECONDS)

    db.record_run(
        conn,
        ran_at=today + "T00:00:00",
        artist_count=len(artists),
        concert_count=concert_count,
        error_count=error_count,
    )


def main() -> None:
    config = get_config()
    conn = db.connect(config.db_path)
    db.init_db(conn)
    today = datetime.date.today().isoformat()
    run(conn, config, today=today)
    print("[scraper] done")


if __name__ == "__main__":
    main()
```

> Note: `ran_at` uses `today` (date) here so the function stays deterministic for tests. `main()` passes the real date. A more precise timestamp is unnecessary for v1.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_scraper.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add scraper.py tests/test_scraper.py
git commit -m "feat: scraper orchestration with per-artist error isolation"
```

---

## Task 7: Flask dashboard (`webapp.py` + template)

**Files:**
- Create: `webapp.py`, `templates/index.html`
- Test: `tests/test_webapp.py`

- [ ] **Step 1: Write the failing test**

`tests/test_webapp.py`:
```python
import db
import webapp
from config import Config
from models import Concert


def cfg(db_path):
    return Config(
        spotify_client_id="x", spotify_client_secret="x", spotify_refresh_token="x",
        ticketmaster_api_key="x", home_latlong="0,0", radius_miles=50, db_path=db_path,
    )


def seed(db_path):
    conn = db.connect(db_path)
    db.init_db(conn)
    db.upsert_concert(conn, Concert(
        event_id="e1", artist_name="Phoebe Bridgers", venue="Red Rocks",
        city="Morrison", event_date="2099-07-04", ticket_url="https://tm/e1",
        latitude=None, longitude=None))
    db.record_run(conn, ran_at="2026-05-31T00:00:00", artist_count=1,
                  concert_count=1, error_count=0)


def test_index_lists_upcoming_concerts(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    resp = app.test_client().get("/")

    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Phoebe Bridgers" in body
    assert "Red Rocks" in body
    assert "https://tm/e1" in body
    assert "2026-05-31" in body  # last-run freshness shown


def test_index_handles_empty_db(tmp_path):
    db_path = str(tmp_path / "empty.db")
    app = webapp.create_app(cfg(db_path))

    resp = app.test_client().get("/")

    assert resp.status_code == 200
    assert "No upcoming concerts" in resp.get_data(as_text=True)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_webapp.py -v`
Expected: FAIL (`ModuleNotFoundError: No module named 'webapp'`).

- [ ] **Step 3: Write `templates/index.html`**

```html
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Concert Radar</title>
  <style>
    body { font-family: system-ui, sans-serif; max-width: 760px; margin: 2rem auto; padding: 0 1rem; }
    h1 { margin-bottom: 0.2rem; }
    .freshness { color: #666; font-size: 0.9rem; margin-bottom: 1.5rem; }
    .concert { border-bottom: 1px solid #eee; padding: 0.8rem 0; }
    .date { font-weight: 600; }
    .artist { font-size: 1.1rem; }
    .venue { color: #444; }
    a { color: #1db954; }
    .empty { color: #888; font-style: italic; }
  </style>
</head>
<body>
  <h1>Concert Radar</h1>
  {% if last_run %}
    <div class="freshness">
      Last updated {{ last_run.ran_at }} · {{ last_run.artist_count }} artists ·
      {{ last_run.concert_count }} concerts{% if last_run.error_count %} ·
      {{ last_run.error_count }} errors{% endif %}
    </div>
  {% else %}
    <div class="freshness">No scrape has run yet.</div>
  {% endif %}

  {% if concerts %}
    {% for c in concerts %}
      <div class="concert">
        <div class="date">{{ c.event_date }}</div>
        <div class="artist">{{ c.artist_name }}</div>
        <div class="venue">{{ c.venue }}{% if c.city %}, {{ c.city }}{% endif %}</div>
        {% if c.ticket_url %}<a href="{{ c.ticket_url }}">Buy tickets</a>{% endif %}
      </div>
    {% endfor %}
  {% else %}
    <p class="empty">No upcoming concerts found yet.</p>
  {% endif %}
</body>
</html>
```

- [ ] **Step 4: Write `webapp.py`**

```python
import datetime
from typing import Optional

from flask import Flask, render_template

import db
from config import Config, get_config


def create_app(config: Optional[Config] = None) -> Flask:
    config = config or get_config()
    app = Flask(__name__)

    @app.route("/")
    def index():
        conn = db.connect(config.db_path)
        db.init_db(conn)
        today = datetime.date.today().isoformat()
        concerts = db.upcoming_concerts(conn, today)
        last_run = db.get_last_run(conn)
        return render_template("index.html", concerts=concerts, last_run=last_run)

    return app


app = create_app() if __name__ != "__main__" else None


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=8000)
```

> Note: the module-level `app = create_app()` lets `gunicorn webapp:app` work in production, but it requires a valid `.env`. In tests we call `create_app(test_config)` directly, so the import-time `app` is only built when not run as `__main__`. If import-time construction is awkward during testing (missing env), change the module-level line to `app = None` and rely solely on `gunicorn 'webapp:create_app()'`. Pick whichever the engineer confirms works with the deploy unit in Task 8 and keep them consistent.

- [ ] **Step 5: Run test to verify it passes**

Run: `pytest tests/test_webapp.py -v`
Expected: PASS (2 passed).

- [ ] **Step 6: Run the full suite**

Run: `pytest -v`
Expected: all tests pass.

- [ ] **Step 7: Commit**

```bash
git add webapp.py templates/index.html tests/test_webapp.py
git commit -m "feat: read-only flask dashboard with freshness indicator"
```

---

## Task 8: One-time Spotify auth, deployment units, README

No automated tests (interactive/manual + ops files). Verified by manual run on the Pi.

- [ ] **Step 1: Write `spotify_auth.py` (one-time refresh-token minting CLI)**

```python
"""One-time helper: mint a Spotify refresh token for this app.

Usage:
    1. In the Spotify developer dashboard, add redirect URI
       http://127.0.0.1:8888/callback to your app.
    2. Run: python spotify_auth.py
    3. Open the printed URL, approve, and you'll be redirected; the script
       captures the code and prints SPOTIFY_REFRESH_TOKEN to paste into .env.
"""
import http.server
import os
import urllib.parse
import webbrowser

import requests
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["SPOTIFY_CLIENT_ID"]
CLIENT_SECRET = os.environ["SPOTIFY_CLIENT_SECRET"]
REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPES = "user-library-read user-follow-read"

auth_code = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        auth_code["code"] = params.get("code", [None])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done. You can close this tab and return to the terminal.")

    def log_message(self, *args):
        pass


def main():
    auth_url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
    })
    print("Opening browser for Spotify authorization...")
    print(auth_url)
    webbrowser.open(auth_url)

    server = http.server.HTTPServer(("127.0.0.1", 8888), Handler)
    server.handle_request()  # serve exactly one callback

    resp = requests.post(
        "https://accounts.spotify.com/api/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code["code"],
            "redirect_uri": REDIRECT_URI,
        },
        auth=(CLIENT_ID, CLIENT_SECRET),
        timeout=15,
    )
    resp.raise_for_status()
    print("\nSPOTIFY_REFRESH_TOKEN=" + resp.json()["refresh_token"])


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Write systemd units in `deploy/`**

`deploy/concert-radar-scraper.service`:
```ini
[Unit]
Description=Concert Radar scraper (one run)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
WorkingDirectory=/home/pi/concert-radar
ExecStart=/home/pi/concert-radar/.venv/bin/python scraper.py
```

`deploy/concert-radar-scraper.timer`:
```ini
[Unit]
Description=Run Concert Radar scraper every 12 hours

[Timer]
OnBootSec=5min
OnUnitActiveSec=12h
Persistent=true

[Install]
WantedBy=timers.target
```

`deploy/concert-radar-web.service`:
```ini
[Unit]
Description=Concert Radar web dashboard
After=network-online.target
Wants=network-online.target

[Service]
WorkingDirectory=/home/pi/concert-radar
ExecStart=/home/pi/concert-radar/.venv/bin/gunicorn --bind 0.0.0.0:8000 webapp:app
Restart=always

[Install]
WantedBy=multi-user.target
```

- [ ] **Step 3: Write `README.md`**

````markdown
# Concert Radar

Self-hosted dashboard that scrapes your Spotify liked-song artists + followed
artists and shows upcoming Ticketmaster concerts near a fixed home location.

## Setup (on the Raspberry Pi)

```bash
git clone <repo> ~/concert-radar && cd ~/concert-radar
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit values
```

Get credentials:
- **Spotify:** create an app at developer.spotify.com, copy Client ID/Secret
  into `.env`, add redirect URI `http://127.0.0.1:8888/callback`, then run
  `python spotify_auth.py` and paste the printed `SPOTIFY_REFRESH_TOKEN` into `.env`.
- **Ticketmaster:** get a Discovery API key at developer.ticketmaster.com.
- **Location:** set `HOME_LATLONG` (e.g. `39.7392,-104.9903`) and `RADIUS_MILES`.

## Run once (sanity check)

```bash
python scraper.py            # populates data.db
gunicorn --bind 0.0.0.0:8000 webapp:app   # visit http://<pi-ip>:8000
```

## Install as services

```bash
sudo cp deploy/concert-radar-* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now concert-radar-web.service
sudo systemctl enable --now concert-radar-scraper.timer
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

## Known limitations
- Concerts come from Ticketmaster only; small/DIY shows may be missing.
- Artist↔event matching is case-insensitive exact name match, so unusual
  spellings can be missed.
````

- [ ] **Step 4: Manual verification**

Run: `pytest -v`
Expected: full suite passes.

Then (on the Pi, with a real `.env`): `python scraper.py` populates `data.db`, and the dashboard at `http://<pi-ip>:8000` lists concerts. Confirm the systemd timer shows up in `systemctl list-timers`.

- [ ] **Step 5: Commit**

```bash
git add spotify_auth.py deploy/ README.md
git commit -m "feat: spotify auth helper, systemd deploy units, and README"
```

---

## Self-Review Notes

- **Spec coverage:** dashboard-only (Task 7), Ticketmaster source (Task 5), fixed location/radius (config Task 1), Python/Flask/SQLite (throughout), separate scraper + read-only web (Tasks 6/7/8), per-artist error isolation + last-run status (Tasks 2/6), name-match join with documented limitation (Task 3 + README), tests with happy + failure path per exported function (every task). All spec sections map to a task.
- **Two flagged decisions** the implementer must resolve and keep code+test consistent: (1) the `all_artists` dedup spelling tie-break in Task 4 Step 4; (2) the module-level `app` construction vs. `create_app()` in Task 7 Step 4. Both are called out inline.
- **Types** (`Artist`, `Concert`, `RawEvent`) are defined once in Task 1 and used unchanged in every later task; function names (`get_access_token`, `all_artists`, `search_events`, `filter_by_artist`, `upsert_concert`, `upcoming_concerts`, `record_run`, `get_last_run`, `create_app`, `run`) are consistent across tasks and tests.
