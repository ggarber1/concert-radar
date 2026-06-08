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
