import datetime
from typing import Optional

from flask import Flask, redirect, render_template, request

import db
from config import Config, get_config


def create_app(config: Optional[Config] = None) -> Flask:
    config = config or get_config()
    app = Flask(__name__)

    @app.route("/")
    def index():
        conn = db.connect(config.db_path)
        db.init_db(conn)
        today = datetime.date.today().isoformat()
        concerts = db.upcoming_concerts(conn, today)
        fav_ids = db.favorite_event_ids(conn)
        songs_by_artist = db.liked_songs_by_artist(conn)

        show_favorites = request.args.get("favorites") == "1"
        if show_favorites:
            concerts = [c for c in concerts if c.event_id in fav_ids]

        rows = [
            {
                "concert": c,
                "is_favorite": c.event_id in fav_ids,
                "liked_songs": songs_by_artist.get(c.artist_name.casefold(), []),
            }
            for c in concerts
        ]
        return render_template(
            "index.html",
            rows=rows,
            last_run=db.get_last_run(conn),
            show_favorites=show_favorites,
            current_path=request.full_path.rstrip("?"),
        )

    @app.route("/favorite", methods=["POST"])
    def favorite():
        event_id = request.form.get("event_id", "").strip()
        favorited = False
        if event_id:
            conn = db.connect(config.db_path)
            db.init_db(conn)
            favorited = db.toggle_favorite(conn, event_id)

        if request.headers.get("X-Requested-With") == "fetch":
            return {"favorited": favorited}

        target = request.form.get("redirect", "/")
        if target not in ("/", "/?favorites=1"):
            target = "/"
        return redirect(target)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=8000)
