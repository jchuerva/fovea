import re
import sqlite3
import time
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from uuid import uuid4

from fovea.caption import _source_fingerprint
from fovea.catalog.captions import (
    assign_florence_tags, assign_tag_path, backup_catalog, validate_caption_schema,
    validate_tag_schema,
)
from fovea.catalog.discovery import _resolve_source, load_album_photos
from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.catalog.locations import _collection_path, catalog_locations
from fovea.catalog.reader import CatalogReader, catalog_connection
from fovea.config import Policy, Settings
from fovea.run_store import OUTPUTS, Value, catalog_identity, valid_value

MARKERS = {name: ("fovea", "florence", f"{name}_applied") for name in OUTPUTS}
TAG_ROOTS = {"florence", "florence-2"}


class ApplicationConflict(ValueError):
    pass


@dataclass(frozen=True)
class Candidate:
    photo: dict
    before: Dict[str, dict]
    needed: Tuple[str, ...]


def catalog_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def _photo(row: sqlite3.Row) -> dict:
    return {
        "id": row["image_id"], "catalog_hash": row["unique_hash"],
        "album_id": row["album_id"], "collection_id": row["album_root"],
        "album_path": row["album_relative_path"], "file_name": row["name"],
    }


def _chunks(ids: List[int]) -> Iterable[List[int]]:
    for start in range(0, len(ids), 500):
        yield ids[start:start + 500]


def _tag_paths(connection: sqlite3.Connection) -> Dict[int, Tuple[str, ...]]:
    paths: Dict[int, Tuple[str, ...]] = {}
    for tag_id, parent, name, depth in connection.execute("""
        WITH RECURSIVE selected(id, pid, name, depth) AS (
            SELECT id, pid, name, 0 FROM Tags WHERE pid=0
                AND name IN ('fovea', 'florence', 'florence-2')
            UNION ALL
            SELECT t.id, t.pid, t.name, s.depth+1 FROM Tags t JOIN selected s ON t.pid=s.id
                WHERE s.pid != t.id
        )
        SELECT id, pid, name, depth FROM selected ORDER BY depth
    """):
        path = (name,) if depth == 0 else (*paths[parent], name)
        paths[tag_id] = path
    return {tag_id: path for tag_id, path in paths.items()
            if path[0] in TAG_ROOTS or path in MARKERS.values()}


def _snapshots(
    connection: sqlite3.Connection, ids: List[int], policies: Dict[str, Policy],
) -> Dict[int, Dict[str, dict]]:
    result = {}
    for image_id in ids:
        states = {}
        if "caption" in policies:
            states["caption"] = {"marker": False, "rows": []}
            if policies["caption"] is Policy.MISSING:
                states["caption"]["other_caption"] = False
        if "tags" in policies:
            states["tags"] = {"marker": False, "paths": []}
        result[image_id] = states
    if not policies or not ids:
        return result
    paths = _tag_paths(connection)
    for chunk in _chunks(ids):
        arguments = ", ".join("?" for _ in chunk)
        if "caption" in policies:
            for image_id, language, author, date, comment in connection.execute(f"""
                SELECT imageid, language, author, date, comment FROM ImageComments
                WHERE type=1 AND imageid IN ({arguments}) ORDER BY id
            """, chunk):
                state = result[image_id]["caption"]
                if language == "x-default":
                    state["rows"].append([author, date, comment])
                elif "other_caption" in state and str(comment or "").strip():
                    state["other_caption"] = True
        for image_id, tag_id in connection.execute(f"""
            SELECT imageid, tagid FROM ImageTags WHERE imageid IN ({arguments})
        """, chunk):
            path = paths.get(tag_id)
            if path is None:
                continue
            for name, state in result[image_id].items():
                if path == MARKERS[name]:
                    state["marker"] = True
                elif name == "tags" and path[0] in TAG_ROOTS:
                    state["paths"].append(list(path))
    if "tags" in policies:
        for states in result.values():
            states["tags"]["paths"].sort()
    return result


def needs_output(output: str, policy: Policy, before: dict) -> bool:
    if policy is Policy.REPLACE:
        return True
    if policy is Policy.OFF:
        return False
    if output == "tags":
        return not before["marker"]
    return not before["other_caption"] and not any(
        str(comment or "").strip() for _, _, comment in before["rows"]
    )


