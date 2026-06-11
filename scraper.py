import datetime
import time
from typing import Callable

import db
import matcher
import notifier
import spotify_client
import ticketmaster_client
from config import Config, get_config

THROTTLE_SECONDS = 0.25  # stay well under Ticketmaster's 5 req/sec


def run(conn, config: Config, ran_at: str, sleep: Callable[[float], None] = time.sleep) -> None:
    token = spotify_client.get_access_token(
        config.spotify_client_id, config.spotify_client_secret, config.spotify_refresh_token
    )
    tracks = spotify_client.liked_tracks(token)
    db.replace_liked_songs(conn, tracks)
    artist_names = {name for track in tracks for name in track.artist_names}
    artist_names |= spotify_client.followed_artists(token)
    artists = spotify_client.dedupe_artist_names(artist_names)

    pre_existing = db.all_event_ids(conn)
    new_by_id = {}

    concert_count = 0
    error_count = 0
    for artist in artists:
        try:
            raw_events = ticketmaster_client.search_events(
                artist.name, config.home_latlong, config.radius_miles, config.ticketmaster_api_key
            )
            for concert in matcher.filter_by_artist(artist.name, raw_events):
                db.upsert_concert(conn, concert)
                concert_count += 1
                if concert.event_id not in pre_existing and concert.event_id not in new_by_id:
                    new_by_id[concert.event_id] = concert
        except Exception as exc:  # isolate per-artist failure
            error_count += 1
            print(f"[scraper] error for artist {artist.name!r}: {exc}")
        sleep(THROTTLE_SECONDS)

    db.record_run(
        conn,
        ran_at=ran_at,
        artist_count=len(artists),
        concert_count=concert_count,
        error_count=error_count,
    )

    if pre_existing and new_by_id:  # skip notification on first run (empty DB)
        notifier.notify_new_concerts(config, list(new_by_id.values()))


def main() -> None:
    config = get_config()
    conn = db.connect(config.db_path)
    db.init_db(conn)
    ran_at = datetime.datetime.now().isoformat(timespec="seconds")
    run(conn, config, ran_at=ran_at)
    print("[scraper] done")


if __name__ == "__main__":
    main()
