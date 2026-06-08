# Instant Favorite + New-Tab Ticket Links — Design

**Date:** 2026-06-08
**Status:** Approved (design phase)
**Builds on:** the shipped Concert Radar dashboard.

## Goal

Two small dashboard improvements:

1. **Ticket links open in a new tab** instead of navigating away from the dashboard.
2. **Favoriting toggles instantly** (no full page reload), via a small inline
   script, while keeping the no-JS form as a fallback.

## Decisions

| Question | Decision |
| --- | --- |
| Unfavorite in "Favorites only" view | The row is removed from the page immediately |
| JS approach | Small inline `<script>`, no library/build step (progressive enhancement) |
| No-JS behavior | Preserved — the form still POSTs and redirects as today |

## Change 1: New-tab ticket links

In `templates/index.html`, add `target="_blank"` to the "Buy tickets" anchor
(it already carries `rel="noopener noreferrer"`). The `spotify:` song links are
left as-is — they hand off to the desktop app, not a browser tab.

## Change 2: Instant favorite

### Endpoint (`webapp.py`)
`POST /favorite` content-negotiates on the request:
- **fetch call** — detected by an `X-Requested-With: fetch` header the script
  sends — returns JSON `{"favorited": <bool>}` (the new state from
  `db.toggle_favorite`), HTTP 200, no redirect.
- **plain form** (JS disabled or fetch failed) — unchanged: toggles and returns a
  302 redirect to the validated `redirect` target, exactly as today.

The redirect-target allowlist (`/` or `/?favorites=1`) is unchanged and only
applies to the form path.

### Template (`templates/index.html`)
- The concert list container carries a `data-favorites="1"` attribute when the
  current view is the favorites-only filter (so the script knows the context).
- Each star button already lives in its `<form>`; it gains `aria-pressed` set to
  the current favorite state for accessibility.
- A small inline `<script>` at the end of the page wires up the behavior.

### Script behavior (on star click)
1. Prevent the default form submit.
2. `fetch('/favorite', {method: 'POST', headers: {'X-Requested-With': 'fetch'},
   body: <form data with event_id>})`.
3. On success, read `favorited` from the JSON response and set the button glyph
   (★ when favorited, ☆ when not) and `aria-pressed`.
4. If the view is favorites-only (`data-favorites="1"`) and the new state is
   `favorited === false`, remove that concert's row from the DOM.
5. On any fetch error, fall back to a normal `form.submit()` so the toggle still
   happens via the server round-trip.

## Error Handling

- Fetch failure → graceful fallback to full form submit (no lost toggles).
- The JSON path reuses the same `toggle_favorite` logic, so server state is
  identical regardless of path; the script trusts the returned `favorited` value
  rather than assuming.
- Unknown/empty `event_id` is already handled by the existing route guard.

## Testing

- **webapp**: new test — POST `/favorite` with `X-Requested-With: fetch` returns
  `200` and JSON `{"favorited": true}`, then `{"favorited": false}` on the second
  call; DB state matches. Existing no-JS redirect tests remain green (fallback).
- **template**: assert the ticket link has `target="_blank"`; assert the inline
  script and the `data-favorites` flag render.
- **JS interaction** (in-place flip, row removal): not unit-testable without a
  browser; verified live in the smoke step against the running dashboard.

## Non-Goals (YAGNI)

- No JS framework or build tooling — one small inline script.
- No animation/transition on row removal (instant removal is enough).
- No change to the `spotify:` song links or the favorites data model.
