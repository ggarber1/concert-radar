# Concert Radar — Design

**Date:** 2026-05-31
**Status:** Approved (design phase)

## Goal

A self-hosted website running on a Raspberry Pi that periodically scrapes the
owner's Spotify liked songs and followed artists, then finds upcoming concerts
near a fixed home location for those artists. Single-user (the Pi's owner). The
output is a **dashboard only** — no notifications/alerts.

## Decisions

| Question | Decision |
| --- | --- |
| Output | Website dashboard only (no alerts) |
| Concert source | Ticketmaster Discovery API |
| Location | Fixed home lat/long + radius (config, not UI) |
| Stack | Python — Flask + SQLite |
| Process model | Separate scraper (systemd timer/cron) + read-only Flask app |

## Architecture

Three independent pieces sharing one SQLite database:

```
┌─────────────┐   writes   ┌──────────┐   reads   ┌─────────────┐
│  scraper.py │ ─────────► │ data.db  │ ◄──────── │  Flask app  │
│ (cron/timer)│            │ (SQLite) │           │ (dashboard) │
└─────────────┘            └──────────┘           └─────────────┘
      │
      ├── spotify_client.py       (liked-song artists + followed artists)
      └── ticketmaster_client.py  (events near home, per artist)
```

The scraper runs on a **systemd timer** (default every 12h, configurable). Flask
only ever reads the DB, so the website stays up even if a scrape run fails. Each
module has a single responsibility and is testable in isolation.

## Components

- **`spotify_client.py`** — One-time OAuth (scopes `user-library-read`,
  `user-follow-read`); stores a refresh token locally and auto-refreshes the
  access token. Produces a deduped set of artists from (a) the artists of liked
  songs and (b) followed artists.
- **`ticketmaster_client.py`** — For each artist, queries the Discovery API with
  `keyword=<artist>`, `classificationName=music`, `latlong` + `radius`.
  Throttled to stay under Ticketmaster's limits (5 req/sec, 5000/day). Retries
  transient errors with backoff.
- **`matcher.py`** — Joins Spotify artists to Ticketmaster events on **artist
  name** (case-insensitive exact match against the event's attraction name),
  because Spotify and Ticketmaster share no common ID. This is the one fuzzy
  point: exact-match keeps false positives low at the cost of missing unusual
  spellings. **Known limitation, documented intentionally.**
- **`db.py`** — Schema definition and upserts.
- **`scraper.py`** — Orchestrates a run: pull artists → query Ticketmaster per
  artist → match → upsert concerts. Isolates per-artist failures (one artist
  failing never aborts the run) and records a `last_run` status row.
- **`webapp.py`** — Flask app. Renders upcoming concerts sorted by date with a
  "last updated" freshness line.

## Data & Config

**SQLite tables:**

- `artists` — id, name, source (liked/followed/both), last_seen.
- `concerts` — ticketmaster_event_id (PK, used for upsert dedup), artist_name,
  venue, city, event_date, ticket_url, latitude, longitude.
- `meta` — last_run timestamp, artist count, concert count, error count/summary.

Concerts are upserted by Ticketmaster event id so repeated runs never duplicate.

**Config via `.env`:**

- `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET`
- `TICKETMASTER_API_KEY`
- `HOME_LATLONG`, `RADIUS_MILES`
- `SCRAPE_INTERVAL` (informs the systemd timer cadence)

**Dashboard:** A single page listing upcoming nearby concerts (artist, date,
venue, city, "Buy tickets" link), sorted by date and filterable by date, with a
freshness indicator showing the last successful scrape.

## Error Handling

- Spotify access token auto-refresh from the stored refresh token.
- Ticketmaster transient errors retried with exponential backoff.
- Per-artist failure is isolated and logged; the run continues.
- The dashboard surfaces the `last_run` status so stale/failed scrapes are
  visible.

## Testing

Per the owner's rules — each exported function ships a test (happy path + one
failure case), no live API calls in unit tests:

- `spotify_client` — mocked HTTP (paging, token refresh, failure).
- `ticketmaster_client` — mocked HTTP (search, throttle/backoff, failure).
- `matcher` — exact-match logic incl. case-insensitivity and non-match.
- `db` — upsert/dedup by event id.

## Scale Note

Liked songs can yield hundreds of unique artists. At one query per artist on a
12h cadence, the daily Ticketmaster call volume stays comfortably under the
5000/day limit. If the artist set grows very large, the cadence or throttle can
be tuned via config.

## Non-Goals (YAGNI)

- No notifications/alerts (dashboard only).
- No in-UI location editing (fixed config).
- No multi-user/auth on the website (single-user home network).
- No second concert data source (Ticketmaster only for v1).
