import hashlib
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import pytest

from fovea.catalog import CatalogConfig, FolderScope


@dataclass(frozen=True)
class CatalogFixture:
    database_path: Path
    album_root: Path
    config: CatalogConfig
    original_files: tuple


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def catalog_fixture(tmp_path):
    root = tmp_path / "catalog"
    trips = root / "Trips"
    day = trips / "Day"
    other = root / "Other"
    day.mkdir(parents=True)
    other.mkdir()

    files = {
        "jpg": trips / "morning.jpg",
        "raw": day / "portrait.raw",
        "video": trips / "clip.mp4",
        "unindexed": trips / "unindexed.jpg",
        "outside": tmp_path / "outside.jpg",
        "other": other / "other.jpg",
    }
    for name, path in files.items():
        path.write_bytes(f"fixture-{name}".encode())
    (day / "directory.jpg").mkdir()
    (trips / "linked.jpg").symlink_to(files["outside"])

    database_path = tmp_path / "digikam4.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE AlbumRoots (
                id INTEGER PRIMARY KEY,
                label TEXT,
                status INTEGER,
                type INTEGER,
                identifier TEXT,
                specificPath TEXT
            );
            CREATE TABLE Albums (
                id INTEGER PRIMARY KEY,
                albumRoot INTEGER NOT NULL,
                relativePath TEXT NOT NULL,
                date TEXT,
                caption TEXT,
                collection TEXT,
                icon INTEGER
            );
            CREATE TABLE Images (
                id INTEGER PRIMARY KEY,
                album INTEGER NOT NULL,
                name TEXT NOT NULL,
                status INTEGER NOT NULL,
                category INTEGER NOT NULL,
                modificationDate TEXT,
                fileSize INTEGER,
                uniqueHash TEXT
            );
            CREATE TABLE Settings (keyword TEXT, value TEXT);
            INSERT INTO AlbumRoots
                (id, label, status, type, identifier, specificPath)
            VALUES (1, 'Fixture', 0, 0, 'fixture-volume', '/');
            INSERT INTO Albums (id, albumRoot, relativePath) VALUES
                (1, 1, '/'),
                (2, 1, '/Trips'),
                (3, 1, '/Trips/Day'),
                (4, 1, '/Other');
            INSERT INTO Images
                (id, album, name, status, category, fileSize, uniqueHash)
            VALUES
                (10, 2, 'morning.jpg', 1, 1, 12, 'hash-morning'),
                (11, 3, 'portrait.raw', 1, 1, 13, 'hash-portrait'),
                (12, 3, 'missing.jpg', 1, 1, 14, 'hash-missing'),
                (13, 2, 'clip.mp4', 1, 2, 10, 'hash-video'),
                (14, 2, '../../outside.jpg', 1, 1, 12, 'hash-escape'),
                (15, 3, 'directory.jpg', 1, 1, 0, 'hash-directory'),
                (16, 4, 'other.jpg', 1, 1, 11, 'hash-other'),
                (17, 2, 'gone.jpg', 0, 1, 9, 'hash-deleted'),
                (18, 2, 'linked.jpg', 1, 1, 12, 'hash-linked');
            INSERT INTO Settings (keyword, value) VALUES ('DBVersion', 'fixture-1');
            """
        )

    config = CatalogConfig(
        database_path=database_path,
        album_root_paths=MappingProxyType({1: root}),
        selected_folders=(FolderScope(album_root=1, relative_path="/Trips"),),
    )
    return CatalogFixture(
        database_path=database_path,
        album_root=trips,
        config=config,
        original_files=tuple(path for path in files.values() if path.is_file()),
    )


@pytest.fixture
def caption_catalog(catalog_fixture):
    from urllib.parse import urlencode

    root = catalog_fixture.config.album_root_paths[1]
    with sqlite3.connect(catalog_fixture.database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE ImageComments (
                id INTEGER PRIMARY KEY, imageid INTEGER, type INTEGER,
                language TEXT, author TEXT, date DATETIME, comment TEXT,
                UNIQUE(imageid, type, language, author)
            );
            INSERT INTO ImageComments (imageid, type, language, author, comment)
                VALUES (10, 1, 'en', 'Human', 'Keep my caption');
            INSERT INTO ImageComments (imageid, type, language, author, comment)
                VALUES (11, 3, 'x-default', '', 'Keep my title');
            INSERT INTO ImageComments (imageid, type, language, author, comment)
                VALUES (16, 1, 'x-default', '', '');
            CREATE TABLE Tags (
                id INTEGER PRIMARY KEY, pid INTEGER, name TEXT NOT NULL, UNIQUE(name, pid)
            );
            CREATE TABLE ImageTags (imageid INTEGER, tagid INTEGER, UNIQUE(imageid, tagid));
            CREATE TABLE TagsTree (id INTEGER, pid INTEGER, UNIQUE(id, pid));
            CREATE TRIGGER insert_tagstree AFTER INSERT ON Tags BEGIN
                INSERT INTO TagsTree SELECT NEW.id, NEW.pid
                    UNION SELECT NEW.id, pid FROM TagsTree WHERE id = NEW.pid;
            END;
            INSERT INTO Tags (id, pid, name) VALUES (1, 0, 'Manual');
            INSERT INTO Tags (id, pid, name) VALUES (2, 1, 'car');
            INSERT INTO ImageTags VALUES (16, 2);
            """
        )
        connection.execute(
            "UPDATE AlbumRoots SET identifier = ?, specificPath = '/'",
            ("volumeid:?" + urlencode({"path": str(root)}),),
        )
    return catalog_fixture


@pytest.fixture
def enabled_caption_configuration(tmp_path):
    from fovea.models import AnalysisCapability
    from fovea.models.settings import ProviderSettings

    settings = ProviderSettings(tmp_path / "providers.json")
    settings.set_enabled(AnalysisCapability.CAPTION, True)
    return settings.enabled_configuration()
