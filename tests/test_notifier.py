import smtplib

import pytest

import notifier
from config import Config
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


def smtp_config():
    return Config(
        spotify_client_id="x", spotify_client_secret="x", spotify_refresh_token="x",
        ticketmaster_api_key="x", home_latlong="0,0", radius_miles=50, db_path=":memory:",
        smtp_host="smtp.x", smtp_port=587, smtp_user="user@x", smtp_password="pw",
        email_from="user@x", email_to="me@x",
    )


class FakeSMTP:
    instances = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.calls = []
        FakeSMTP.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append(("login", user, password))

    def send_message(self, msg):
        self.calls.append(("send", msg["Subject"], msg["From"], msg["To"]))


def test_send_email_uses_smtp_starttls_login_send(monkeypatch):
    FakeSMTP.instances = []
    monkeypatch.setattr(notifier.smtplib, "SMTP", FakeSMTP)

    notifier.send_email(smtp_config(), "Subj", "<p>hi</p>")

    s = FakeSMTP.instances[0]
    assert (s.host, s.port) == ("smtp.x", 587)
    assert s.timeout == 30
    assert "starttls" in s.calls
    assert ("login", "user@x", "pw") in s.calls
    assert ("send", "Subj", "user@x", "me@x") in s.calls


def test_send_email_propagates_smtp_errors(monkeypatch):
    class BoomSMTP(FakeSMTP):
        def login(self, user, password):
            raise smtplib.SMTPAuthenticationError(535, b"bad creds")

    monkeypatch.setattr(notifier.smtplib, "SMTP", BoomSMTP)

    with pytest.raises(smtplib.SMTPAuthenticationError):
        notifier.send_email(smtp_config(), "Subj", "<p>hi</p>")


def unconfigured_config():
    cfg = smtp_config()
    cfg.smtp_host = ""  # missing one required field disables email
    return cfg


def test_notify_no_op_when_unconfigured(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda *a: sent.append(a))

    assert notifier.notify_new_concerts(unconfigured_config(), [concert()]) is False
    assert sent == []


def test_notify_no_op_when_no_concerts(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda *a: sent.append(a))

    assert notifier.notify_new_concerts(smtp_config(), []) is False
    assert sent == []


def test_notify_sends_when_configured(monkeypatch):
    sent = []
    monkeypatch.setattr(notifier, "send_email", lambda cfg, subj, html: sent.append((subj, html)))

    assert notifier.notify_new_concerts(smtp_config(), [concert()]) is True
    assert len(sent) == 1
    assert sent[0][0] == "Concert Radar: 1 new show near you"


def test_notify_swallows_send_failure(monkeypatch, capsys):
    def boom(*a):
        raise RuntimeError("smtp down")
    monkeypatch.setattr(notifier, "send_email", boom)

    assert notifier.notify_new_concerts(smtp_config(), [concert()]) is False
    assert "smtp down" in capsys.readouterr().out  # failure is logged, not silent
