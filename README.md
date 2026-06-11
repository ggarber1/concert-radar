# Concert Radar

Self-hosted dashboard that scrapes your Spotify liked-song artists + followed
artists and shows upcoming Ticketmaster concerts near a fixed home location.

## Setup (on the Raspberry Pi)

```bash
git clone <repo> ~/concert-radar && cd ~/concert-radar
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then edit values
```

Get credentials:
- **Spotify:** create an app at developer.spotify.com, copy Client ID/Secret
  into `.env`, add redirect URI `http://127.0.0.1:8888/callback`, then run
  `python spotify_auth.py` and paste the printed `SPOTIFY_REFRESH_TOKEN` into `.env`.
  **Requires Spotify Premium** on the account that owns the app — since
  Feb 2026, Web API access in Development Mode is Premium-only, and the app
  stops working if that subscription lapses. The endpoints this app uses
  (`/me/tracks`, `/me/following`) are your own library/follows and are not
  affected by the Feb 2026 endpoint deprecations.
- **Ticketmaster:** get a Discovery API key at developer.ticketmaster.com.
- **Location:** set `HOME_LATLONG` (e.g. `39.7392,-104.9903`) and `RADIUS_MILES`.

## Email notifications (optional)

After each scrape, Concert Radar can email you an HTML digest of concerts that
are newly listed since the last run. It's off until you fill in the `SMTP_*` /
`EMAIL_*` values in `.env`.

You need an **app password** (a dedicated password your email provider generates
for scripts when 2-factor auth is on — not your normal password):

- **Gmail:** enable 2-Step Verification, then create one at
  https://myaccount.google.com/apppasswords. Use `SMTP_HOST=smtp.gmail.com`,
  `SMTP_PORT=587`, `SMTP_USER`/`EMAIL_FROM` = your address, `SMTP_PASSWORD` = the
  16-char app password, `EMAIL_TO` = where digests go.
- **Outlook.com:** enable two-step verification at account.microsoft.com, create
  an app password under Advanced security options, and use
  `SMTP_HOST=smtp-mail.outlook.com`, `SMTP_PORT=587`.

If any of `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`, `EMAIL_TO` is
blank, notifications are silently disabled. The first scrape on a brand-new
`data.db` does not email (so you aren't blasted with your whole backlog).

## Run once (sanity check)

```bash
python scraper.py                              # populates data.db
gunicorn --bind 0.0.0.0:8000 'webapp:create_app()'   # visit http://<pi-ip>:8000
```

## Install as services

```bash
sudo cp deploy/concert-radar-* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now concert-radar-web.service
sudo systemctl enable --now concert-radar-scraper.timer
```

Check status: `systemctl list-timers | grep concert-radar` and
`journalctl -u concert-radar-scraper -e`.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -v
```

## Known limitations
- Concerts come from Ticketmaster only; small/DIY shows may be missing.
- Artist↔event matching is case-insensitive exact name match, so unusual
  spellings can be missed.
- Spotify Web API needs Premium (see Setup). If the scraper suddenly logs
  401/403s from Spotify, check the subscription first.
