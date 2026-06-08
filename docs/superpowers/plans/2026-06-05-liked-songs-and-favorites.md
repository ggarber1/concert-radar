# Liked Songs Dropdown & Favorite Concerts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a per-artist liked-songs dropdown (with Spotify links) and a favorite-concert star + "favorites only" filter to the Concert Radar dashboard.

**Architecture:** Two new SQLite tables (`liked_songs`, `favorites`) decoupled from the re-scraped `concerts` table. The Spotify client is refactored to return rich liked-track data; the scraper stores it (full replace each run). The Flask app gains one write route (`POST /favorite`) and a `?favorites=1` filter; UI uses plain HTML (POST/redirect + native `<details>`), zero JavaScript.

**Tech Stack:** Python 3, Flask, requests, SQLite (stdlib `sqlite3`); pytest + responses for tests. Flat module layout, `.venv/bin/pytest` to run.

---

## Context for the implementer

The existing app (all top-level modules in `/Users/ggarb/Desktop/personal/concert-radar`):
- `models.py` — `Artist(name)` (frozen), `Concert(event_id, artist_name, venue, city, event_date, ticket_url, latitude=None, longitude=None)`, `RawEvent(concert, attraction_names)`.
- `db.py` — `connect`, `init_db` (runs `SCHEMA`), `upsert_concert`, `upcoming_concerts(conn, today)`, `record_run`, `get_last_run`.
- `spotify_client.py` — `get_access_token`, `liked_song_artists` (TO BE DELETED), `followed_artists`, `all_artists` (TO BE DELETED). Pages `/me/tracks` (offset via `next`) and `/me/following` (cursor via `artists.next`).
- `ticketmaster_client.py` — `search_events` → `List[RawEvent]`.
- `matcher.py` — `is_match`, `filter_by_artist`.
- `scraper.py` — `run(conn, config, ran_at, sleep=time.sleep)`, `main()`. Imports `spotify_client` and `ticketmaster_client` as modules (for monkeypatching).
- `webapp.py` — `create_app(config=None)` factory, `GET /` route. No module-level `app` (gunicorn uses `webapp:create_app()`).
- `templates/index.html` — dashboard.

Tests live in `tests/`, import top-level modules via `conftest.py`. Run everything with `.venv/bin/pytest`.

## File Structure (this change)

- **Modify** `models.py` — add `LikedSong` dataclass.
- **Modify** `db.py` — add `liked_songs` + `favorites` tables to `SCHEMA`; add `replace_liked_songs`, `liked_songs_by_artist`, `toggle_favorite`, `favorite_event_ids`.
- **Modify** `spotify_client.py` — add `liked_tracks`, `dedupe_artist_names`; delete `liked_song_artists`, `all_artists`.
- **Modify** `scraper.py` — assemble artists from `liked_tracks` + `followed_artists`; store liked songs.
- **Modify** `webapp.py` — view-model in `GET /`, add `?favorites=1`, add `POST /favorite`.
- **Modify** `templates/index.html` — favorite form, `<details>` dropdown, filter toggle.
- **Modify** the corresponding `tests/test_*.py`.

---

## Task 1: Data model — `LikedSong` + new tables + db functions

**Files:**
- Modify: `models.py`
- Modify: `db.py`
- Test: `tests/test_db.py`

- [ ] **Step 1: Add the `LikedSong` model**

In `models.py`, after the `Concert` dataclass (keep existing imports; `List` is already imported), add:
```python
@dataclass
class LikedSong:
    track_id: str
    track_name: str
    spotify_url: str
    artist_names: List[str]
```

- [ ] **Step 2: Write the failing db tests**

