import os

import mysql.connector
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, request
from werkzeug.exceptions import HTTPException


load_dotenv()

app = Flask(__name__)
app.json.sort_keys = False

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "user": os.getenv("DB_USER", "SK"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "yts"),
}


def fetch_rows(query, params=(), fetch_one=False):
    connection = None
    cursor = None

    try:
        connection = mysql.connector.connect(**DB_CONFIG)
        cursor = connection.cursor(dictionary=True)
        cursor.execute(query, params)
        return cursor.fetchone() if fetch_one else cursor.fetchall()
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None and connection.is_connected():
            connection.close()


def get_pagination():
    limit = request.args.get("limit", default=50, type=int)
    offset = request.args.get("offset", default=0, type=int)

    if limit is None or offset is None or not 1 <= limit <= 100 or offset < 0:
        abort(400, description="Use limit from 1 to 100 and a non-negative offset.")

    return limit, offset


@app.get("/")
def index():
    return jsonify({
        "endpoints": {
            "movies": "/movies",
            "movie": "/movies/<yts_id>",
            "casts": "/movies/<yts_id>/casts",
            "torrents": "/movies/<yts_id>/torrents",
        }
    })


@app.get("/movies")
def get_movies():
    limit, offset = get_pagination()
    movies = fetch_rows(
        """
        SELECT yts_id, imdb_code, title, genre, screen_shots
        FROM movies
        ORDER BY yts_id DESC
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )
    return jsonify(movies)


@app.get("/movies/<int:yts_id>")
def get_movie(yts_id):
    movie = fetch_rows(
        """
        SELECT yts_id, imdb_code, title, genre, screen_shots
        FROM movies
        WHERE yts_id = %s
        """,
        (yts_id,),
        fetch_one=True,
    )

    if movie is None:
        abort(404, description="Movie not found.")

    return jsonify(movie)


@app.get("/movies/<int:yts_id>/casts")
def get_movie_casts(yts_id):
    limit, offset = get_pagination()
    casts = fetch_rows(
        """
        SELECT cast_id, first_name, last_name, yts_id
        FROM casts
        WHERE yts_id = %s
        ORDER BY cast_id
        LIMIT %s OFFSET %s
        """,
        (yts_id, limit, offset),
    )
    return jsonify(casts)


@app.get("/movies/<int:yts_id>/torrents")
def get_movie_torrents(yts_id):
    limit, offset = get_pagination()
    torrents = fetch_rows(
        """
        SELECT yts_id, torrent_hash, quality, `type`, size, download_link
        FROM torrents
        WHERE yts_id = %s
        ORDER BY quality, `type`
        LIMIT %s OFFSET %s
        """,
        (yts_id, limit, offset),
    )
    return jsonify(torrents)


@app.errorhandler(mysql.connector.Error)
def handle_database_error(error):
    app.logger.error("Database request failed: %s", error)
    return jsonify({"error": "Database request failed."}), 503


@app.errorhandler(HTTPException)
def handle_http_error(error):
    return jsonify({"error": error.description}), error.code


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
