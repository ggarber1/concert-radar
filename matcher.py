from typing import List

from models import Concert, RawEvent


def is_match(name_a: str, name_b: str) -> bool:
    return name_a.strip().casefold() == name_b.strip().casefold()


def filter_by_artist(artist_name: str, raw_events: List[RawEvent]) -> List[Concert]:
    matched: List[Concert] = []
    for event in raw_events:
        if any(is_match(artist_name, attraction) for attraction in event.attraction_names):
            c = event.concert
            matched.append(
                Concert(
                    event_id=c.event_id, artist_name=artist_name, venue=c.venue,
                    city=c.city, event_date=c.event_date, ticket_url=c.ticket_url,
                    latitude=c.latitude, longitude=c.longitude,
                )
            )
    return matched
