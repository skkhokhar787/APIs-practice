import json
import mysql.connector

from curl_cffi import requests
from concurrent.futures import ThreadPoolExecutor, as_completed


BASE_URL = "https://movies-api.accel.li/api/v2/"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Accept-Language": "en-US,en;q=0.9"
}

DB_CONFIG = {
    "host": "localhost",
    "user": "SK",
    "password": "Root123..",
    "database": "yts"
}


def create_tables(cursor):
    queries = [
        """
        CREATE TABLE IF NOT EXISTS movies (
            yts_id INT UNSIGNED NOT NULL PRIMARY KEY,
            imdb_code VARCHAR(20),
            title VARCHAR(255),
            genre TEXT,
            screen_shots TEXT,
            cover_img VARCHAR(2048)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS casts (
            cast_id INT UNSIGNED NOT NULL,
            first_name VARCHAR(100) NOT NULL,
            last_name VARCHAR(100) NOT NULL DEFAULT '',
            yts_id INT UNSIGNED NOT NULL,
            PRIMARY KEY (cast_id, yts_id),
            FOREIGN KEY (yts_id) REFERENCES movies(yts_id)
                ON DELETE CASCADE
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS torrents (
            yts_id INT UNSIGNED NOT NULL,
            torrent_hash VARCHAR(100) NOT NULL,
            quality VARCHAR(50),
            type VARCHAR(50),
            size VARCHAR(50),
            download_link VARCHAR(2048),
            PRIMARY KEY (yts_id, torrent_hash),
            FOREIGN KEY (yts_id) REFERENCES movies(yts_id)
                ON DELETE CASCADE
        )
        """
    ]

    for query in queries:
        cursor.execute(query)


def fetch_movies(page):

    url = BASE_URL + "list_movies.json"

    params = {
        "page": page,
        "limit": 50
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers=HEADERS,
            impersonate="chrome131",
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        return result["data"]["movies"]

    except Exception as e:
        print(f"Page {page} failed: {e}")
        return []

def fetch_movie_details(movie_id):

    url = BASE_URL + "movie_details.json"

    params = {
        "movie_id": movie_id,
        "with_cast": "true"
    }

    try:
        response = requests.get(
            url,
            params=params,
            headers=HEADERS,
            impersonate="chrome131",
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        return result["data"]["movie"]

    except Exception as e:
        print(f"Movie {movie_id} failed: {e}")
        return None


def insert_movies(cursor, movie):

    screenshots = [
        movie.get("large_screenshot_image1"),
        movie.get("large_screenshot_image2"),
        movie.get("large_screenshot_image3")
    ]

    genres = movie.get("genres", [])

    query = """
        INSERT INTO movies
        (yts_id, imdb_code, title, genre, screen_shots, cover_img)

        VALUES (%s, %s, %s, %s, %s, %s)

        ON DUPLICATE KEY UPDATE
            imdb_code = VALUES(imdb_code),
            title = VALUES(title),
            genre = VALUES(genre),
            screen_shots = VALUES(screen_shots),
            cover_img = VALUES(cover_img)
    """

    values = (
        movie["id"],
        movie.get("imdb_code"),
        movie.get("title"),
        ", ".join(genres),
        json.dumps(screenshots),
        movie.get("large_cover_image")
    )

    cursor.execute(query, values)


def insert_casts(cursor, movie):

    cast_members = movie.get("cast", [])

    query = """
        INSERT IGNORE INTO casts
        (cast_id, first_name, last_name, yts_id)

        VALUES (%s, %s, %s, %s)
    """

    values = []

    for actor in cast_members:

        name = actor.get("name", "").strip()

        if not name:
            continue

        name_parts = name.split(maxsplit=1)

        first_name = name_parts[0]
        last_name = name_parts[1] if len(name_parts) > 1 else ""

        values.append((
            actor.get("id"),
            first_name,
            last_name,
            movie["id"]
        ))

    if values:
        cursor.executemany(query, values)
    

def insert_torrents(cursor, movie):

    torrents = movie.get("torrents", [])

    query = """
        INSERT INTO torrents
        (yts_id, torrent_hash, quality, type, size, download_link)

        VALUES (%s, %s, %s, %s, %s, %s)

        ON DUPLICATE KEY UPDATE
            quality = VALUES(quality),
            type = VALUES(type),
            size = VALUES(size),
            download_link = VALUES(download_link)
    """

    values = []

    for torrent in torrents:

        values.append((
            movie["id"],
            torrent.get("hash"),
            torrent.get("quality"),
            torrent.get("type"),
            torrent.get("size"),
            torrent.get("url")
        ))

    if values:
        cursor.executemany(query, values)


def main():

    db = mysql.connector.connect(**DB_CONFIG)

    cursor = db.cursor()

    total_movies = 0

    try:
        create_tables(cursor)

        # Fetch 20 pages concurrently

        all_movies = []

        with ThreadPoolExecutor(max_workers=20) as executor:

            futures = [
                executor.submit(fetch_movies, page)
                for page in range(1, 21)
            ]

            for future in as_completed(futures):

                movies = future.result()

                all_movies.extend(movies)

        print(f"Total movies fetched: {len(all_movies)}")


        # Fetch individual movie details concurrently

        with ThreadPoolExecutor(max_workers=20) as executor:

            futures = {
                executor.submit(fetch_movie_details, movie["id"]): movie["id"]
                for movie in all_movies
            }

            for future in as_completed(futures):

                movie = future.result()

                if not movie:
                    continue

                # Store movie information
                insert_movies(cursor, movie)

                # Store cast information
                insert_casts(cursor, movie)

                # Store torrent information
                insert_torrents(cursor, movie)

                total_movies += 1

                # Commit every 100 movies
                if total_movies % 100 == 0:

                    db.commit()

                    print(f"Processed: {total_movies} movies")


        db.commit()

        print("\nAll data stored successfully!")
        print(f"Total processed movies: {total_movies}")


    except Exception as e:

        db.rollback()

        print(f"Database error: {e}")


    finally:

        cursor.close()
        db.close()


if __name__ == "__main__":
    main()

