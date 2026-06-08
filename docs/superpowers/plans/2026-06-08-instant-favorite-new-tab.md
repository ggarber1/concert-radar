# Instant Favorite + New-Tab Ticket Links Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ticket links open in a new tab, and favoriting toggles instantly (no full page reload) via a small inline script, with the no-JS form preserved as a fallback.

**Architecture:** `POST /favorite` content-negotiates — a `fetch` call (identified by an `X-Requested-With: fetch` header) gets JSON `{"favorited": bool}`; a plain form post still gets the 302 redirect. The template marks the favorites-only view on `<body data-favorites="1">`, adds `target="_blank"` to ticket links, and an inline `<script>` intercepts star clicks to toggle in place (and remove the row when unfavorited in the favorites view).

**Tech Stack:** Python 3, Flask, SQLite; pytest. Vanilla inline JS, no build step. Run tests with `.venv/bin/pytest`.

---

## Context for the implementer

`webapp.py` is a Flask app-factory `create_app(config=None)` with `GET /` (renders `templates/index.html` with `rows`, `last_run`, `show_favorites`, `current_path`) and `POST /favorite`. `db.toggle_favorite(conn, event_id)` returns the NEW favorite state (True=added, False=removed). The current `/favorite` route:
```python
    @app.route("/favorite", methods=["POST"])
    def favorite():
        event_id = request.form.get("event_id", "")
        target = request.form.get("redirect", "/")
        if target not in ("/", "/?favorites=1"):
            target = "/"
        event_id = event_id.strip()
        if event_id:
            conn = db.connect(config.db_path)
            db.init_db(conn)
            db.toggle_favorite(conn, event_id)
        return redirect(target)
```
`templates/index.html` renders each concert as `<div class="concert">` containing a `<form class="star-form" method="post" action="/favorite">` with hidden `event_id`/`redirect` and a `<button class="fav" type="submit" title="Toggle favorite">★/☆</button>`, the date/artist/venue, a "Buy tickets" link, and a liked-songs `<details>`. `tests/test_webapp.py` has `cfg(db_path)` and `seed(db_path)` helpers (seeds concert `e1`, artist "Phoebe Bridgers", `ticket_url="https://tm/e1"`, plus a liked song). Run tests with `.venv/bin/pytest`.

## File structure (this change)
- **Modify** `webapp.py` — content-negotiation in `POST /favorite`.
- **Modify** `templates/index.html` — `target="_blank"`, `<body data-favorites>`, `aria-pressed`, inline script.
- **Modify** `tests/test_webapp.py` — JSON-path test + template assertions.

---

## Task 1: `/favorite` returns JSON for fetch requests

**Files:**
- Modify: `webapp.py`
- Test: `tests/test_webapp.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_webapp.py`:
```python
def test_favorite_fetch_returns_json(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    client = webapp.create_app(cfg(db_path)).test_client()

    r1 = client.post("/favorite", data={"event_id": "e1"},
                     headers={"X-Requested-With": "fetch"})
    assert r1.status_code == 200
    assert r1.get_json() == {"favorited": True}

    r2 = client.post("/favorite", data={"event_id": "e1"},
                     headers={"X-Requested-With": "fetch"})
    assert r2.get_json() == {"favorited": False}

    assert db.favorite_event_ids(db.connect(db_path)) == set()  # ends unfavorited
```

- [ ] **Step 2: Run it to verify it fails**

Run: `.venv/bin/pytest tests/test_webapp.py::test_favorite_fetch_returns_json -v`
Expected: FAIL — the route currently returns a 302 redirect, not JSON (`r1.get_json()` is None / status 302).

- [ ] **Step 3: Update the `favorite()` route in `webapp.py`**

Replace the existing `favorite()` function with:
```python
    @app.route("/favorite", methods=["POST"])
    def favorite():
        event_id = request.form.get("event_id", "").strip()
        favorited = False
        if event_id:
            conn = db.connect(config.db_path)
            db.init_db(conn)
            favorited = db.toggle_favorite(conn, event_id)

        if request.headers.get("X-Requested-With") == "fetch":
            return {"favorited": favorited}

        target = request.form.get("redirect", "/")
        if target not in ("/", "/?favorites=1"):
            target = "/"
        return redirect(target)
```
(Flask serializes a returned `dict` to a JSON 200 response. The redirect path and its allowlist are unchanged for the no-JS form.)

- [ ] **Step 4: Run the test to verify it passes**

Run: `.venv/bin/pytest tests/test_webapp.py::test_favorite_fetch_returns_json -v`
Expected: PASS.

- [ ] **Step 5: Run the whole webapp test file (fallback path still green)**

Run: `.venv/bin/pytest tests/test_webapp.py -v`
Expected: all pass — including `test_post_favorite_toggles_and_redirects` and `test_post_favorite_rejects_offsite_redirect` (they send no `X-Requested-With` header, so they still hit the redirect path).

- [ ] **Step 6: Commit**

```bash
git add webapp.py tests/test_webapp.py
git commit -m "feat: /favorite returns JSON for fetch requests (keeps form redirect)"
```

---

## Task 2: Template — new-tab links, favorites flag, inline toggle script

