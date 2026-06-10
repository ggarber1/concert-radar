import html as html_lib
from typing import List, Tuple

from models import Concert


def build_digest(concerts: List[Concert]) -> Tuple[str, str]:
    count = len(concerts)
    subject = f"Concert Radar: {count} new show{'s' if count != 1 else ''} near you"

    items = []
    for c in concerts:
        artist = html_lib.escape(c.artist_name)
        date = html_lib.escape(c.event_date)
        location = html_lib.escape(c.venue)
        if c.city:
            location += ", " + html_lib.escape(c.city)
        if c.ticket_url and c.ticket_url.startswith("http"):
            link = f' &middot; <a href="{html_lib.escape(c.ticket_url)}">Buy tickets</a>'
        else:
            link = ""
        items.append(
            f"<li><strong>{artist}</strong> &mdash; {date} &mdash; {location}{link}</li>"
        )

    body = (
        "<h2>New concerts near you</h2>\n<ul>\n"
        + "\n".join(items)
        + "\n</ul>"
    )
    return subject, body