Append to `tests/test_db.py` (the file already has `import db`, `from models import Concert`, and a `make_concert` helper). Add `LikedSong` to the models import line so it reads `from models import Concert, LikedSong`, then append:
```python
def test_replace_liked_songs_replaces_and_flattens_multiartist(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.replace_liked_songs(conn, [
        LikedSong("t1", "Graceland", "https://open.spotify.com/track/t1", ["Paul Simon"]),
        LikedSong("t2", "Duo", "https://open.spotify.com/track/t2", ["A", "B"]),
    ])
    # second call must REPLACE, not append
    db.replace_liked_songs(conn, [
        LikedSong("t3", "Only One", "https://open.spotify.com/track/t3", ["Paul Simon"]),
    ])

    by_artist = db.liked_songs_by_artist(conn)
    assert by_artist == {"paul simon": [("Only One", "https://open.spotify.com/track/t3")]}


def test_liked_songs_by_artist_groups_casefold_sorted_deduped(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.replace_liked_songs(conn, [
        LikedSong("t1", "Zebra", "u1", ["boygenius"]),
        LikedSong("t2", "Apple", "u2", ["Boygenius"]),   # different case -> same group
        LikedSong("t2", "Apple", "u2", ["Boygenius"]),   # duplicate row (same PK) -> deduped
    ])

    by_artist = db.liked_songs_by_artist(conn)

    assert list(by_artist.keys()) == ["boygenius"]
    assert by_artist["boygenius"] == [("Apple", "u2"), ("Zebra", "u1")]  # sorted by track name


def test_toggle_favorite_round_trips(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    assert db.toggle_favorite(conn, "evt1") is True   # added
    assert db.favorite_event_ids(conn) == {"evt1"}
    assert db.toggle_favorite(conn, "evt1") is False  # removed
    assert db.favorite_event_ids(conn) == set()
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_db.py -v`
Expected: FAIL (`AttributeError: module 'db' has no attribute 'replace_liked_songs'`).

- [ ] **Step 4: Extend `db.SCHEMA`**

In `db.py`, add these two tables to the `SCHEMA` string (append before the closing `"""`):
```sql

CREATE TABLE IF NOT EXISTS liked_songs (
    track_id    TEXT NOT NULL,
    artist_name TEXT NOT NULL,
    track_name  TEXT NOT NULL,
    spotify_url TEXT,
    PRIMARY KEY (track_id, artist_name)
);

CREATE TABLE IF NOT EXISTS favorites (
    event_id TEXT PRIMARY KEY
);
```

- [ ] **Step 5: Add the db functions**

Update the imports at the top of `db.py` to `from typing import Dict, List, Optional, Set, Tuple` and `from models import Concert, LikedSong`. Then append these functions:
```python
def replace_liked_songs(conn: sqlite3.Connection, liked_songs: List[LikedSong]) -> None:
    rows = [
        (s.track_id, artist, s.track_name, s.spotify_url)
        for s in liked_songs
        for artist in s.artist_names
    ]
    conn.execute("DELETE FROM liked_songs")
    conn.executemany(
        """
        INSERT OR REPLACE INTO liked_songs (track_id, artist_name, track_name, spotify_url)
        VALUES (?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()


def liked_songs_by_artist(conn: sqlite3.Connection) -> Dict[str, List[Tuple[str, str]]]:
    rows = conn.execute(
        "SELECT artist_name, track_name, spotify_url FROM liked_songs"
    ).fetchall()
    grouped: Dict[str, List[Tuple[str, str]]] = {}
    seen: Dict[str, set] = {}
    for r in rows:
        key = r["artist_name"].casefold()
        pair = (r["track_name"], r["spotify_url"])
        if key not in grouped:
            grouped[key] = []
            seen[key] = set()
        if pair not in seen[key]:
            seen[key].add(pair)
            grouped[key].append(pair)
    for key in grouped:
        grouped[key].sort(key=lambda p: p[0])
    return grouped


def toggle_favorite(conn: sqlite3.Connection, event_id: str) -> bool:
    existing = conn.execute(
        "SELECT 1 FROM favorites WHERE event_id = ?", (event_id,)
    ).fetchone()
    if existing:
        conn.execute("DELETE FROM favorites WHERE event_id = ?", (event_id,))
        conn.commit()
        return False
    conn.execute("INSERT INTO favorites (event_id) VALUES (?)", (event_id,))
    conn.commit()
    return True


def favorite_event_ids(conn: sqlite3.Connection) -> Set[str]:
    rows = conn.execute("SELECT event_id FROM favorites").fetchall()
    return {r["event_id"] for r in rows}
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_db.py -v`
Expected: PASS (all prior db tests + 3 new pass).

- [ ] **Step 7: Commit**

```bash
git add models.py db.py tests/test_db.py
git commit -m "feat: liked_songs and favorites tables with db accessors"
```

---

## Task 2: Spotify client — `liked_tracks` + `dedupe_artist_names`, delete dead functions

**Files:**
- Modify: `spotify_client.py`
- Test: `tests/test_spotify_client.py`

- [ ] **Step 1: Replace the liked-songs tests**

