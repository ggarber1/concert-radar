from typing import List, Set

import requests

from models import Artist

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


def liked_song_artists(access_token: str) -> Set[str]:
    names: Set[str] = set()
    url = TRACKS_URL
    params = {"limit": 50}
    while url:
        resp = requests.get(url, headers=_headers(access_token), params=params, timeout=15)
        resp.raise_for_status()
        data = resp.json()
        for item in data.get("items", []):
            track = item.get("track") or {}
            for artist in track.get("artists", []):
                name = artist.get("name")
                if name:
                    names.add(name)
        url = data.get("next")
        params = None  # `next` already encodes offset
    return names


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


def all_artists(access_token: str) -> List[Artist]:
    combined = liked_song_artists(access_token) | followed_artists(access_token)
    # Dedup case-insensitively, keeping the first spelling in sorted order (deterministic).
    seen = {}
    for name in sorted(combined):
        key = name.casefold()
        if key not in seen:
            seen[key] = name
    return [Artist(name=name) for name in seen.values()]
