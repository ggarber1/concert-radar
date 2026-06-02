import time
from typing import Callable, List

import requests

from models import Concert, RawEvent

DISCOVERY_URL = "https://app.ticketmaster.com/discovery/v2/events.json"


def search_events(artist_name: str, latlong: str, radius: int, api_key: str,
                  sleep: Callable[[float], None] = time.sleep) -> List[RawEvent]:
    params = {
        "apikey": api_key,
        "keyword": artist_name,
        "classificationName": "music",
        "latlong": latlong,
        "radius": radius,
        "unit": "miles",
        "size": 50,
    }
    resp = _get_with_retry(params, sleep)
    events = resp.json().get("_embedded", {}).get("events", [])
    return [_parse_event(e) for e in events]


def _get_with_retry(params: dict, sleep: Callable[[float], None], attempts: int = 3):
    resp = None
    for i in range(attempts):
        resp = requests.get(DISCOVERY_URL, params=params, timeout=15)
        if resp.status_code == 429 or resp.status_code >= 500:
            if i < attempts - 1:  # only back off if another attempt remains
                sleep(2 ** i)
            continue
        resp.raise_for_status()
        return resp
    resp.raise_for_status()
    return resp


def _parse_event(event: dict) -> RawEvent:
    embedded = event.get("_embedded", {})
    venues = embedded.get("venues", [])
    venue = venues[0] if venues else {}
    location = venue.get("location", {})
    attractions = [a["name"] for a in embedded.get("attractions", []) if "name" in a]

    def _float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    concert = Concert(
        event_id=event["id"],
        artist_name="",  # filled in by matcher
        venue=venue.get("name", ""),
        city=(venue.get("city") or {}).get("name", ""),
        event_date=event.get("dates", {}).get("start", {}).get("localDate", ""),
        ticket_url=event.get("url", ""),
        latitude=_float(location.get("latitude")),
        longitude=_float(location.get("longitude")),
    )
    return RawEvent(concert=concert, attraction_names=attractions)
