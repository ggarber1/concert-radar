import sqlite3
from typing import Dict, List, Optional, Set, Tuple

from models import Concert, LikedSong

SCHEMA = """
CREATE TABLE IF NOT EXISTS concerts (
    event_id    TEXT PRIMARY KEY,
    artist_name TEXT NOT NULL,
    venue       TEXT,
    city        TEXT,
    event_date  TEXT NOT NULL,
    ticket_url  TEXT,
    latitude    REAL,
    longitude   REAL
);

CREATE TABLE IF NOT EXISTS meta (
    id            INTEGER PRIMARY KEY CHECK (id = 1),
    ran_at        TEXT,
    artist_count  INTEGER,
    concert_count INTEGER,
    error_count   INTEGER
);

CREATE TABLE IF NOT EXISTS liked_songs (
    track_id    TEXT NOT NULL,
    artist_name TEXT NOT NULL,
    track_name  TEXT NOT NULL,
    spotify_uri TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (track_id, artist_name)
);

CREATE TABLE IF NOT EXISTS favorites (
    event_id TEXT PRIMARY KEY
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def upsert_concert(conn: sqlite3.Connection, concert: Concert) -> None:
    conn.execute(
        """
        INSERT INTO concerts
            (event_id, artist_name, venue, city, event_date, ticket_url, latitude, longitude)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(event_id) DO UPDATE SET
            artist_name = excluded.artist_name,
            venue       = excluded.venue,
            city        = excluded.city,
            event_date  = excluded.event_date,
            ticket_url  = excluded.ticket_url,
            latitude    = excluded.latitude,
            longitude   = excluded.longitude
        """,
        (
            concert.event_id, concert.artist_name, concert.venue, concert.city,
            concert.event_date, concert.ticket_url, concert.latitude, concert.longitude,
        ),
    )
    conn.commit()


def upcoming_concerts(conn: sqlite3.Connection, today: str) -> List[Concert]:
    rows = conn.execute(
        "SELECT * FROM concerts WHERE event_date >= ? ORDER BY event_date ASC",
        (today,),
    ).fetchall()
    return [
        Concert(
            event_id=r["event_id"], artist_name=r["artist_name"], venue=r["venue"],
            city=r["city"], event_date=r["event_date"], ticket_url=r["ticket_url"],
            latitude=r["latitude"], longitude=r["longitude"],
        )
        for r in rows
    ]


def record_run(conn: sqlite3.Connection, ran_at: str, artist_count: int,
               concert_count: int, error_count: int) -> None:
    conn.execute(
        """
        INSERT INTO meta (id, ran_at, artist_count, concert_count, error_count)
        VALUES (1, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            ran_at = excluded.ran_at,
            artist_count = excluded.artist_count,
            concert_count = excluded.concert_count,
            error_count = excluded.error_count
        """,
        (ran_at, artist_count, concert_count, error_count),
    )
    conn.commit()


def get_last_run(conn: sqlite3.Connection) -> Optional[dict]:
    row = conn.execute("SELECT * FROM meta WHERE id = 1").fetchone()
    return dict(row) if row else None


def replace_liked_songs(conn: sqlite3.Connection, liked_songs: List[LikedSong]) -> None:
    rows = [
        (s.track_id, artist, s.track_name, s.spotify_uri)
        for s in liked_songs
        for artist in s.artist_names
    ]
    with conn:
        conn.execute("DELETE FROM liked_songs")
        conn.executemany(
            """
            INSERT OR REPLACE INTO liked_songs (track_id, artist_name, track_name, spotify_uri)
            VALUES (?, ?, ?, ?)
            """,
            rows,
        )


def liked_songs_by_artist(conn: sqlite3.Connection) -> Dict[str, List[Tuple[str, str]]]:
    rows = conn.execute(
        "SELECT artist_name, track_name, spotify_uri FROM liked_songs"
    ).fetchall()
    grouped: Dict[str, List[Tuple[str, str]]] = {}
    seen: Dict[str, set] = {}
    for r in rows:
        key = r["artist_name"].casefold()
        pair = (r["track_name"], r["spotify_uri"])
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


def all_event_ids(conn: sqlite3.Connection) -> Set[str]:
    rows = conn.execute("SELECT event_id FROM concerts").fetchall()
    return {r["event_id"] for r in rows}
