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
    )
