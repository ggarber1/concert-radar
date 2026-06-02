"""One-time helper: mint a Spotify refresh token for this app.

Usage:
    1. In the Spotify developer dashboard, add redirect URI
       http://127.0.0.1:8888/callback to your app.
    2. Run: python spotify_auth.py
    3. Approve in the browser; the script captures the code and prints
       SPOTIFY_REFRESH_TOKEN to paste into .env.
"""
import http.server
import os
import urllib.parse
import webbrowser

import requests
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.environ["SPOTIFY_CLIENT_ID"]
CLIENT_SECRET = os.environ["SPOTIFY_CLIENT_SECRET"]
REDIRECT_URI = "http://127.0.0.1:8888/callback"
SCOPES = "user-library-read user-follow-read"

auth_code = {}


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        query = urllib.parse.urlparse(self.path).query
        params = urllib.parse.parse_qs(query)
        auth_code["code"] = params.get("code", [None])[0]
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Done. You can close this tab and return to the terminal.")

    def log_message(self, *args):
        pass


def main():
    auth_url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": SCOPES,
    })
    print("Opening browser for Spotify authorization...")
    print(auth_url)
    webbrowser.open(auth_url)

    server = http.server.HTTPServer(("127.0.0.1", 8888), Handler)
    server.handle_request()  # serve exactly one callback

    resp = requests.post(
        "https://accounts.spotify.com/api/token",
        data={
            "grant_type": "authorization_code",
            "code": auth_code["code"],
            "redirect_uri": REDIRECT_URI,
        },
        auth=(CLIENT_ID, CLIENT_SECRET),
        timeout=15,
    )
    resp.raise_for_status()
    refresh_token = resp.json().get("refresh_token")
    if not refresh_token:
        print(
            "\nNo refresh_token in the response. Spotify only returns one on the "
            "first authorization. Remove this app from your Spotify account "
            "(https://www.spotify.com/account/apps/) and run this again."
        )
        return
    print("\nSPOTIFY_REFRESH_TOKEN=" + refresh_token)


if __name__ == "__main__":
    main()