def select_candidates(settings: Settings) -> List[Candidate]:
    policies = {name: getattr(settings, name) for name in OUTPUTS
                if getattr(settings, name) is not Policy.OFF}
    with catalog_connection(settings.database) as connection:
        connection.execute("BEGIN")
        CatalogReader.validate_schema(connection)
        if "caption" in policies:
            validate_caption_schema(connection)
        if policies:
            validate_tag_schema(connection)
        all_ids = {row[0] for row in connection.execute("SELECT id FROM Albums")}
        albums = settings.album_ids if settings.album_ids is not None else tuple(sorted(all_ids))
        if set(albums) - all_ids:
            raise ValueError("Selected album IDs are not present in this catalog.")
        rows = load_album_photos(connection, albums)
        snapshots = _snapshots(connection, [row["image_id"] for row in rows], policies)
    return [
        Candidate(
            _photo(row), snapshots[row["image_id"]],
            tuple(name for name, policy in policies.items()
                  if needs_output(name, policy, snapshots[row["image_id"]][name])),
        )
        for row in rows
    ]


def source_roots(database: Path, ids: Iterable[int]) -> Dict[int, Path]:
    ids = set(ids)
    if not ids:
        return {}
    locations, _ = catalog_locations(database, root_ids=ids)
    return {root.root_id: root.path for root in locations if root.path is not None}


def resolve_photo(roots: Dict[int, Path], photo: dict) -> Path:
    root = roots.get(photo["collection_id"])
    if root is None:
        raise ApplicationConflict(
            f"Collection {photo['collection_id']} is unavailable. Mount it and retry."
        )
    source = _resolve_source(root.resolve(), photo["album_path"], photo["file_name"])
    if source is None:
        raise ApplicationConflict("Source is unreadable or outside its collection. Check digiKam.")
    return source


def intended_state(
    output: str, policy: Policy, before: dict, value: Value, *, date: Optional[str] = None,
) -> dict:
    if not valid_value(output, value) or not needs_output(output, policy, before):
        raise ApplicationConflict(f"The saved {output} output is invalid or no longer eligible.")
    if output == "caption":
        date = date if date is not None else catalog_now()
        rows = [[author, date, value] for author, _, _ in before["rows"]]
        return {**before, "marker": True, "rows": rows or [["", date, value]]}
    tags = set() if policy is Policy.REPLACE else {tuple(path) for path in before["paths"]}
    tags.update(("florence", label.strip()) for label in value)
    return {"marker": True, "paths": [list(path) for path in sorted(tags)]}


