"""Save cinemas, movies and showtimes to an existing MongoDB Atlas cluster.

Every record has a stable _id, and we only use upserts: re-running the scraper
updates existing documents and never creates duplicates. Nothing is ever deleted.
"""
import os
import re
from datetime import datetime, timezone

from pymongo import MongoClient, UpdateOne
from pymongo.errors import PyMongoError


def safe_error(error):
    """Error text without any 'user:password@' part of a connection string."""
    return re.sub(r"//[^@/\s]+@", "//***@", str(error))[:300]


def connect():
    """Return the database, or None if MONGODB_URI is not configured. Never prints the URI."""
    uri = os.getenv("MONGODB_URI", "").strip()
    db_name = os.getenv("MONGODB_DATABASE", "").strip() or "cinema_database"
    if not uri.startswith(("mongodb://", "mongodb+srv://")):
        print("    MONGODB_URI is missing or still a placeholder in .env, skipping MongoDB.")
        return None
    client = MongoClient(uri, serverSelectionTimeoutMS=10000)
    client.admin.command("ping")  # fail fast if the cluster is unreachable
    return client[db_name]


def upsert(collection, records, run_time):
    """Insert new records, update existing ones. Returns (inserted, updated)."""
    if not records:
        return 0, 0
    operations = [
        UpdateOne(
            {"_id": record["_id"]},
            {
                "$set": {**{k: v for k, v in record.items() if k != "_id"}, "last_scraped_at": run_time},
                "$setOnInsert": {"first_scraped_at": run_time},
            },
            upsert=True,
        )
        for record in records
    ]
    result = collection.bulk_write(operations, ordered=False)
    return result.upserted_count, result.matched_count


def save_all(cinemas, movies, showtimes):
    """Save the three collections. Returns {collection: (inserted, updated)} or None if skipped/failed."""
    try:
        db = connect()
        if db is None:
            return None
        run_time = datetime.now(timezone.utc)
        stats = {}
        for name, records in [("cinemas", cinemas), ("movies", movies), ("showtimes", showtimes)]:
            stats[name] = upsert(db[name], records, run_time)
            print(f"    {name}: {stats[name][0]} inserted, {stats[name][1]} updated")
        return stats
    except PyMongoError as error:
        print(f"    MongoDB error ({type(error).__name__}): {safe_error(error)}")
        print("    Existing records were not touched.")
        return None
