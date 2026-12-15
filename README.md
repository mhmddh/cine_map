# CineMap Paris

**Live map: https://mhmddh.github.io/cine_map/** (updated every day by GitHub Actions)

A map of cinema showtimes for Paris & Île-de-France, built from the MesSéances API.

Gets the cinemas, movies and upcoming showtimes (from now to 7 days ahead) for Paris and Île-de-France from the public MesSéances JSON API (https://messeances.fr/api/v1). Showtimes that already started, start in less than 15 minutes, or have no booking link are skipped. It saves them to:

- MongoDB, in the collections `cinemas`, `movies` and `showtimes`. It upserts with stable IDs and never deletes.
- `output/paris_cinema_data.xlsx`, with three sheets and clickable booking links.
- `output/paris_cinema_map.html`, a map of the cinemas. Open it in a browser (it needs internet for the map tiles). Click a circle to see its movies and showtimes, and filter by movie, date, time and language in the sidebar.

This folder is a standalone project. It has its own `pyproject.toml`, `uv.lock`, `requirements.txt` and `.venv`.

## Setup

1. Copy `.env.example` to `.env` and fill in your MongoDB connection string. `.env` is never committed.
2. Install the packages with **one** of these:

   ```
   uv sync                                  # with uv: creates .venv from uv.lock
   ```
   ```
   python -m venv .venv                     # without uv (Python 3.11+)
   .venv\Scripts\pip install -r requirements.txt
   ```

## Run

```
uv run main.py                 # with uv
.venv\Scripts\python main.py   # without uv
```

## Run with Docker (nothing else to install)

The steps are in `Docker_Step_by_Step.html`. In short:

```
docker compose up -d            # starts mongo, then runs the scraper once (about 1 minute)
docker compose logs scraper     # shows what it did
docker compose down             # stops it; the data stays
```

Docker uses its own MongoDB container, not a cloud database, so you do not need a `.env` file. To see the data, connect MongoDB Compass to `mongodb://localhost:27018` and open `cinema_database`. The Excel file and the map are written to `output/` in this folder.

## Files

| File | Role |
|---|---|
| `main.py` | Runs the 6 steps and prints a summary |
| `scraper.py` | Calls the API politely (about 1 request per second) and cleans the data |
| `mongodb.py` | Upserts the data into MongoDB |
| `excel_export.py` | Writes and formats the Excel file |
| `map_export.py` | Writes the map page (Leaflet + Esri gray map, one circle per cinema) |
| `compose.yaml` | Docker: a `mongo` container and a `scraper` container |
| `Docker_Step_by_Step.html` | Step-by-step guide to run it with Docker |