In `tests/test_spotify_client.py`, **delete** `test_liked_song_artists_follows_paging` and `test_all_artists_dedups_case_insensitively` (their functions are being removed). Update the models import to `from models import Artist, LikedSong`. Add these tests:
```python
@responses.activate
def test_liked_tracks_parses_and_pages():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={
            "items": [{"track": {
                "id": "t1",
                "name": "Graceland",
                "external_urls": {"spotify": "https://open.spotify.com/track/t1"},
                "artists": [{"name": "Paul Simon"}],
            }}],
            "next": "https://api.spotify.com/v1/me/tracks?offset=1",
        },
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/tracks?offset=1",
        json={
            "items": [{"track": {
                "id": "t2",
                "name": "Duo",
                "external_urls": {"spotify": "https://open.spotify.com/track/t2"},
                "artists": [{"name": "A"}, {"name": "B"}],
            }}],
            "next": None,
        },
        status=200,
    )

    tracks = spotify_client.liked_tracks("token")

    assert tracks == [
        LikedSong("t1", "Graceland", "https://open.spotify.com/track/t1", ["Paul Simon"]),
        LikedSong("t2", "Duo", "https://open.spotify.com/track/t2", ["A", "B"]),
    ]


@responses.activate
def test_liked_tracks_handles_missing_url_and_skips_nameless_artists():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={"items": [{"track": {
            "id": "t9",
            "name": "No URL",
            "artists": [{"name": "Solo"}, {"foo": "bar"}],  # second artist has no name
        }}], "next": None},
        status=200,
    )

    tracks = spotify_client.liked_tracks("token")

    assert tracks == [LikedSong("t9", "No URL", "", ["Solo"])]


def test_dedupe_artist_names_casefold():
    result = spotify_client.dedupe_artist_names(["boygenius", "Boygenius", "Phoebe Bridgers"])
    assert result == [Artist(name="Boygenius"), Artist(name="Phoebe Bridgers")]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_spotify_client.py -v`
Expected: FAIL (`AttributeError: module 'spotify_client' has no attribute 'liked_tracks'`).

- [ ] **Step 3: Edit `spotify_client.py`**

Update the import line to `from models import Artist, LikedSong`. **Delete** the `liked_song_artists` and `all_artists` functions entirely. Add:
```python
def liked_tracks(access_token: str) -> List[LikedSong]:
    tracks: List[LikedSong] = []
    url = TRACKS_URL
    params = {"limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("items", []):
            track = item.get("track") or {}
            track_id = track.get("id")
            if not track_id:
                continue
            artist_names = [
                a["name"] for a in track.get("artists", []) if a.get("name")
            ]
            spotify_url = (track.get("external_urls") or {}).get("spotify", "")
            tracks.append(LikedSong(
                track_id=track_id,
                track_name=track.get("name", ""),
                spotify_url=spotify_url,
                artist_names=artist_names,
            ))
        url = data.get("next")
        params = None
    return tracks


def dedupe_artist_names(names) -> List[Artist]:
    seen = {}
    for name in sorted(names):
        key = name.casefold()
        if key not in seen:
            seen[key] = name
    return [Artist(name=name) for name in seen.values()]
```
Keep `get_access_token`, `_headers`, and `followed_artists` as they are. Remove the now-unused `Set`/`List` import only if it breaks nothing — `List` is still used; leave `from typing import List, Set` as-is (`Set` is still used by `followed_artists`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_spotify_client.py -v`
Expected: PASS (token tests, followed-artist tests, and the 3 new tests).

- [ ] **Step 5: Commit**

```bash
git add spotify_client.py tests/test_spotify_client.py
git commit -m "feat: spotify liked_tracks + dedupe_artist_names; drop dead helpers"
```

---

## Task 3: Scraper — assemble artists from both sources, store liked songs

**Files:**
- Modify: `scraper.py`
- Test: `tests/test_scraper.py`

- [ ] **Step 1: Update the scraper tests**

In `tests/test_scraper.py`, the existing tests monkeypatch `scraper.spotify_client.all_artists`. Replace those patches with `liked_tracks` + `followed_artists`. Update the models import to `from models import Artist, Concert, RawEvent, LikedSong`. Replace the body of `test_run_matches_and_persists_and_records_status` and `test_run_isolates_per_artist_errors` so their Spotify mocks read:
```python
    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Song", "https://open.spotify.com/track/t1", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists",
                        lambda tok: {"Julien Baker"})
