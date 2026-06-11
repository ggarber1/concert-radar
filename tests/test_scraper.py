import db
import scraper
from config import Config
from models import Artist, Concert, RawEvent, LikedSong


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
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Song", "spotify:track:t1", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists",
                        lambda tok: {"Julien Baker"})

    def fake_search(name, latlong, radius, key, **kw):
        if name == "Phoebe Bridgers":
            return [raw("evt-pb", "Phoebe Bridgers")]
        return [raw("evt-other", "Unrelated Band")]  # won't match Julien Baker

    monkeypatch.setattr(scraper.ticketmaster_client, "search_events", fake_search)

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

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
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Song", "u", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists",
                        lambda tok: {"Boom"})

    def fake_search(name, latlong, radius, key, **kw):
        if name == "Boom":
            raise RuntimeError("api down")
        return [raw("evt-pb", "Phoebe Bridgers")]

    monkeypatch.setattr(scraper.ticketmaster_client, "search_events", fake_search)

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    rows = db.upcoming_concerts(conn, today="2026-05-31")
    assert [r.event_id for r in rows] == ["evt-pb"]  # good artist still saved
    assert db.get_last_run(conn)["error_count"] == 1


def test_run_with_no_artists_records_zeroes(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks", lambda tok: [])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    last = db.get_last_run(conn)
    assert last["artist_count"] == 0
    assert last["concert_count"] == 0
    assert last["error_count"] == 0
    assert db.upcoming_concerts(conn, today="2026-05-31") == []


def test_run_stores_liked_songs(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Motion Sickness",
                                               "spotify:track:t1", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists", lambda tok: set())
    monkeypatch.setattr(scraper.ticketmaster_client, "search_events",
                        lambda name, latlong, radius, key, **kw: [])

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    assert db.liked_songs_by_artist(conn) == {
        "phoebe bridgers": [("Motion Sickness", "spotify:track:t1")]
    }


def test_run_dedupes_artist_in_both_sources(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    monkeypatch.setattr(scraper.spotify_client, "get_access_token", lambda *a: "tok")
    monkeypatch.setattr(scraper.spotify_client, "liked_tracks",
                        lambda tok: [LikedSong("t1", "Song", "u", ["Phoebe Bridgers"])])
    monkeypatch.setattr(scraper.spotify_client, "followed_artists",
                        lambda tok: {"Phoebe Bridgers"})
    monkeypatch.setattr(scraper.ticketmaster_client, "search_events",
                        lambda *a, **kw: [])

    scraper.run(conn, fake_config(str(tmp_path / "t.db")),
                ran_at="2026-05-31T12:00:00", sleep=lambda s: None)

    assert db.get_last_run(conn)["artist_count"] == 1  # same artist from both sources -> one query


def test_run_notifies_only_new_events(tmp_path, monkeypatch):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    # pre-existing concert: table non-empty (passes first-run guard) and "known" already seen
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
