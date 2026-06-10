import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Config:
    spotify_client_id: str
    spotify_client_secret: str
    spotify_refresh_token: str
    ticketmaster_api_key: str
    home_latlong: str
    radius_miles: int
    db_path: str
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = ""


def get_config() -> Config:
    load_dotenv()
    return Config(
        spotify_client_id=os.environ["SPOTIFY_CLIENT_ID"],
        spotify_client_secret=os.environ["SPOTIFY_CLIENT_SECRET"],
        spotify_refresh_token=os.environ["SPOTIFY_REFRESH_TOKEN"],
        ticketmaster_api_key=os.environ["TICKETMASTER_API_KEY"],
        home_latlong=os.environ["HOME_LATLONG"],
        radius_miles=int(os.environ.get("RADIUS_MILES", "50")),
        db_path=os.environ.get("DB_PATH", "data.db"),
        smtp_host=os.environ.get("SMTP_HOST", ""),
        smtp_port=int(os.environ.get("SMTP_PORT", "587")),
        smtp_user=os.environ.get("SMTP_USER", ""),
        smtp_password=os.environ.get("SMTP_PASSWORD", ""),
        email_from=os.environ.get("EMAIL_FROM", ""),
        email_to=os.environ.get("EMAIL_TO", ""),
    )


def smtp_configured(config: Config) -> bool:
    return all([
        config.smtp_host, config.smtp_user, config.smtp_password,
        config.email_from, config.email_to,
    ])
