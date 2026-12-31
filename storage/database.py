from __future__ import annotations

import csv
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from config.settings import DB_PATH


AIRPORTS_CSV = (
    Path(__file__).resolve().parent.parent / "data" / "airports.csv"
)

AIRPORT_COLUMNS = (
    "iata",
    "name",
    "city",
    "country_code",
    "latitude",
    "longitude",
    "timezone",
)


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")

    return conn


def init_db(
    conn: sqlite3.Connection,
    airports_csv: Path | None = AIRPORTS_CSV,
) -> None:
    schema_path = Path(__file__).with_name("schema.sql")
    schema_sql = schema_path.read_text(encoding="utf-8-sig")

    conn.executescript(schema_sql)

    conn.execute(
        """
        INSERT INTO app_meta (key, value)
        VALUES ('schema_version', '1')
        ON CONFLICT(key) DO UPDATE SET value = '1'
        """
    )

    if airports_csv is not None:
        load_airports_table(conn, airports_csv)

    conn.commit()


def load_airports_table(
    conn: sqlite3.Connection,
    csv_path: Path,
) -> None:
    """Load airport records once from the airports CSV."""

    already_loaded = conn.execute(
        "SELECT COUNT(*) FROM airports"
    ).fetchone()[0]

    if already_loaded or not Path(csv_path).exists():
        return

    with open(csv_path, encoding="utf-8-sig", newline="") as file:
        rows = [
            tuple(row[column] for column in AIRPORT_COLUMNS)
            for row in csv.DictReader(file)
        ]

    conn.executemany(
        f"INSERT OR IGNORE INTO airports ({', '.join(AIRPORT_COLUMNS)}) "
        f"VALUES ({', '.join('?' for _ in AIRPORT_COLUMNS)})",
        rows,
    )


def cleanup(
    conn: sqlite3.Connection,
    retention_days: int,
    now: datetime
) -> int:
    cutoff = (now - timedelta(days=retention_days)).isoformat()
    current_time = now.isoformat()

    cursor = conn.execute(
        "DELETE FROM trips WHERE created_at < ?",
        (cutoff,)
    )
    deleted_trips = cursor.rowcount

    conn.execute(
        "DELETE FROM api_cache WHERE expires_at < ?",
        (current_time,)
    )

    conn.commit()
    return deleted_trips
