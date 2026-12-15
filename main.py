"""MesSéances scraper: cinemas, movies and showtimes for Paris & Île-de-France.

Run:  python main.py
Saves to MongoDB Atlas (if MONGODB_URI is set in .env), to output/paris_cinema_data.xlsx
and writes the map page output/paris_cinema_map.html (open it in a browser).
"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

import scraper
from excel_export import export_excel
from map_export import export_map
from mongodb import save_all

DAYS = scraper.WINDOW_DAYS + 1  # calendar days to ask for: today .. today + 7 (cut at now + 7 days)
HERE = Path(__file__).parent
OUTPUT_FILE = HERE / "output" / "paris_cinema_data.xlsx"
MAP_FILE = HERE / "output" / "paris_cinema_map.html"


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # show accents correctly in the Windows console
    load_dotenv(HERE / ".env")

    now = datetime.now(scraper.PARIS_TZ)
    dates = [now.date() + timedelta(days=i) for i in range(DAYS)]
    end = now + timedelta(days=scraper.WINDOW_DAYS)
    print("MesSéances scraper - Paris & Île-de-France")
    print(f"Upcoming showtimes from {now:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} (past and closed ones skipped)\n")

    print("1/6 Cinemas")
    cinemas = scraper.get_cinemas()
    cinema_ids = [c["_id"] for c in cinemas]
    print(f"    {len(cinemas)} cinemas found")

    print("2/6 Movies")
    catalog = scraper.get_movies(cinema_ids, dates[0], dates[-1])
    print(f"    {len(catalog)} movies in the catalog")

    print("3/6 Showtimes")
    showtimes, movies_seen = scraper.get_showtimes(cinema_ids, dates)
    movies = scraper.merge_movies(movies_seen, catalog)

    if not cinemas or not showtimes:
        print("\nNo data retrieved: nothing saved, existing database and Excel file left untouched.")
        return 1

    # minimal validation: every showtime must point to a known cinema and movie
    movie_ids = {m["_id"] for m in movies}
    unlinked = [s for s in showtimes if s["cinema_id"] not in cinema_ids or s["movie_id"] not in movie_ids]
    print(f"    {len(showtimes)} upcoming showtimes, {len(movies)} movies, {len(unlinked)} unlinked showtimes")

    print("4/6 MongoDB")
    db_stats = save_all(cinemas, movies, showtimes)

    print("5/6 Excel")
    try:
        export_excel(cinemas, movies, showtimes, OUTPUT_FILE)
        print(f"    saved {OUTPUT_FILE}")
    except PermissionError:
        print(f"    cannot write {OUTPUT_FILE}: close it in Excel and run again")

    print("6/6 Map")
    placed = export_map(cinemas, movies, showtimes, MAP_FILE)
    print(f"    saved {MAP_FILE} ({placed} cinemas on the map, {len(cinemas) - placed} without a location)")

    active = len({s["cinema_id"] for s in showtimes})
    print("\nSummary")
    print(f"  Cinemas:   {len(cinemas)} ({active} with showtimes)")
    print(f"  Movies:    {len(movies)}")
    print(f"  Showtimes: {len(showtimes)}")
    if db_stats:
        for name, (inserted, updated) in db_stats.items():
            print(f"  MongoDB {name}: {inserted} inserted, {updated} updated")
    else:
        print("  MongoDB:   skipped")
    print(f"  Excel:     {OUTPUT_FILE}")
    print(f"  Map:       {MAP_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
