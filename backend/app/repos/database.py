import os
import sqlite3
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DatabaseConnection = sqlite3.Connection
_BACKEND_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_DATABASE_PATH = _BACKEND_ROOT / ".db" / "data.db"
_BUSY_TIMEOUT_MILLISECONDS = 15000
_MIGRATIONS_DIRECTORY = Path(__file__).resolve().parent / "migrations"

# Bootstrap DDL for the migration registry (P2 C1 / E-01). It lives in code
# rather than a `.sql` file because it must exist before we can decide which
# migration files are still pending. `filename` is the migration file's base
# name (e.g. `000_schema.sql`) and doubles as the primary key, so a filename can
# be recorded at most once; `applied_at` is an ISO 8601 UTC timestamp.
_SCHEMA_MIGRATIONS_DDL = (
    "CREATE TABLE IF NOT EXISTS schema_migrations ("
    "filename TEXT PRIMARY KEY, "
    "applied_at TEXT NOT NULL"
    ")"
)


class UniqueConstraintViolationError(Exception):
    pass


def get_database_path() -> Path:
    configured_path = os.environ.get("SEATVERSE_DATABASE_PATH")
    if not configured_path:
        return _DEFAULT_DATABASE_PATH
    path = Path(configured_path).expanduser()
    if path.is_absolute():
        return path
    return _BACKEND_ROOT / path


def get_connection() -> DatabaseConnection:
    database_path = get_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(
        database_path,
        check_same_thread=False,
    )
    connection.isolation_level = None
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute(f"PRAGMA busy_timeout = {_BUSY_TIMEOUT_MILLISECONDS}")
    return connection


def fetch_one_row(
    connection: DatabaseConnection, sql: str, parameters: Sequence[object] = ()
) -> sqlite3.Row | None:
    cursor = connection.execute(sql, parameters)
    raw_row: object = cursor.fetchone()
    if raw_row is None:
        return None
    if not isinstance(raw_row, sqlite3.Row):
        raise TypeError("Row factory is not configured to sqlite3.Row")
    return raw_row


def fetch_all_rows(
    connection: DatabaseConnection, sql: str, parameters: Sequence[object] = ()
) -> list[sqlite3.Row]:
    cursor = connection.execute(sql, parameters)
    raw_rows: list[object] = cursor.fetchall()
    result: list[sqlite3.Row] = []
    for raw_row in raw_rows:
        if not isinstance(raw_row, sqlite3.Row):
            raise TypeError("Row factory is not configured to sqlite3.Row")
        result.append(raw_row)
    return result


def execute_update(
    connection: DatabaseConnection, sql: str, parameters: Sequence[object] = ()
) -> int:
    """Execute a write statement and return the number of affected rows,
    so the core layer can tell whether a conditional update matched."""
    cursor = connection.execute(sql, parameters)
    return cursor.rowcount


def read_text(row: sqlite3.Row, column: str) -> str:
    value: object = row[column]
    if not isinstance(value, str):
        raise TypeError(f"Column {column} is not text")
    return value


def read_integer(row: sqlite3.Row, column: str) -> int:
    value: object = row[column]
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"Column {column} is not an integer")
    return value


def read_real(row: sqlite3.Row, column: str) -> float:
    """Read a REAL column; SQLite may return int for whole values (e.g. 0),
    so normalize the result to float here."""
    value: object = row[column]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"Column {column} is not a real number")
    return float(value)


def read_optional_text(row: sqlite3.Row, column: str) -> str | None:
    value: object = row[column]
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"Column {column} is neither text nor null")
    return value


def read_optional_integer(row: sqlite3.Row, column: str) -> int | None:
    value: object = row[column]
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"Column {column} is neither an integer nor null")
    return value


def ensure_column(
    connection: DatabaseConnection,
    table: str,
    column: str,
    definition: str,
) -> None:
    """Add a column only when it is missing, so startup migrations stay idempotent.

    ``CREATE TABLE IF NOT EXISTS`` never adds columns to a database that was
    created by an older schema, and SQLite has no ``ADD COLUMN IF NOT EXISTS``.
    This helper covers that gap for both fresh and existing databases.
    """
    rows = fetch_all_rows(connection, f"PRAGMA table_info({table})")
    existing_columns = {read_text(row, "name") for row in rows}
    if column not in existing_columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


@contextmanager
def immediate_transaction(
    connection: DatabaseConnection,
) -> Generator[None, None, None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    else:
        connection.execute("COMMIT")


def _applied_migration_filenames(connection: DatabaseConnection) -> set[str]:
    """Base names of migration files already recorded in `schema_migrations`."""
    rows = fetch_all_rows(connection, "SELECT filename FROM schema_migrations")
    return {read_text(row, "filename") for row in rows}


def _record_migration(
    connection: DatabaseConnection, filename: str, applied_at: str
) -> None:
    connection.execute(
        "INSERT INTO schema_migrations (filename, applied_at) VALUES (?, ?)",
        (filename, applied_at),
    )


def run_migrations() -> None:
    connection = get_connection()
    try:
        # Bootstrap the registry first: it must exist before we can tell which
        # migration files are still pending.
        connection.execute(_SCHEMA_MIGRATIONS_DDL)
        applied_filenames = _applied_migration_filenames(connection)
        for migration_path in sorted(_MIGRATIONS_DIRECTORY.glob("*.sql")):
            filename = migration_path.name
            if filename in applied_filenames:
                continue
            connection.executescript(migration_path.read_text(encoding="utf-8"))
            # The connection runs in autocommit mode, so each migration's script
            # and its registry row commit individually (never inside one shared
            # transaction across all migrations). A crash between the two leaves
            # the file unregistered and it is simply re-applied next startup,
            # which the idempotent `CREATE ... IF NOT EXISTS` scripts tolerate.
            _record_migration(
                connection, filename, datetime.now(timezone.utc).isoformat()
            )
        # P2 columns are added here instead of in the CREATE TABLE bodies so
        # databases created by an older schema get upgraded on the next startup.
        ensure_column(connection, "users", "avatar_url", "TEXT NOT NULL DEFAULT ''")
        ensure_column(connection, "events", "cover_url", "TEXT NOT NULL DEFAULT ''")
        ensure_column(connection, "events", "logo_url", "TEXT NOT NULL DEFAULT ''")
    finally:
        connection.close()
