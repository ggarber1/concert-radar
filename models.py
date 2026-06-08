from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class Artist:
    name: str


@dataclass
class Concert:
    event_id: str
    artist_name: str
    venue: str
    city: str
    event_date: str  # ISO date, e.g. "2026-07-04"
    ticket_url: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None


@dataclass
class RawEvent:
    concert: Concert
    attraction_names: List[str]


@dataclass
class LikedSong:
    track_id: str
    track_name: str
    spotify_uri: str
    artist_names: List[str]
