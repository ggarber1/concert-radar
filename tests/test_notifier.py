import notifier
from models import Concert


def concert(event_id="e1", artist="Phoebe Bridgers", venue="Red Rocks",
            city="Morrison", date="2026-07-04", url="https://tm/e1"):
    return Concert(event_id=event_id, artist_name=artist, venue=venue, city=city,
                   event_date=date, ticket_url=url, latitude=None, longitude=None)


def test_build_digest_subject_and_links():
    subject, body = notifier.build_digest([
        concert(event_id="e1", artist="Phoebe Bridgers", venue="Red Rocks", url="https://tm/e1"),
        concert(event_id="e2", artist="boygenius", venue="Sinclair", city="Cambridge", url=""),
    ])

    assert subject == "Concert Radar: 2 new shows near you"
    assert "Phoebe Bridgers" in body
    assert "Red Rocks" in body
    assert 'href="https://tm/e1"' in body   # http url -> clickable
    assert "boygenius" in body
    assert "Sinclair" in body
    assert "Cambridge" in body              # city appended when present
    assert 'href=""' not in body            # empty url -> no anchor


def test_build_digest_singular_subject():
    subject, _ = notifier.build_digest([concert()])
    assert subject == "Concert Radar: 1 new show near you"


def test_build_digest_escapes_fields():
    subject, body = notifier.build_digest([concert(artist="A & B <x>")])
    assert "A &amp; B &lt;x&gt;" in body
    assert "<x>" not in body


def test_build_digest_blocks_non_http_scheme():
    _, body = notifier.build_digest([concert(url="javascript:alert(1)")])
    assert "<a" not in body            # non-http scheme -> no anchor rendered
    assert "javascript:alert(1)" not in body