class CatalogApplication:
    def __init__(self, target: dict, backup_directory: Path) -> None:
        self.target = target
        self.database = Path(target["path"])
        self.backup_directory = backup_directory
        self.backed_up = False

    def _check_catalog(self) -> None:
        if catalog_identity(self.database) != self.target:
            raise ApplicationConflict("The saved catalog was replaced or moved.")

    @staticmethod
    def _check_photo(connection: sqlite3.Connection, photo: dict) -> None:
        row = connection.execute("""
            SELECT i.id AS image_id, i.uniqueHash AS unique_hash, i.album AS album_id,
                   i.name, a.albumRoot AS album_root, a.relativePath AS album_relative_path
            FROM Images i JOIN Albums a ON a.id=i.album
            WHERE i.id=? AND i.status=1 AND i.category=1
        """, (photo["id"],)).fetchone()
        if row is None or any(photo.get(key) != value for key, value in _photo(row).items()):
            raise ApplicationConflict("The photo's catalog identity changed. Analyze it again.")

    def _resolve_direct(self, connection: sqlite3.Connection, photo: dict) -> dict:
        """Resolve against the transaction's catalog view, failing closed on unknown roots."""
        if (
            not isinstance(photo, dict) or set(photo) != {"source_path", "source_fingerprint"}
            or not isinstance(photo["source_path"], str)
            or not isinstance(photo["source_fingerprint"], str)
            or not re.fullmatch(r"sha256:[a-f0-9]{64}", photo["source_fingerprint"])
        ):
            raise ApplicationConflict("Invalid direct-input source.")
        source = Path(photo["source_path"])
        try:
            if not source.is_absolute() or str(source.resolve(strict=True)) != photo["source_path"]:
                raise ApplicationConflict("The saved source path is missing or moved.")
            if not source.is_file() or _source_fingerprint(source) != photo["source_fingerprint"]:
                raise ApplicationConflict("Source contents changed. Analyze the photo again.")
        except (OSError, RuntimeError) as error:
            raise ApplicationConflict(
                "Cannot read the saved source. Check it and retry."
            ) from error

        columns = {row["name"] for row in connection.execute("PRAGMA table_info(AlbumRoots)")}
        identifier = "r.identifier" if "identifier" in columns else "NULL"
        specific = "r.specificPath" if "specificPath" in columns else "NULL"
        rows = connection.execute(f"""
            SELECT i.id AS image_id, i.uniqueHash AS unique_hash, i.album AS album_id,
                   i.name, a.albumRoot AS album_root, a.relativePath AS album_relative_path,
                   {identifier} AS identifier, {specific} AS specific_path
            FROM Images i JOIN Albums a ON a.id=i.album
            LEFT JOIN AlbumRoots r ON r.id=a.albumRoot
            WHERE i.status=1 AND i.category=1
        """)
        roots: Dict[int, Path] = {}
        matches = []
        for row in rows:
            root_id = row["album_root"]
            if root_id not in roots:
                root = _collection_path(row["identifier"], row["specific_path"])
                if root is None:
                    raise ApplicationConflict(
                        "A catalog collection is unavailable; cannot prove the source is unique."
                    )
                roots[root_id] = root.resolve()
            candidate = _resolve_source(roots[root_id], row["album_relative_path"], row["name"])
            if candidate == source:
                matches.append(_photo(row))
                if len(matches) > 1:
                    raise ApplicationConflict("Source matches multiple catalog photos.")
        if not matches:
            raise ApplicationConflict("Source is not present in the catalog or was moved.")
        try:
            if (str(source.resolve(strict=True)) != photo["source_path"]
                    or _source_fingerprint(source) != photo["source_fingerprint"]):
                raise ApplicationConflict("Source contents or path changed during catalog lookup.")
        except (OSError, RuntimeError) as error:
            raise ApplicationConflict(
                "Cannot read the saved source. Check it and retry."
            ) from error
        return {**matches[0], **photo}

    def bind_direct(
        self, photo: dict, policies: Dict[str, Policy],
    ) -> Tuple[dict, dict, Tuple[str, ...]]:
        """Capture a binding and snapshots; persist them before preparing or writing.

        The final tuple names outputs eligible under their current policy. An ineligible
        missing-policy output must be skipped, not prepared or written.
        """
        if not policies or any(name not in OUTPUTS or policy not in (Policy.MISSING, Policy.REPLACE)
                               for name, policy in policies.items()):
            raise ValueError("Invalid direct-input output policies.")
        self._check_catalog()
        with catalog_connection(self.database) as connection:
            connection.execute("BEGIN")
            CatalogReader.validate_schema(connection)
            if "caption" in policies:
                validate_caption_schema(connection)
            validate_tag_schema(connection)
            bound_photo = self._resolve_direct(connection, photo)
            before = _snapshots(connection, [bound_photo["id"]], policies)[bound_photo["id"]]
            self._check_catalog()
        return (
            {"catalog": dict(self.target), "photo": bound_photo},
            before,
            tuple(name for name, policy in policies.items()
                  if needs_output(name, policy, before[name])),
        )

    def apply_direct(
        self, photo: dict, binding: dict, output: str, policy: Policy, before: dict,
        prepared: dict, *, allow_write: bool = True,
    ) -> Optional[bool]:
        """Apply/recover using a previously persisted binding and snapshot."""
        if (
            not isinstance(photo, dict) or not isinstance(binding, dict)
            or binding.get("catalog") != self.target
            or not isinstance(binding.get("photo"), dict)
            or any(binding["photo"].get(key) != value for key, value in photo.items())
        ):
            raise ApplicationConflict("The saved direct-input catalog binding changed.")
        if output == "caption" and policy is Policy.REPLACE:
            try:
                nonempty = any(str(comment or "").strip() for _, _, comment in before["rows"])
            except (KeyError, TypeError, ValueError) as error:
                raise ApplicationConflict("Invalid saved caption preconditions.") from error
            if nonempty:
                raise ApplicationConflict(
                    "Cannot replace a nonempty caption of unknown ownership."
                )
        return self._retry_apply(
            binding["photo"], output, policy, before, prepared, allow_write, direct=photo,
        )

    def apply(
        self, photo: dict, output: str, policy: Policy, before: dict, prepared: dict,
        *, allow_write: bool = True,
    ) -> Optional[bool]:
        """Return True for a write, False for a replay, or None for an untouched probe."""
        return self._retry_apply(photo, output, policy, before, prepared, allow_write)

    def _retry_apply(self, photo, output, policy, before, prepared, allow_write, *, direct=None):
        for attempt in range(3):
            try:
                return self._apply(photo, output, policy, before, prepared, allow_write, direct)
            except (CatalogError, sqlite3.OperationalError) as error:
                locked = (
                    error.code == CatalogErrorCode.CATALOG_LOCKED
                    if isinstance(error, CatalogError)
                    else any(word in str(error).lower() for word in ("locked", "busy"))
                )
                if not locked:
                    raise
                if attempt == 2:
                    raise sqlite3.OperationalError(
                        "Catalog remains locked. Close digiKam and retry apply."
                    ) from error
                time.sleep(0.1 * (attempt + 1))
        raise AssertionError("Unreachable retry state")

    def _apply(
        self, photo, output, policy, before, prepared, allow_write, direct=None,
    ) -> Optional[bool]:
        self._check_catalog()
        source = resolve_photo(source_roots(self.database, (photo["collection_id"],)), photo)
        try:
            fingerprint = _source_fingerprint(source)
        except OSError as error:
            raise ApplicationConflict(
                "Cannot read the saved source. Check it and retry."
            ) from error
        if fingerprint != photo["source_fingerprint"]:
            raise ApplicationConflict("Source contents changed. Analyze the photo again.")
        image_id = photo["id"]
        after = prepared["after"]
        value = prepared["value"]
        try:
            date = after["rows"][0][1] if output == "caption" else None
            if output == "caption":
                datetime.strptime(date, "%Y-%m-%dT%H:%M:%S")
            if after != intended_state(output, policy, before, value, date=date):
                raise ValueError("After-state does not match the prepared output.")
        except (IndexError, KeyError, TypeError, ValueError) as error:
            raise ApplicationConflict(f"Invalid saved {output} preconditions: {error}") from error

        def check(connection: sqlite3.Connection) -> bool:
            self._check_catalog()
            self._check_photo(connection, photo)
            if direct is not None and self._resolve_direct(connection, direct) != photo:
                raise ApplicationConflict("The direct-input catalog identity changed.")
            current = _snapshots(connection, [image_id], {output: policy})[image_id][output]
            if current == after:
                return False
            if current != before or not needs_output(output, policy, current):
                raise ApplicationConflict(f"Catalog {output} changed since analysis.")
            return True

        with catalog_connection(self.database) as read:
            read.execute("BEGIN")
            CatalogReader.validate_schema(read)
            if output == "caption":
                validate_caption_schema(read)
            validate_tag_schema(read)
            if not check(read):
                return False
            if not allow_write:
                return None
        if not self.backed_up:
            backup = self.backup_directory / f"digikam4-{uuid4().hex}.backup.db"
            backup_catalog(self.database, backup)
            self.backed_up = True
        uri = self.database.as_uri() + "?mode=rw"
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as write:
            write.row_factory = sqlite3.Row
            with write:
                write.execute("BEGIN IMMEDIATE")
                if not check(write):
                    return False
                if output == "caption":
                    changed = write.execute(
                        "UPDATE ImageComments SET comment=?, date=? "
                        "WHERE imageid=? AND type=1 AND language='x-default'",
                        (value, date, image_id),
                    )
                    if not changed.rowcount:
                        write.execute(
                            "INSERT INTO ImageComments "
                            "(imageid,type,language,author,date,comment) "
                            "VALUES (?,1,'x-default','',?,?)", (image_id, date, value),
                        )
                else:
                    assign_florence_tags(
                        write, image_id, value,
                        replace_existing=policy is Policy.REPLACE,
                    )
                assign_tag_path(write, image_id, MARKERS[output])
                actual = _snapshots(write, [image_id], {output: policy})[image_id][output]
                if actual != after:
                    raise ApplicationConflict(f"Catalog did not preserve the expected {output}.")
        return True
