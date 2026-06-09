# Concert Radar — Feature Backlog

Captured 2026-06-08. Each item gets its own brainstorm → spec → plan → build cycle.

## 1. Ticket links open in a new tab — ✅ SHIPPED 2026-06-09
Add `target="_blank"` (alongside the existing `rel="noopener noreferrer"`) to the
"Buy tickets" links so they don't navigate away from the dashboard.
- **Effort:** trivial (one template change).
- **Note:** the `spotify:` song links launch the desktop app, not a tab, so this
  applies to the Ticketmaster links.

## 2. Stop the browser's "Open Spotify?" prompt — ⛔ WON'T BUILD (browser setting, not code)
- **Reality check:** this prompt is enforced by the *browser* for custom URI
  schemes (`spotify:`) as a security measure. A website cannot suppress it. The
  only way to stop it is on your end: when the prompt appears, check
  **"Always allow … to open links of this type"** — then the browser stops asking.
- **Effort:** none in our code. Mostly a browser setting. We *could* offer a
  fallback web link, but that defeats "open the native app."

## 3. Email notification when new concerts are added
When a scrape discovers concerts that weren't in the DB before, send an email
listing them.
- **Reverses** the original "dashboard only, no notifications" decision.
- **Needs:** diff new event_ids against existing rows before upserting; an SMTP
  path (e.g., a Gmail app password) and config for recipient/sender.
- **Open questions:** only brand-new concerts, or also new ones for newly-followed
  artists? Digest vs. per-run? Email provider?
- **Effort:** medium.

## 4. Favorite without a full page refresh — ✅ SHIPPED 2026-06-09
Toggle the star in place instead of reloading the page.
- **Reverses** the "zero JavaScript" decision — this needs a little JS (intercept
  the star form, POST to the existing `/favorite` via fetch, flip the star).
- **Effort:** small. The `/favorite` endpoint already exists; likely returns JSON
  or 204 instead of a redirect for the JS path.

## 5. Additional ticket sources beyond Ticketmaster
Pull concerts from another source (Bandsintown, SeatGeek, etc.) for better
coverage of smaller/DIY shows.
- **Reverses** the "Ticketmaster only" v1 decision.
- **Needs:** a source abstraction (each source → `RawEvent`s), cross-source dedup
  (same show from two providers), and a second API integration. Note Bandsintown
  API access requires partner approval; SeatGeek has an open API.
- **Effort:** large (biggest of the five).