```
(For `test_run_isolates_per_artist_errors`, set `liked_tracks` to return `[LikedSong("t1", "Song", "u", ["Phoebe Bridgers"])]` and `followed_artists` to return `{"Boom"}`, so the artist set is `{"Phoebe Bridgers", "Boom"}` — matching that test's `fake_search` which raises for "Boom".) Keep the `test_run_with_no_artists_records_zeroes` test but change its mocks to:
```python
    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks", lambda tok: [])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())
```
Then add one new test asserting liked songs are stored:
```python
def test_run_stores_liked_songs(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Motion Sickness",
                                               "https://open.spotify.com/track/t1", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())
    monkeypatch.setattr(scraper.ticketmaster_client, "search_events",
                        lambda name, latlong, radius, key, **kw: [])

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    assert db.liked_songs_by_artist(conn) == {
        "phoebe bridgers": [("Motion Sickness", "https://open.spotify.com/track/t1")]
    }
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_scraper.py -v`
Expected: FAIL (`AttributeError` on `liked_tracks` monkeypatch target, since the code still calls `all_artists`).

- [ ] **Step 3: Update `scraper.run`**

In `scraper.py`, replace the token+artist assembly block at the top of `run` (the two lines that call `get_access_token` and `all_artists`) with:
```python
    token = spotify_client.get_access_token(
        config.spotify_client_id, config.spotify_client_secret, config.spotify_refresh_token
    )
    tracks = spotify_client.liked_tracks(token)
    db.replace_liked_songs(conn, tracks)
    names = {name for track in tracks for name in track.artist_names}
    names |= spotify_client.followed_artists(token)
    artists = spotify_client.dedupe_artist_names(names)
```
The rest of `run` (the per-artist loop, `record_run`) stays exactly the same — it already iterates `artists` and uses `len(artists)`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_scraper.py -v`
Expected: PASS (all scraper tests including the new `test_run_stores_liked_songs`).

- [ ] **Step 5: Commit**

```bash
git add scraper.py tests/test_scraper.py
git commit -m "feat: scraper stores liked songs and builds artists from both sources"
```

---

## Task 4: Web app — view-model, favorites filter, `POST /favorite`

**Files:**
- Modify: `webapp.py`
- Test: `tests/test_webapp.py`

- [ ] **Step 1: Write the failing tests**

In `tests/test_webapp.py`, the existing `seed(db_path)` helper inserts one concert (`event_id="e1"`, artist "Phoebe Bridgers", date "2099-07-04") and a run record. The existing models import is `from models import Concert` — leave it as-is for this task (the liked-song dropdown test and its `seed` change come in Task 5). Add these three tests:
```python
def test_post_favorite_toggles_and_redirects(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))
    client = app.test_client()

    resp = client.post("/favorite", data={"event_id": "e1", "redirect": "/"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")

    conn = db.connect(db_path)
    assert db.favorite_event_ids(conn) == {"e1"}

    client.post("/favorite", data={"event_id": "e1", "redirect": "/"})
    assert db.favorite_event_ids(db.connect(db_path)) == set()


def test_post_favorite_rejects_offsite_redirect(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    resp = app.test_client().post(
        "/favorite", data={"event_id": "e1", "redirect": "https://evil.example/x"})
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")  # fell back to "/"


def test_favorites_filter_shows_only_favorited(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    conn = db.connect(db_path)
    # add a second, non-favorited concert
    db.upsert_concert(conn, Concert(
        event_id="e2", artist_name="Julien Baker", venue="Sinclair", city="Cambridge",
        event_date="2099-08-01", ticket_url="https://tm/e2", latitude=None, longitude=None))
    db.toggle_favorite(conn, "e1")  # favorite only e1
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/?favorites=1").get_data(as_text=True)

    assert "Phoebe Bridgers" in body       # favorited -> shown
    assert "Julien Baker" not in body      # not favorited -> hidden
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest tests/test_webapp.py -v`
Expected: FAIL (no `/favorite` route → 404; dropdown assertions fail).

- [ ] **Step 3: Rewrite `webapp.py`**