**Files:**
- Modify: `templates/index.html`
- Test: `tests/test_webapp.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_webapp.py`:
```python
def test_ticket_link_opens_new_tab(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)  # seeded concert e1 has ticket_url https://tm/e1
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/").get_data(as_text=True)

    assert 'target="_blank"' in body


def test_favorites_view_sets_body_flag_and_script_present(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    all_body = app.test_client().get("/").get_data(as_text=True)
    fav_body = app.test_client().get("/?favorites=1").get_data(as_text=True)

    assert 'data-favorites="1"' in fav_body         # favorites view flags <body>
    assert 'data-favorites="1"' not in all_body     # default view does not
    assert "fetch('/favorite'" in all_body          # inline toggle script present
```

- [ ] **Step 2: Run them to verify they fail**

Run: `.venv/bin/pytest tests/test_webapp.py -k "new_tab or body_flag" -v`
Expected: FAIL — template has no `target="_blank"`, no `data-favorites`, no inline fetch script yet.

- [ ] **Step 3: Edit `templates/index.html` — `<body>` flag**

Change the opening body tag from:
```html
<body>
```
to:
```html
<body{% if show_favorites %} data-favorites="1"{% endif %}>
```

- [ ] **Step 4: Edit the ticket link to open a new tab**

Change:
```html
          <a href="{{ row.concert.ticket_url }}" rel="noopener noreferrer">Buy tickets</a>
```
to:
```html
          <a href="{{ row.concert.ticket_url }}" target="_blank" rel="noopener noreferrer">Buy tickets</a>
```

- [ ] **Step 5: Add `aria-pressed` to the star button**

Change the star button line:
```html
          <button class="fav" type="submit" title="Toggle favorite">{{ "★" if row.is_favorite else "☆" }}</button>
```
to:
```html
          <button class="fav" type="submit" aria-pressed="{{ 'true' if row.is_favorite else 'false' }}" title="Toggle favorite">{{ "★" if row.is_favorite else "☆" }}</button>
```
(Keep `title="Toggle favorite"` immediately before `>` so the existing `test_index_star_reflects_favorite_state` assertions — which match `title="Toggle favorite">☆` / `★` — still pass.)

- [ ] **Step 6: Add the inline script before `</body>`**

Immediately before the closing `</body>` tag, add:
```html
  <script>
    document.querySelectorAll('.star-form').forEach(function (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        var btn = form.querySelector('.fav');
        fetch('/favorite', {
          method: 'POST',
          headers: { 'X-Requested-With': 'fetch' },
          body: new URLSearchParams(new FormData(form)),
        })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            btn.textContent = res.favorited ? '★' : '☆';
            btn.setAttribute('aria-pressed', res.favorited ? 'true' : 'false');
            if (document.body.dataset.favorites === '1' && !res.favorited) {
              var row = form.closest('.concert');
              if (row) { row.remove(); }
            }
          })
          .catch(function () { form.submit(); });
      });
    });
  </script>
```
(`★`/`☆` are ★/☆. On any fetch failure, `form.submit()` falls back to the full POST/redirect so the toggle still happens.)

- [ ] **Step 7: Run the webapp tests**

Run: `.venv/bin/pytest tests/test_webapp.py -v`
Expected: all pass (new-tab + body-flag/script tests green; existing star-state, filter, redirect, dropdown tests still green).

- [ ] **Step 8: Run the full suite**

Run: `.venv/bin/pytest -q`
Expected: everything green.

- [ ] **Step 9: Commit**

```bash
git add templates/index.html tests/test_webapp.py
git commit -m "feat: new-tab ticket links + instant favorite toggle (inline JS)"
```

---

## Task 3: Manual smoke check (live browser)

No new code — verify the JS behavior a unit test can't.

- [ ] **Step 1: Launch the dashboard locally**

Run: `.venv/bin/gunicorn --bind 0.0.0.0:8000 'webapp:create_app()'`
(The local `data.db` already has concerts + liked songs.)

- [ ] **Step 2: Verify in the browser at `http://127.0.0.1:8000`**

- Click a "Buy tickets" link → opens in a **new tab**, dashboard stays put.
- Click a ☆ → it flips to ★ **without a page reload**; click again → back to ☆.
- Go to **"★ Favorites only"**, favorite a couple shows first so the list is non-empty, then click a ★ in that view → the row **disappears immediately**.
- (Optional) Disable JS in the browser, click a star → it still toggles via full reload (fallback intact).

- [ ] **Step 3: Stop the server**

`Ctrl-C` the gunicorn process.

---

## Self-Review Notes

- **Spec coverage:** new-tab ticket link (Task 2 Step 4); `/favorite` JSON for fetch + preserved redirect/allowlist (Task 1); `<body data-favorites>` flag (Task 2 Step 3); `aria-pressed` (Task 2 Step 5); inline script with in-place flip, row-removal in favorites view, and fetch-failure fallback (Task 2 Step 6); tests for JSON path + template (Tasks 1–2); live JS verification (Task 3). All spec sections map to a task.
- **Placeholder scan:** none — every step has concrete code/commands.
- **Consistency:** the header name `X-Requested-With: fetch` is identical in the route (Task 1), the test (Task 1 Step 1), and the script (Task 2 Step 6). The favorites flag is read as `document.body.dataset.favorites === '1'` matching `data-favorites="1"` set on `<body>`. The JSON shape `{"favorited": bool}` is produced by the route and consumed by both the test and the script. Row removal targets `.concert` (the existing row class). The star button keeps `title="Toggle favorite">` adjacency so the pre-existing star-state test stays green.
