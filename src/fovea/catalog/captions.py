import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

from fovea.catalog.reader import catalog_connection

COMMENT_COLUMNS = {"id", "imageid", "type", "language", "author", "date", "comment"}


def validate_caption_schema(connection: sqlite3.Connection) -> None:
    columns = {row[1] for row in connection.execute("PRAGMA table_info(ImageComments)")}
    if not COMMENT_COLUMNS.issubset(columns):
        raise ValueError(
            "The catalog has no supported ImageComments table. "
            "Open and upgrade an isolated copy in digiKam first."
        )


def has_caption(connection: sqlite3.Connection, image_id: int) -> bool:
    rows = connection.execute(
        "SELECT comment FROM ImageComments WHERE imageid = ? AND type = 1", (image_id,)
    )
    return any(str(row[0] or "").strip() for row in rows)


def write_empty_caption(
    database_path: Path,
    *,
    image_id: int,
    fingerprint: str,
    caption: str,
    provider: str = "",
    tags: Sequence[str] = (),
    album_id: Optional[int] = None,
    overwrite_existing: bool = False,
) -> bool:
    if not caption.strip():
        raise ValueError("Florence returned an empty caption.")
    uri = database_path.resolve().as_uri() + "?mode=rw"
    connection = sqlite3.connect(uri, uri=True, timeout=3)
    try:
        validate_caption_schema(connection)
        connection.execute("BEGIN IMMEDIATE")
        source = connection.execute(
            "SELECT uniqueHash, album FROM Images WHERE id = ? AND status = 1 AND category = 1",
            (image_id,),
        ).fetchone()
        if source is None or source[0] != fingerprint or (
            album_id is not None and source[1] != album_id
        ):
            raise ValueError("A photo changed in the catalog during analysis. Run again.")
        if not overwrite_existing and has_caption(connection, image_id):
            return False
        if tags or overwrite_existing:
            _assign_provider_tags(
                connection, image_id, provider, tags, replace_existing=overwrite_existing,
            )
        default = connection.execute(
            "SELECT id FROM ImageComments "
            "WHERE imageid = ? AND type = 1 AND language = 'x-default' "
            "ORDER BY id LIMIT 1",
            (image_id,),
        ).fetchone()
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
        if default is not None:
            connection.execute(
                "UPDATE ImageComments SET comment = ?, date = ? "
                "WHERE imageid = ? AND type = 1 AND language = 'x-default'",
                (caption, timestamp, image_id),
            )
        else:
            connection.execute(
                "INSERT INTO ImageComments (imageid, type, language, author, date, comment) "
                "VALUES (?, 1, 'x-default', '', ?, ?)",
                (image_id, timestamp, caption),
            )
        connection.commit()
        return True
    finally:
        connection.close()


def _assign_provider_tags(
    connection: sqlite3.Connection, image_id: int, provider: str, tags: Sequence[str],
    *, replace_existing: bool = False,
) -> None:
    def valid_segment(value):
        return (
            isinstance(value, str) and bool(value.strip())
            and value.strip() not in {".", ".."} and "/" not in value and "\\" not in value
        )

    if not valid_segment(provider) or isinstance(tags, str):
        raise ValueError("Provider tag names must use a provider and a list of tag segments.")
    if any(not valid_segment(tag) for tag in tags):
        raise ValueError("Provider tags must be non-empty single hierarchy segments.")
    validate_tag_schema(connection)
    namespace = "florence" if provider.strip() == "florence-2" else provider.strip()
    if replace_existing:
        legacy_namespace = "florence-2" if namespace == "florence" else namespace
        parents = connection.execute(
            "SELECT id FROM Tags WHERE pid = 0 AND name IN (?, ?)",
            (namespace, legacy_namespace),
        ).fetchall()
        for (parent_id,) in parents:
            connection.execute(
                "DELETE FROM ImageTags WHERE imageid = ? AND "
                "(tagid = ? OR tagid IN (SELECT id FROM TagsTree WHERE pid = ?))",
                (image_id, parent_id, parent_id),
            )
    for name in dict.fromkeys(tag.strip() for tag in tags):
        assign_tag_path(connection, image_id, (namespace, name))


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
