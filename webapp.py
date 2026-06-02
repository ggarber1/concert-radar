import datetime
from typing import Optional

from flask import Flask, render_template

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
        last_run = db.get_last_run(conn)
        return render_template("index.html", concerts=concerts, last_run=last_run)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=8000)
