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
    assert "2099-07-04" in body  # the concert's own event date
    assert "2026-05-31" in body  # last-run freshness shown


def test_index_handles_empty_db(tmp_path):
    db_path = str(tmp_path / "empty.db")
    app = webapp.create_app(cfg(db_path))

    resp = app.test_client().get("/")

    assert resp.status_code == 200
    assert "No upcoming concerts" in resp.get_data(as_text=True)
