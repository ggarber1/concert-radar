import db
from models import Concert, LikedSong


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


def test_upsert_updates_changed_fields(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.upsert_concert(conn, make_concert(event_id="evt1", artist="Phoebe Bridgers"))
    updated = make_concert(event_id="evt1", artist="boygenius")
    updated.venue = "Mission Ballroom"
    db.upsert_concert(conn, updated)

    rows = db.upcoming_concerts(conn, today="2026-01-01")
    assert len(rows) == 1
    assert rows[0].artist_name == "boygenius"
    assert rows[0].venue == "Mission Ballroom"


def test_record_run_overwrites_previous(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.record_run(conn, ran_at="2026-05-30T00:00:00", artist_count=1,
                  concert_count=1, error_count=0)
    db.record_run(conn, ran_at="2026-05-31T00:00:00", artist_count=9,
                  concert_count=4, error_count=2)

    last = db.get_last_run(conn)
    assert last["ran_at"] == "2026-05-31T00:00:00"
    assert last["artist_count"] == 9
    assert last["error_count"] == 2
    # still a single row
    count = conn.execute("SELECT COUNT(*) AS n FROM meta").fetchone()["n"]
    assert count == 1


def test_upcoming_includes_today(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.upsert_concert(conn, make_concert(event_id="today", date="2026-05-31"))

    rows = db.upcoming_concerts(conn, today="2026-05-31")
    assert [r.event_id for r in rows] == ["today"]


def test_replace_liked_songs_replaces_and_flattens_multiartist(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)

    db.replace_liked_songs(conn, [
        LikedSong("t1", "Graceland", "spotify:track:t1", ["Paul Simon"]),
        LikedSong("t2", "Duo", "spotify:track:t2", ["A", "B"]),
    ])
    # second call must REPLACE, not append
    db.replace_liked_songs(conn, [
        LikedSong("t3", "Only One", "spotify:track:t3", ["Paul Simon"]),
    ])

    by_artist = db.liked_songs_by_artist(conn)
    assert by_artist == {"paul simon": [("Only One", "spotify:track:t3")]}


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


def test_replace_liked_songs_empty_clears_table(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.replace_liked_songs(conn, [LikedSong("t1", "X", "u", ["A"])])
    db.replace_liked_songs(conn, [])
    assert db.liked_songs_by_artist(conn) == {}


def test_all_event_ids(tmp_path):
    conn = db.connect(str(tmp_path / "t.db"))
    db.init_db(conn)
    db.upsert_concert(conn, make_concert(event_id="a"))
    db.upsert_concert(conn, make_concert(event_id="b"))

    assert db.all_event_ids(conn) == {"a", "b"}
