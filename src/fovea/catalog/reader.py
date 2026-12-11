import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Mapping, Tuple

from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.catalog.models import CatalogConnection

SCHEMA_NAME = "digikam-sqlite-v1"
REQUIRED_SCHEMA: Mapping[str, Tuple[str, ...]] = {
    "AlbumRoots": ("id",),
    "Albums": ("id", "albumRoot", "relativePath"),
    "Images": (
        "id",
        "album",
        "name",
        "status",
        "category",
        "uniqueHash",
    ),
}


def open_read_only_database(database_path: Path, timeout: float = 3.0) -> sqlite3.Connection:
    """Open a SQLite catalog without creating or modifying database files."""
    path = Path(database_path)
    if not path.exists():
        raise CatalogError(
            CatalogErrorCode.NOT_FOUND,
            "The catalog database was not found.",
            "Choose an existing digiKam database file.",
        )
    if not path.is_file():
        raise CatalogError(
            CatalogErrorCode.NOT_READABLE,
            "The catalog database is not a regular file.",
            "Choose the digiKam SQLite database file.",
        )
    if not os.access(str(path), os.R_OK):
        raise CatalogError(
            CatalogErrorCode.NOT_READABLE,
            "The catalog database is not readable.",
            "Grant Fovea read access to the database and try again.",
        )

    uri = path.resolve().as_uri() + "?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, timeout=timeout)
        connection.row_factory = sqlite3.Row
        if hasattr(connection, "enable_load_extension"):
            connection.enable_load_extension(False)
        connection.execute("PRAGMA query_only=ON")
        connection.execute("SELECT 1")
        return connection
    except sqlite3.Error as error:
        raise _connection_error(error) from error


@contextmanager
def catalog_connection(database_path: Path, timeout: float = 3.0) -> Iterator[sqlite3.Connection]:
    connection = open_read_only_database(database_path, timeout)
    try:
        yield connection
    finally:
        connection.close()


class CatalogReader:
    def __init__(self, database_path: Path, timeout: float = 3.0) -> None:
        self.database_path = Path(database_path)
        self.timeout = timeout

    def connection_details(self) -> CatalogConnection:
        with catalog_connection(self.database_path, self.timeout) as connection:
            try:
                database_version = self.validate_schema(connection)
                counts = connection.execute(
                    """
                    SELECT
                        (SELECT COUNT(*) FROM AlbumRoots) AS album_roots,
                        (SELECT COUNT(*) FROM Albums) AS albums,
                        (SELECT COUNT(*) FROM Images
                         WHERE category = ? AND status = ?) AS photos
                    """,
                    (1, 1),
                ).fetchone()
            except sqlite3.Error as error:
                raise _connection_error(error) from error

        return CatalogConnection(
            status="readable",
            schema=SCHEMA_NAME,
            database_version=database_version,
            sqlite_version=sqlite3.sqlite_version,
            album_root_count=counts["album_roots"],
            album_count=counts["albums"],
            photo_count=counts["photos"],
        )

    @staticmethod
    def validate_schema(connection: sqlite3.Connection) -> str:
        missing = []
        for table, required_columns in REQUIRED_SCHEMA.items():
            rows = connection.execute(
                f"PRAGMA table_info(\"{table}\")"  # table names are constants from REQUIRED_SCHEMA
            ).fetchall()
            columns = {row["name"] for row in rows}
            if not rows:
                missing.append(table)
                continue
            missing.extend(
                f"{table}.{column}"
                for column in required_columns
                if column not in columns
            )

        if missing:
            raise CatalogError(
                CatalogErrorCode.UNSUPPORTED_SCHEMA,
                "This database does not match the supported digiKam catalog schema.",
                "Choose a digiKam SQLite catalog containing "
                "AlbumRoots, Albums, and Images, then try again.",
            )

        settings = connection.execute('PRAGMA table_info("Settings")').fetchall()
        setting_columns = {row["name"] for row in settings}
        if {"keyword", "value"}.issubset(setting_columns):
            row = connection.execute(
                "SELECT value FROM Settings WHERE keyword = ? LIMIT 1",
                ("DBVersion",),
            ).fetchone()
            if row and row["value"]:
                return str(row["value"])
        return "unknown"


def _connection_error(error: sqlite3.Error) -> CatalogError:
    detail = str(error).lower()
    if "locked" in detail or "busy" in detail:
        return CatalogError(
            CatalogErrorCode.CATALOG_LOCKED,
            "The catalog is temporarily busy.",
            "Close digiKam or retry after its catalog operation finishes.",
        )
    if "file is not a database" in detail or "malformed" in detail:
        return CatalogError(
            CatalogErrorCode.NOT_SQLITE,
            "The selected file is not a readable SQLite catalog.",
            "Choose the digiKam database file, usually named digikam4.db.",
        )
    if "unable to open database file" in detail:
        return CatalogError(
            CatalogErrorCode.NOT_READABLE,
            "The catalog database could not be opened.",
            "Check that the file is readable and its parent folders are accessible.",
        )
    return CatalogError(
        CatalogErrorCode.CONNECTION_FAILED,
        "Fovea could not read the catalog.",
        "Check the database file and local permissions, then try again.",
    )