Replace the contents of `webapp.py` with:
```python
import datetime
from typing import Optional

from flask import Flask, redirect, render_template, request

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
        fav_ids = db.favorite_event_ids(conn)
        songs_by_artist = db.liked_songs_by_artist(conn)

        show_favorites = request.args.get("favorites") == "1"
        if show_favorites:
            concerts = [c for c in concerts if c.event_id in fav_ids]

        rows = [
            {
                "concert": c,
                "is_favorite": c.event_id in fav_ids,
                "liked_songs": songs_by_artist.get(c.artist_name.casefold(), []),
            }
            for c in concerts
        ]
        return render_template(
            "index.html",
            rows=rows,
            last_run=db.get_last_run(conn),
            show_favorites=show_favorites,
            current_path=request.full_path.rstrip("?"),
        )

    @app.route("/favorite", methods=["POST"])
    def favorite():
        event_id = request.form.get("event_id", "")
        target = request.form.get("redirect", "/")
        if not target.startswith("/"):
            target = "/"
        if event_id:
            conn = db.connect(config.db_path)
            db.init_db(conn)
            db.toggle_favorite(conn, event_id)
        return redirect(target)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=8000)
```
Note: `request.full_path` returns e.g. `/?favorites=1` or `/?` for the bare path; `.rstrip("?")` trims the trailing `?` so `current_path` is `/` or `/?favorites=1`. This is the value the template feeds back as the favorite form's `redirect`, so toggling preserves the current filter.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/test_webapp.py -v`
Expected: PASS — the original two tests plus the three new favorite/redirect/filter tests. (The liked-songs dropdown test is added in Task 5 alongside the template, so the suite is green here.)

- [ ] **Step 5: Commit**

```bash
git add webapp.py tests/test_webapp.py
git commit -m "feat: favorites filter + POST /favorite route + per-concert view-model"
```

---

## Task 5: Template — favorite form, dropdown, filter toggle

**Files:**
- Modify: `templates/index.html`
- Test: `tests/test_webapp.py` (add the dropdown test here)

- [ ] **Step 1: Add the dropdown test and extend `seed`**

In `tests/test_webapp.py`, change the models import to `from models import Concert, LikedSong`. Extend the `seed(db_path)` helper to also add a liked song, appending inside it after the existing `record_run` call:
```python
    db.replace_liked_songs(conn, [LikedSong(
        "t1", "Motion Sickness", "https://open.spotify.com/track/t1", ["Phoebe Bridgers"])])
```
Then add this test:
```python
def test_index_shows_liked_song_dropdown(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/").get_data(as_text=True)

    assert "Motion Sickness" in body
    assert "https://open.spotify.com/track/t1" in body
    assert "<details" in body
```

- [ ] **Step 2: Run the dropdown test to verify it fails**

