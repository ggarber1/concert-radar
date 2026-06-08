# Liked Songs Dropdown & Favorite Concerts — Design

**Date:** 2026-06-05
**Status:** Approved (design phase)
**Builds on:** the shipped Concert Radar app (Spotify → Ticketmaster → SQLite → Flask dashboard).

## Goal

Add two dashboard features:

1. **Liked-songs dropdown** — under each concert, an expandable list of the
   owner's liked songs by that artist, each linking to the track on Spotify.
2. **Favorite concerts** — a star toggle on each concert to mark interest, plus
   a "favorites only" filter view.

## Decisions

| Question | Decision |
| --- | --- |
| Favorites UX | Star toggle on each row + a "favorites only" filter link |
| Past favorites | Drop off with other past shows (whole dashboard is upcoming-only) |
| Liked-songs detail | Clickable Spotify links per track |
| Interaction tech | Plain HTML, zero JavaScript (POST/redirect + native `<details>`) |

## Data Model

Two new SQLite tables (added to `db.SCHEMA`):

```sql
CREATE TABLE IF NOT EXISTS liked_songs (
    track_id    TEXT NOT NULL,
    artist_name TEXT NOT NULL,   -- one row per (track, artist) for feat./collab tracks
    track_name  TEXT NOT NULL,
    spotify_url TEXT,
    PRIMARY KEY (track_id, artist_name)
);

CREATE TABLE IF NOT EXISTS favorites (
    event_id TEXT PRIMARY KEY    -- a concert's Ticketmaster event id
);
```

**Why separate tables, not columns on `concerts`:** the scraper re-upserts every
concert row every 12h. A `is_favorite` column would be clobbered on each run, and
liked-song data doesn't belong on a concert row anyway. Separate tables keyed by
their own ids survive re-scrapes untouched.

## Spotify Client Refactor

The client currently extracts only artist *names* from liked songs and discards
the rest. Targeted refactor (no double-fetch of `/me/tracks`):

- **New** `liked_tracks(access_token) -> List[LikedSong]` — pages `/me/tracks`,
  returns one `LikedSong` per liked track.
- **New** `dedupe_artist_names(names) -> List[Artist]` — the existing
  casefold-dedup logic, extracted so the scraper can reuse it.
- **Delete** `liked_song_artists` and `all_artists` — their responsibilities are
  now covered by the above plus the scraper's own assembly. No dead code (feature
  branch discipline).
- `followed_artists` is unchanged.

New model in `models.py`:

```python
@dataclass
class LikedSong:
    track_id: str
    track_name: str
    spotify_url: str
    artist_names: List[str]
```

`spotify_url` is taken from the track's `external_urls.spotify`.

## Scraper Changes

`scraper.run` becomes:

1. `tracks = spotify_client.liked_tracks(token)`
2. `followed = spotify_client.followed_artists(token)`
3. `names = {a for t in tracks for a in t.artist_names} | followed`
4. `artists = spotify_client.dedupe_artist_names(names)`
5. `db.replace_liked_songs(conn, tracks)` — full replace each run so unlikes
   disappear.
6. Existing per-artist Ticketmaster loop (unchanged) → matcher → `upsert_concert`.
7. `db.record_run(...)` as today.

## Web App (read + write)

The app gains exactly one write route; otherwise still serves the dashboard.

- `GET /` — accepts `?favorites=1`. Builds a **view-model per concert**:
  `{concert, is_favorite, liked_songs}` so the template stays logic-light.
  `liked_songs` is looked up by case-insensitive artist name (same rule as the
  concert↔artist match). With `?favorites=1`, only favorited concerts are shown.
  Everything remains upcoming-only (`event_date >= today`).
- `POST /favorite` — form fields `event_id` and `redirect`; toggles the favorite
  and redirects to `redirect` (Post/Redirect/Get, so a refresh won't re-submit).
  `redirect` is validated to start with `/` (no open redirect); otherwise falls
  back to `/`.

New `db.py` functions:

- `replace_liked_songs(conn, liked_songs: List[LikedSong])` — `DELETE FROM
  liked_songs` then bulk-insert, flattening each track's `artist_names` into rows.
- `liked_songs_by_artist(conn) -> Dict[str, List[Tuple[str, str]]]` — keyed by
  `artist_name.casefold()`, value is a sorted, deduped list of
  `(track_name, spotify_url)`.
- `toggle_favorite(conn, event_id) -> bool` — adds if absent / removes if present;
  returns the new favorited state.
- `favorite_event_ids(conn) -> Set[str]`.

## UI (zero JavaScript)

Per concert row:

- **Favorite button** — a small `<form method="post" action="/favorite">` with a
  hidden `event_id`, a hidden `redirect` (current path incl. any `?favorites=1`),
  and a ★ (favorited) / ☆ (not) submit button. Clicking posts and reloads,
  preserving the current filter.
- **Liked-songs dropdown** — native `<details><summary>Liked songs (N)</summary>`
  with a `<ul>` of `<a href=spotify_url>track_name</a>`. Rendered only when the
  artist has ≥1 liked song; followed-but-unliked artists show no dropdown.

Top of page: the existing freshness line plus a filter toggle link — "★ Favorites
only" (→ `/?favorites=1`) when showing all, or "Show all" (→ `/`) when filtered.

## Error Handling

- `POST /favorite` with an unknown `event_id` still toggles harmlessly (a stray id
  in `favorites` just never matches a concert).
- `redirect` not starting with `/` falls back to `/`.
- Empty liked-songs / empty favorites render clean empty states.
- SQLite writes from the single gunicorn sync worker are fine at this scale; no WAL
  needed.

## Testing

- **db**: `replace_liked_songs` replaces rather than appends and flattens
  multi-artist tracks; `liked_songs_by_artist` groups case-insensitively, sorted,
  deduped; `toggle_favorite`/`favorite_event_ids` round-trip both directions.
- **spotify_client**: `liked_tracks` parses track_id/name/url/artists across two
  pages; `dedupe_artist_names` casefold dedup.
- **scraper**: updated mocks (`liked_tracks` + `followed_artists`); asserts liked
  songs are stored and the artist set is built from both sources.
- **webapp**: dropdown renders a liked-song link for a matching concert;
  `?favorites=1` shows only favorited concerts; `POST /favorite` returns 302,
  toggles, and persists; star reflects state.

## Non-Goals (YAGNI)

- No favorites history view for past shows (upcoming-only, by decision).
- No JavaScript / no instant toggle.
- No per-user accounts (single-user home app).
- No editing liked songs from the dashboard (read-only mirror of Spotify).
