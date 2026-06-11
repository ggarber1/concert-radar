import html as html_lib
import smtplib
from email.message import EmailMessage
from typing import List, Tuple

from config import Config, smtp_configured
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


def send_email(config: Config, subject: str, html: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = config.email_from
    msg["To"] = config.email_to
    msg.set_content("New concerts near you — view this email in an HTML-capable client.")
    msg.add_alternative(html, subtype="html")

    with smtplib.SMTP(config.smtp_host, config.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(config.smtp_user, config.smtp_password)
        smtp.send_message(msg)


def notify_new_concerts(config: Config, concerts: List[Concert]) -> bool:
    if not concerts or not smtp_configured(config):
        return False
    subject, html = build_digest(concerts)
    try:
        send_email(config, subject, html)
    except Exception as exc:  # best-effort: never propagate to the scrape
        print(f"[notifier] email send failed: {exc}")
        return False
    return True
