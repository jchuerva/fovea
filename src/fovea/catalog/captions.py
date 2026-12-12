import sqlite3
import time
from pathlib import Path
from typing import Sequence

from fovea.catalog.reader import catalog_connection

COMMENT_COLUMNS = {"id", "imageid", "type", "language", "author", "date", "comment"}


def validate_caption_schema(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(ImageComments)")}
    if not COMMENT_COLUMNS.issubset(columns):
        raise ValueError(
            "The catalog has no supported ImageComments table. "
            "Open and upgrade an isolated copy in digiKam first."
        )


def assign_florence_tags(
    connection: sqlite3.Connection, image_id: int, tags: Sequence[str],
    *, replace_existing: bool,
) -> None:
    if replace_existing:
        parents = connection.execute(
            "SELECT id FROM Tags WHERE pid = 0 AND name IN ('florence', 'florence-2')",
        ).fetchall()
        for (parent_id,) in parents:
            connection.execute(
                "DELETE FROM ImageTags WHERE imageid = ? AND "
                "(tagid = ? OR tagid IN (SELECT id FROM TagsTree WHERE pid = ?))",
                (image_id, parent_id, parent_id),
            )
    for name in dict.fromkeys(tag.strip() for tag in tags):
        assign_tag_path(connection, image_id, ("florence", name))


def validate_tag_schema(connection: sqlite3.Connection) -> None:
    for table, required in (
        ("Tags", {"id", "pid", "name"}),
        ("ImageTags", {"imageid", "tagid"}),
        ("TagsTree", {"id", "pid"}),
    ):
        columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
        if not required.issubset(columns):
            raise ValueError("The catalog does not support native hierarchical tag writes.")
    if connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='trigger' AND name='insert_tagstree'"
    ).fetchone() is None:
        raise ValueError("The catalog has no supported tag hierarchy trigger.")


def assign_tag_path(
    connection: sqlite3.Connection, image_id: int, segments: Sequence[str],
) -> None:
    parent = 0
    for name in segments:
        row = connection.execute(
            "SELECT id FROM Tags WHERE pid = ? AND name = ?", (parent, name),
        ).fetchone()
        if row is not None:
            parent = row[0]
        else:
            cursor = connection.execute(
                "INSERT INTO Tags (pid, name) VALUES (?, ?)", (parent, name),
            )
            parent = cursor.lastrowid
    if connection.execute(
        "SELECT 1 FROM ImageTags WHERE imageid=? AND tagid=?", (image_id, parent),
    ).fetchone() is None:
        connection.execute(
            "INSERT INTO ImageTags (imageid, tagid) VALUES (?, ?)", (image_id, parent),
        )


def backup_catalog(database_path: Path, backup_path: Path) -> None:
    with catalog_connection(database_path) as source:
        if source.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("The catalog failed its integrity check. No captions were written.")
        started = time.monotonic()

        def check_timeout(status, remaining, total):
            if time.monotonic() - started > 30:
                raise TimeoutError("The catalog backup timed out.")

        destination = sqlite3.connect(backup_path)
        try:
            source.backup(destination, pages=256, progress=check_timeout)
            if destination.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("The catalog backup failed its integrity check.")
        finally:
            destination.close()
