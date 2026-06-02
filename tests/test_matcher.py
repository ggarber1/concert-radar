import matcher
from models import Concert, RawEvent


def raw(event_id, attractions):
    concert = Concert(
        event_id=event_id, artist_name="", venue="V", city="C",
        event_date="2026-07-04", ticket_url="http://x", latitude=None, longitude=None,
    )
    return RawEvent(concert=concert, attraction_names=attractions)


def test_is_match_is_case_and_space_insensitive():
    assert matcher.is_match("Phoebe Bridgers", " phoebe bridgers ")
    assert not matcher.is_match("Phoebe Bridgers", "Julien Baker")
    assert not matcher.is_match("Phoebe", "Phoebe Bridgers")  # no substring matching


def test_filter_keeps_matching_events_and_sets_artist_name():
    events = [
        raw("a", ["Phoebe Bridgers"]),
        raw("b", ["Some Opener", "Phoebe Bridgers"]),
        raw("c", ["Unrelated Band"]),
    ]

    result = matcher.filter_by_artist("phoebe bridgers", events)

    assert [c.event_id for c in result] == ["a", "b"]
    assert all(c.artist_name == "phoebe bridgers" for c in result)
    assert result[0].venue == "V"
    assert result[0].city == "C"
    assert result[0].event_date == "2026-07-04"
