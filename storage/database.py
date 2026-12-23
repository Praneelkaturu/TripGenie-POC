import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from config.settings import DB_PATH


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")

    return conn


def init_db(conn: sqlite3.Connection) -> None:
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
    conn.commit()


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
