import db
import webapp
from config import Config
from models import Concert, LikedSong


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
    db.replace_liked_songs(conn, [LikedSong(
        "t1", "Motion Sickness", "spotify:track:t1", ["Phoebe Bridgers"])])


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
    assert "2099-07-04" in body  # the concert's own event date
    assert "2026-05-31" in body  # last-run freshness shown


def test_index_handles_empty_db(tmp_path):
    db_path = str(tmp_path / "empty.db")
    app = webapp.create_app(cfg(db_path))

    resp = app.test_client().get("/")

    assert resp.status_code == 200
    assert "No upcoming concerts" in resp.get_data(as_text=True)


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
    client = webapp.create_app(cfg(db_path)).test_client()

    for bad in ["https://evil.example/x", "//evil.example/x", "/\\evil.example", "/concerts"]:
        resp = client.post("/favorite", data={"event_id": "e1", "redirect": bad})
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/"), f"{bad!r} should fall back to /"

    # the one non-root legit destination is preserved
    ok = client.post("/favorite", data={"event_id": "e1", "redirect": "/?favorites=1"})
    assert ok.headers["Location"].endswith("/?favorites=1")


def test_favorites_filter_shows_only_favorited(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    conn = db.connect(db_path)
    db.upsert_concert(conn, Concert(
        event_id="e2", artist_name="Julien Baker", venue="Sinclair", city="Cambridge",
        event_date="2099-08-01", ticket_url="https://tm/e2", latitude=None, longitude=None))
    db.toggle_favorite(conn, "e1")  # favorite only e1
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/?favorites=1").get_data(as_text=True)

    assert "Phoebe Bridgers" in body       # favorited -> shown
    assert "Julien Baker" not in body      # not favorited -> hidden


def test_index_star_reflects_favorite_state(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    client = webapp.create_app(cfg(db_path)).test_client()

    before = client.get("/").get_data(as_text=True)
    assert 'title="Toggle favorite">☆' in before  # hollow star button when not favorited

    client.post("/favorite", data={"event_id": "e1", "redirect": "/"})

    after = client.get("/").get_data(as_text=True)
    assert 'title="Toggle favorite">★' in after    # filled star button after favoriting


def test_index_shows_liked_song_dropdown(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/").get_data(as_text=True)

    assert "Motion Sickness" in body
    assert "spotify:track:t1" in body
    assert "<details" in body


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
    assert r2.status_code == 200
    assert r2.get_json() == {"favorited": False}

    assert db.favorite_event_ids(db.connect(db_path)) == set()  # ends unfavorited


def test_ticket_link_opens_new_tab(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)  # seeded concert e1 has ticket_url https://tm/e1
    app = webapp.create_app(cfg(db_path))

    body = app.test_client().get("/").get_data(as_text=True)

    assert 'target="_blank"' in body
    assert 'rel="noopener noreferrer"' in body  # keep the security rel alongside _blank


def test_favorites_view_sets_body_flag_and_script_present(tmp_path):
    db_path = str(tmp_path / "t.db")
    seed(db_path)
    app = webapp.create_app(cfg(db_path))

    all_body = app.test_client().get("/").get_data(as_text=True)
    fav_body = app.test_client().get("/?favorites=1").get_data(as_text=True)

    assert 'data-favorites="1"' in fav_body         # favorites view flags <body>
    assert 'data-favorites="1"' not in all_body     # default view does not
    assert "fetch('/favorite'" in all_body          # inline toggle script present
