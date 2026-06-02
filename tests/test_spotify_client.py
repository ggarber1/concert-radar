import pytest
import requests
import responses

import spotify_client
from models import Artist


@responses.activate
def test_get_access_token():
    responses.post(
        "https://accounts.spotify.com/api/token",
        json={"access_token": "abc123"},
        status=200,
    )

    token = spotify_client.get_access_token("cid", "secret", "refresh")

    assert token == "abc123"


@responses.activate
def test_liked_song_artists_follows_paging():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={
            "items": [{"track": {"artists": [{"name": "Phoebe Bridgers"}]}}],
            "next": "https://api.spotify.com/v1/me/tracks?offset=1",
        },
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/tracks?offset=1",
        json={
            "items": [{"track": {"artists": [{"name": "Julien Baker"}]}}],
            "next": None,
        },
        status=200,
    )

    names = spotify_client.liked_song_artists("token")

    assert names == {"Phoebe Bridgers", "Julien Baker"}


@responses.activate
def test_followed_artists_uses_cursor_paging():
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "boygenius"}], "next": None}},
        status=200,
    )

    names = spotify_client.followed_artists("token")

    assert names == {"boygenius"}


@responses.activate
def test_all_artists_dedups_case_insensitively():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={"items": [{"track": {"artists": [{"name": "boygenius"}]}}], "next": None},
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "Boygenius"}], "next": None}},
        status=200,
    )

    artists = spotify_client.all_artists("token")

    # Union {"boygenius","Boygenius"}; plain sorted() -> ["Boygenius","boygenius"]
    # (capital B sorts before lowercase b), so the first spelling kept is "Boygenius".
    assert artists == [Artist(name="Boygenius")]


@responses.activate
def test_followed_artists_follows_cursor_to_second_page():
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "boygenius"}],
                          "next": "https://api.spotify.com/v1/me/following?after=xyz"}},
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/following?after=xyz",
        json={"artists": {"items": [{"name": "Big Thief"}], "next": None}},
        status=200,
    )

    names = spotify_client.followed_artists("token")

    assert names == {"boygenius", "Big Thief"}


@responses.activate
def test_get_access_token_raises_on_error():
    responses.post(
        "https://accounts.spotify.com/api/token",
        json={"error": "invalid_grant"},
        status=400,
    )

    with pytest.raises(requests.exceptions.HTTPError):
        spotify_client.get_access_token("cid", "secret", "bad")
