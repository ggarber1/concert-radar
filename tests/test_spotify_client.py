import pytest
import requests
import responses

import spotify_client
from models import Artist, LikedSong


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
def test_followed_artists_uses_cursor_paging():
    responses.get(
        "https://api.spotify.com/v1/me/following",
        json={"artists": {"items": [{"name": "boygenius"}], "next": None}},
        status=200,
    )

    names = spotify_client.followed_artists("token")

    assert names == {"boygenius"}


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


@responses.activate
def test_liked_tracks_parses_and_pages():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={
            "items": [{"track": {
                "id": "t1",
                "name": "Graceland",
                "uri": "spotify:track:t1",
                "external_urls": {"spotify": "https://open.spotify.com/track/t1"},
                "artists": [{"name": "Paul Simon"}],
            }}],
            "next": "https://api.spotify.com/v1/me/tracks?offset=1",
        },
        status=200,
    )
    responses.get(
        "https://api.spotify.com/v1/me/tracks?offset=1",
        json={
            "items": [{"track": {
                "id": "t2",
                "name": "Duo",
                "uri": "spotify:track:t2",
                "external_urls": {"spotify": "https://open.spotify.com/track/t2"},
                "artists": [{"name": "A"}, {"name": "B"}],
            }}],
            "next": None,
        },
        status=200,
    )

    tracks = spotify_client.liked_tracks("token")

    assert tracks == [
        LikedSong("t1", "Graceland", "spotify:track:t1", ["Paul Simon"]),
        LikedSong("t2", "Duo", "spotify:track:t2", ["A", "B"]),
    ]


@responses.activate
def test_liked_tracks_handles_missing_uri_and_skips_nameless_artists():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={"items": [{"track": {
            "id": "t9",
            "name": "No URL",
            # no "uri" key -> spotify_uri should default to ""
            "artists": [{"name": "Solo"}, {"foo": "bar"}],  # second artist has no name
        }}], "next": None},
        status=200,
    )

    tracks = spotify_client.liked_tracks("token")

    assert tracks == [LikedSong("t9", "No URL", "", ["Solo"])]


def test_dedupe_artist_names_casefold():
    result = spotify_client.dedupe_artist_names(["boygenius", "Boygenius", "Phoebe Bridgers"])
    assert result == [Artist(name="Boygenius"), Artist(name="Phoebe Bridgers")]


@responses.activate
def test_liked_tracks_skips_tracks_without_id():
    responses.get(
        "https://api.spotify.com/v1/me/tracks",
        json={"items": [
            {"track": {"name": "Ghost", "artists": [{"name": "X"}]}},          # no id -> skipped
            {"track": {"id": "t5", "name": "Real", "artists": [{"name": "Y"}]}},
        ], "next": None},
        status=200,
    )

    tracks = spotify_client.liked_tracks("token")

    assert [t.track_id for t in tracks] == ["t5"]


def test_dedupe_artist_names_accepts_a_set():
    assert spotify_client.dedupe_artist_names({"boygenius", "Boygenius"}) == [Artist(name="Boygenius")]
