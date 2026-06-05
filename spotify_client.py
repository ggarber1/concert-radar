from typing import Iterable, List, Set

import requests

from models import Artist, LikedSong

TOKEN_URL = "https://accounts.spotify.com/api/token"
TRACKS_URL = "https://api.spotify.com/v1/me/tracks"
FOLLOWING_URL = "https://api.spotify.com/v1/me/following"


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    resp = requests.post(
        TOKEN_URL,
        data={"grant_type": "refresh_token", "refresh_token": refresh_token},
        auth=(client_id, client_secret),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()["access_token"]


def _headers(access_token: str) -> dict:
    return {"Authorization": f"Bearer {access_token}"}


def liked_tracks(access_token: str) -> List[LikedSong]:
    tracks: List[LikedSong] = []
    url = TRACKS_URL
    params = {"limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("items", []):
            track = item.get("track") or {}
            track_id = track.get("id")
            if not track_id:
                continue
            artist_names = [
                a["name"] for a in track.get("artists", []) if a.get("name")
            ]
            spotify_url = (track.get("external_urls") or {}).get("spotify", "")
            tracks.append(LikedSong(
                track_id=track_id,
                track_name=track.get("name", ""),
                spotify_url=spotify_url,
                artist_names=artist_names,
            ))
        url = data.get("next")
        params = None  # `next` already encodes limit/offset
    return tracks


def followed_artists(access_token: str) -> Set[str]:
    names: Set[str] = set()
    url = FOLLOWING_URL
    params = {"type": "artist", "limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        block = resp.json().get("artists", {})
        for artist in block.get("items", []):
            name = artist.get("name")
            if name:
                names.add(name)
        url = block.get("next")
        params = None
    return names


def dedupe_artist_names(names: Iterable[str]) -> List[Artist]:
    seen = {}
    for name in sorted(names):
        key = name.casefold()
        if key not in seen:
            seen[key] = name
    return [Artist(name=name) for name in seen.values()]
