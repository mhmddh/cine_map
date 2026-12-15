"""Fetch cinemas, movies and showtimes from the public MesSéances JSON API.

The site publishes a documented, read-only API (https://messeances.fr/api/v1/openapi.json),
so no HTML parsing is needed. robots.txt allows /api/v1/ (except account/auth/internal).
Rate limit is about 1 request per second, so we wait a little before every call.
"""
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://messeances.fr/api/v1"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; student-scraper/1.0)",
    "Accept": "application/json",
}
IDF_DEPARTMENTS = {"75", "77", "78", "91", "92", "93", "94", "95"}  # Paris + Île-de-France
PARIS_TZ = ZoneInfo("Europe/Paris")
DELAY_SECONDS = 1.1  # stay under ~1 request/second
CHUNK_SIZE = 100     # the API accepts at most 100 theater ids per call
WINDOW_DAYS = 7      # keep showtimes from now until 7 days ahead
CLOSE_MARGIN_MINUTES = 15  # online booking usually closes shortly before the start

session = requests.Session()
session.headers.update(HEADERS)


def get_json(path, params=None, retries=3):
    """GET an API path and return the decoded JSON. Retries on 429, 5xx and network errors."""
    for attempt in range(1, retries + 1):
        time.sleep(DELAY_SECONDS)
        try:
            response = session.get(BASE_URL + path, params=params, timeout=30)
        except requests.RequestException as error:
            print(f"    network error ({type(error).__name__}), attempt {attempt}/{retries}")
            time.sleep(3 * attempt)
            continue

        if response.status_code == 429:  # too many requests: wait as the server asks
            try:
                wait = min(int(response.headers.get("Retry-After", 5)), 60)
            except ValueError:
                wait = 5
            print(f"    rate limited, waiting {wait}s")
            time.sleep(wait)
            continue
        if response.status_code >= 500:
            print(f"    server error {response.status_code}, attempt {attempt}/{retries}")
            time.sleep(3 * attempt)
            continue

        response.raise_for_status()  # other 4xx = a bug in our request, stop here
        return response.json()

    raise RuntimeError(f"giving up on {path} after {retries} attempts")


def chunks(items, size):
    for i in range(0, len(items), size):
        yield items[i:i + size]


def clean(value):
    """Turn empty strings into None and strip whitespace."""
    if isinstance(value, str):
        value = value.strip()
    return value or None


def to_paris(utc_text):
    """'2026-12-10T12:00:00Z' -> aware datetime in Europe/Paris (or None)."""
    if not utc_text:
        return None
    try:
        return datetime.fromisoformat(utc_text.replace("Z", "+00:00")).astimezone(PARIS_TZ)
    except ValueError:
        return None


# ---------------------------------------------------------------- cinemas

def get_cinemas():
    """All partner cinemas whose postal code is in Paris / Île-de-France."""
    cinemas = []
    for theater in get_json("/theaters"):
        postal_code = clean(theater.get("postal_code")) or ""
        if postal_code[:2] not in IDF_DEPARTMENTS or not theater.get("id"):
            continue
        cinemas.append({
            "_id": theater["id"],
            "name": clean(theater.get("name")),
            "address": clean(theater.get("address")),
            "city": clean(theater.get("city")),
            "postal_code": postal_code,
            "latitude": theater.get("latitude"),  # used by the map, None if unknown
            "longitude": theater.get("longitude"),
        })
    return cinemas


# ---------------------------------------------------------------- movies

def clean_movie(item, poster_url=None):
    genres = [g for g in (item.get("genres") or []) if isinstance(g, str)]
    return {
        "_id": item["slug"],
        "title": clean(item.get("title")),
        "original_title": clean(item.get("original_title")),
        "poster_url": clean(item.get("poster_url")) or clean(poster_url),
        "duration_minutes": item.get("runtime_minutes") or None,  # 0 means unknown
        "genre": ", ".join(genres) or None,
    }


def get_movies(cinema_ids, date_from, date_to):
    """Movie catalog (with genres and posters) for the given cinemas and date range."""
    movies = {}
    for chunk in chunks(cinema_ids, CHUNK_SIZE):
        page = 1
        while True:
            params = {
                "theaters": ",".join(chunk),
                "date": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "page": page,
                "page_size": 100,
                "facets": "none",
            }
            try:
                data = get_json("/movies", params)
            except (requests.RequestException, RuntimeError) as error:
                print(f"    could not load movie page {page}: {error}")
                break
            for item in data.get("items", []):
                if item.get("slug"):
                    movies[item["slug"]] = clean_movie(item)
            if page * data.get("page_size", 100) >= data.get("total", 0):
                break
            page += 1
    return movies


# ---------------------------------------------------------------- showtimes

def get_showtimes(cinema_ids, dates):
    """Upcoming, bookable showtimes for every cinema and date.

    The API also returns showtimes that already started earlier in the day and has no
    "sold out / closed" flag, so we keep only showtimes that:
      - start at least CLOSE_MARGIN_MINUTES from now (booking still open),
      - start within WINDOW_DAYS from now,
      - have a booking link.

    Returns (showtimes, movies_seen): movies_seen holds basic info for each movie
    found in the showtimes, used when a movie is missing from the catalog.
    """
    now = datetime.now(PARIS_TZ)
    earliest = now + timedelta(minutes=CLOSE_MARGIN_MINUTES)
    latest = now + timedelta(days=WINDOW_DAYS)
    showtimes = {}
    movies_seen = {}
    for day in dates:
        before = len(showtimes)
        skipped = 0
        for chunk in chunks(cinema_ids, CHUNK_SIZE):
            try:
                data = get_json("/timeline", {"date": day.isoformat(), "theaters": ",".join(chunk)})
            except (requests.RequestException, RuntimeError) as error:
                print(f"    could not load {day}: {error}")
                continue
            for theater in data.get("theaters", []):
                for show in theater.get("showtimes", []):
                    movie = show.get("movie") or {}
                    start = to_paris(show.get("start_time"))
                    if not show.get("id") or not movie.get("slug") or start is None:
                        continue  # skip incomplete entries
                    if start < earliest or start > latest or not clean(show.get("booking_url")):
                        skipped += 1  # already started, closing soon, too far ahead or not bookable
                        continue
                    showtimes[show["id"]] = {
                        "_id": show["id"],
                        "cinema_id": theater["id"],
                        "cinema_name": clean(theater.get("name")),
                        "movie_id": movie["slug"],
                        "movie_title": clean(movie.get("title")),
                        "date": start.strftime("%Y-%m-%d"),
                        "time": start.strftime("%H:%M"),
                        "starts_at": start,
                        "language": clean(show.get("language")),
                        "format": clean(show.get("format")),
                        "room": clean(show.get("room")),
                        "booking_url": clean(show.get("booking_url")),
                    }
                    if movie["slug"] not in movies_seen:
                        movies_seen[movie["slug"]] = clean_movie(movie, show.get("poster_url"))
        print(f"    {day}: {len(showtimes) - before} upcoming showtimes ({skipped} past/closed skipped)")
    return list(showtimes.values()), movies_seen


def merge_movies(movies_seen, catalog):
    """Keep only movies that have showtimes; prefer catalog data, fill gaps from showtimes."""
    movies = []
    for slug, basic in movies_seen.items():
        full = catalog.get(slug, {})
        movies.append({key: full.get(key) or basic.get(key) for key in basic})
    return movies
