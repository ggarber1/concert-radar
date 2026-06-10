import pytest

import config as config_module


BASE_ENV = {
    "SPOTIFY_CLIENT_ID": "cid",
    "SPOTIFY_CLIENT_SECRET": "secret",
    "SPOTIFY_REFRESH_TOKEN": "refresh",
    "TICKETMASTER_API_KEY": "tmkey",
    "HOME_LATLONG": "39.7,-104.9",
}


@pytest.fixture(autouse=True)
def no_dotenv_file(monkeypatch):
    # Tests must depend only on the patched environment, never on a real .env
    monkeypatch.setattr(config_module, "load_dotenv", lambda *a, **k: False)


def test_get_config_reads_env_with_defaults(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("RADIUS_MILES", raising=False)

    cfg = config_module.get_config()

    assert cfg.spotify_client_id == "cid"
    assert cfg.ticketmaster_api_key == "tmkey"
    assert cfg.home_latlong == "39.7,-104.9"
    assert cfg.radius_miles == 50  # default
    assert cfg.db_path == "data.db"  # default


def test_get_config_missing_required_raises(monkeypatch):
    for k in BASE_ENV:
        monkeypatch.delenv(k, raising=False)

    with pytest.raises(KeyError):
        config_module.get_config()


def test_get_config_smtp_defaults(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    for k in ["SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO", "SMTP_PORT"]:
        monkeypatch.delenv(k, raising=False)

    cfg = config_module.get_config()

    assert cfg.smtp_host == ""
    assert cfg.smtp_port == 587
    assert config_module.smtp_configured(cfg) is False


def test_smtp_configured_true_when_all_present(monkeypatch):
    for k, v in BASE_ENV.items():
        monkeypatch.setenv(k, v)
    for k, v in {"SMTP_HOST": "smtp.x", "SMTP_USER": "u@x", "SMTP_PASSWORD": "p",
                 "EMAIL_FROM": "u@x", "EMAIL_TO": "me@x"}.items():
        monkeypatch.setenv(k, v)

    cfg = config_module.get_config()

    assert config_module.smtp_configured(cfg) is True
