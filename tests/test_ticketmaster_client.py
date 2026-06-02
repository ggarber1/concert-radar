import pytest
import requests
import responses

import ticketmaster_client as tm

SAMPLE = {
    "_embedded": {
        "events": [
            {
                "id": "G5v0Z9",
                "name": "Phoebe Bridgers",
                "url": "https://tm.example/G5v0Z9",
                "dates": {"start": {"localDate": "2026-07-04"}},
                "_embedded": {
                    "venues": [
                        {
                            "name": "Red Rocks",
                            "city": {"name": "Morrison"},
                            "location": {"latitude": "39.66", "longitude": "-105.20"},
                        }
                    ],
                    "attractions": [{"name": "Phoebe Bridgers"}],
                },
            }
        ]
    }
}


@responses.activate
def test_search_events_parses_into_raw_events():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json=SAMPLE,
        status=200,
    )

    events = tm.search_events("Phoebe Bridgers", "39.7,-104.9", 50, "key")

    assert len(events) == 1
    ev = events[0]
    assert ev.concert.event_id == "G5v0Z9"
    assert ev.concert.venue == "Red Rocks"
    assert ev.concert.city == "Morrison"
    assert ev.concert.event_date == "2026-07-04"
    assert ev.concert.ticket_url == "https://tm.example/G5v0Z9"
    assert ev.concert.latitude == 39.66
    assert ev.attraction_names == ["Phoebe Bridgers"]


@responses.activate
def test_search_events_empty_when_no_embedded():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={},
        status=200,
    )

    assert tm.search_events("Nobody", "39.7,-104.9", 50, "key") == []


@responses.activate
def test_search_events_retries_on_429_then_succeeds():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={"fault": "rate"},
        status=429,
    )
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={},
        status=200,
    )
    calls = []

    result = tm.search_events("X", "39.7,-104.9", 50, "key", sleep=lambda s: calls.append(s))

    assert result == []
    assert calls == [1]  # backed off once (2**0)


@responses.activate
def test_search_events_raises_after_exhausting_retries():
    for _ in range(3):
        responses.get(
            "https://app.ticketmaster.com/discovery/v2/events.json",
            json={"fault": "rate"},
            status=429,
        )
    calls = []

    with pytest.raises(requests.HTTPError):
        tm.search_events("X", "39.7,-104.9", 50, "key", sleep=lambda s: calls.append(s))

    assert calls == [1, 2]  # slept before attempts 2 and 3, NOT after the final attempt


@responses.activate
def test_search_events_retries_on_500_then_succeeds():
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={"error": "server"},
        status=500,
    )
    responses.get(
        "https://app.ticketmaster.com/discovery/v2/events.json",
        json={},
        status=200,
    )

    result = tm.search_events("X", "39.7,-104.9", 50, "key", sleep=lambda s: None)

    assert result == []
