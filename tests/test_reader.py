import sqlite3

import pytest

from fovea.catalog import CatalogError, CatalogErrorCode, CatalogDiscovery
from fovea.catalog.reader import open_read_only_database


def test_catalog_connection_is_read_only(catalog_fixture):
    connection = open_read_only_database(catalog_fixture.database_path)
    try:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute(
                "INSERT INTO Settings (keyword, value) VALUES ('unsafe', 'write')"
            )
    finally:
        connection.close()


def test_connection_details_read_supported_fixture(catalog_fixture):
    details = CatalogDiscovery(catalog_fixture.config).connection_details()

    assert details.status == "readable"
    assert details.schema == "digikam-sqlite-v1"
    assert details.database_version == "fixture-1"
    assert details.album_root_count == 1
    assert details.album_count == 4
    assert details.photo_count == 7


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("AlbumRoots", "id"),
        ("Albums", "albumRoot"),
        ("Albums", "relativePath"),
        ("Images", "uniqueHash"),
    ],
)
def test_missing_required_schema_field_fails(catalog_fixture, table, column):
    with sqlite3.connect(catalog_fixture.database_path) as connection:
        columns = [
            row[1]
            for row in connection.execute(f'PRAGMA table_info("{table}")').fetchall()
            if row[1] != column
        ]
        definitions = ", ".join(f'"{name}" TEXT' for name in columns)
        connection.execute(f'CREATE TABLE replacement ({definitions})')
        connection.execute(f'DROP TABLE "{table}"')
        connection.execute(f'ALTER TABLE replacement RENAME TO "{table}"')

    with pytest.raises(CatalogError) as error:
        CatalogDiscovery(catalog_fixture.config).connection_details()

    assert error.value.code is CatalogErrorCode.UNSUPPORTED_SCHEMA
    assert str(catalog_fixture.database_path) not in str(error.value)


def test_not_sqlite_file_is_rejected(tmp_path):
    database_path = tmp_path / "digikam4.db"
    database_path.write_text("not sqlite")

    with pytest.raises(CatalogError) as error:
        CatalogDiscovery.from_connection_path(database_path)

    assert error.value.code is CatalogErrorCode.NOT_SQLITE