Run: `.venv/bin/pytest tests/test_webapp.py::test_index_shows_liked_song_dropdown -v`
Expected: FAIL (the current template has no `<details>` and doesn't render liked songs).

- [ ] **Step 3: Rewrite `templates/index.html`**

The route now passes `rows` (list of `{concert, is_favorite, liked_songs}`), `last_run`, `show_favorites`, and `current_path`. Replace the template body with:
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
    .freshness { color: #666; font-size: 0.9rem; margin-bottom: 0.5rem; }
    .filter { margin-bottom: 1.5rem; font-size: 0.9rem; }
    .concert { border-bottom: 1px solid #eee; padding: 0.8rem 0; }
    .date { font-weight: 600; }
    .artist { font-size: 1.1rem; }
    .venue { color: #444; }
    a { color: #1db954; }
    .empty { color: #888; font-style: italic; }
    .fav { background: none; border: none; cursor: pointer; font-size: 1.2rem; color: #f0a500; padding: 0; }
    .star-form { display: inline; }
    details { margin-top: 0.3rem; }
    summary { cursor: pointer; color: #555; font-size: 0.9rem; }
    details ul { margin: 0.3rem 0 0; padding-left: 1.2rem; }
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

  <div class="filter">
    {% if show_favorites %}
      <a href="/">Show all</a>
    {% else %}
      <a href="/?favorites=1">★ Favorites only</a>
    {% endif %}
  </div>

  {% if rows %}
    {% for row in rows %}
      <div class="concert">
        <form class="star-form" method="post" action="/favorite">
          <input type="hidden" name="event_id" value="{{ row.concert.event_id }}">
          <input type="hidden" name="redirect" value="{{ current_path }}">
          <button class="fav" type="submit" title="Toggle favorite">{{ "★" if row.is_favorite else "☆" }}</button>
        </form>
        <span class="date">{{ row.concert.event_date }}</span>
        <div class="artist">{{ row.concert.artist_name }}</div>
        <div class="venue">{{ row.concert.venue }}{% if row.concert.city %}, {{ row.concert.city }}{% endif %}</div>
        {% if row.concert.ticket_url and row.concert.ticket_url.startswith('http') %}
          <a href="{{ row.concert.ticket_url }}" rel="noopener noreferrer">Buy tickets</a>
        {% endif %}
        {% if row.liked_songs %}
          <details>
            <summary>Liked songs ({{ row.liked_songs|length }})</summary>
            <ul>
              {% for name, url in row.liked_songs %}
                <li>{% if url and url.startswith('http') %}<a href="{{ url }}" rel="noopener noreferrer">{{ name }}</a>{% else %}{{ name }}{% endif %}</li>
              {% endfor %}
            </ul>
          </details>
        {% endif %}
      </div>
    {% endfor %}
  {% else %}
    <p class="empty">{% if show_favorites %}No favorited concerts yet.{% else %}No upcoming concerts found yet.{% endif %}</p>
  {% endif %}
</body>
</html>
```

- [ ] **Step 4: Run the webapp tests to verify they pass**

Run: `.venv/bin/pytest tests/test_webapp.py -v`
Expected: PASS (all favorite/filter tests + the original two + `test_index_shows_liked_song_dropdown`).

- [ ] **Step 5: Run the full suite**

Run: `.venv/bin/pytest -q`
Expected: everything passes.

- [ ] **Step 6: Commit**

```bash
git add templates/index.html tests/test_webapp.py
git commit -m "feat: favorite star, liked-songs dropdown, and favorites filter in UI"
```

---

## Task 6: Manual smoke check against the real DB

No new code — verify the feature end to end against the already-populated `data.db`.

- [ ] **Step 1: Re-run the scraper to populate liked songs**

Run: `.venv/bin/python scraper.py`
Expected: exits 0; `data.db` now has `liked_songs` rows. Verify:
```bash
.venv/bin/python -c "import db; c=db.connect('data.db'); print('artists with liked songs:', len(db.liked_songs_by_artist(c)))"
```
Expected: a non-zero count.

- [ ] **Step 2: Launch the dashboard and eyeball it**

Run: `.venv/bin/gunicorn --bind 0.0.0.0:8000 'webapp:create_app()'`
Open `http://127.0.0.1:8000`:
- Concerts whose artist you've liked songs from show a "Liked songs (N)" expander with working Spotify links.
- Clicking ☆ turns it into ★ and the page reloads with it favorited.
- "★ Favorites only" shows just the favorited concerts; "Show all" returns.

- [ ] **Step 3: Confirm favorites survive a re-scrape**

Favorite a concert, then run `.venv/bin/python scraper.py` again. Reload the dashboard — the concert is still favorited (the `favorites` table is untouched by the scrape). Stop gunicorn when done.

---

## Self-Review Notes

- **Spec coverage:** liked_songs/favorites tables (Task 1); `LikedSong` model (Task 1); Spotify `liked_tracks` + `dedupe_artist_names` + deletion of `liked_song_artists`/`all_artists` (Task 2); scraper assembles from both sources + full-replace liked songs (Task 3); `?favorites=1` filter, `POST /favorite` with redirect validation, per-concert view-model, upcoming-only (Task 4); favorite star + `<details>` dropdown with Spotify links + filter toggle, zero JS (Task 5); manual end-to-end incl. favorites-survive-rescrape (Task 6). Every spec section maps to a task.
- **Placeholder scan:** none — every code/test step is concrete.
- **Type consistency:** `LikedSong(track_id, track_name, spotify_url, artist_names)` defined in Task 1 and used identically in Tasks 2/3/4. `liked_songs_by_artist` returns `Dict[casefold_name -> List[(track_name, url)]]` in Task 1 and is consumed that way in Task 4's view-model and Task 5's template (`row.liked_songs` iterated as `name, url`). `toggle_favorite`/`favorite_event_ids` signatures consistent across Tasks 1/4. The scraper still calls `dedupe_artist_names`/`liked_tracks`/`followed_artists` exactly as defined in Task 2.
- **Cross-task note:** Task 4's dropdown test stays red until Task 5; this is called out explicitly so the implementer doesn't treat it as a failure. The favorite/filter/redirect tests are green at Task 4.
