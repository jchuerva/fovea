import plistlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Optional, Tuple
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from fovea.catalog.reader import CatalogReader, catalog_connection


@dataclass(frozen=True)
class CollectionLocation:
    root_id: int
    label: str
    path: Optional[Path]


@dataclass(frozen=True)
class CatalogAlbum:
    album_id: int
    root_id: int
    relative_path: str


def catalog_locations(
    database_path: Path, *, root_ids: Optional[Collection[int]] = None,
) -> Tuple[Tuple[CollectionLocation, ...], Tuple[CatalogAlbum, ...]]:
    with catalog_connection(database_path) as connection:
        CatalogReader.validate_schema(connection)
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(AlbumRoots)")}
        label_column = "label" if "label" in columns else "id"
        identifier_column = "identifier" if "identifier" in columns else "NULL"
        path_column = "specificPath" if "specificPath" in columns else "NULL"
        roots = connection.execute(
            f"SELECT id, {label_column} AS label, {identifier_column} AS identifier, "
            f"{path_column} AS specificPath "
            "FROM AlbumRoots ORDER BY id"
        ).fetchall()
        albums = connection.execute(
            "SELECT a.id, a.albumRoot, a.relativePath FROM Albums AS a "
            "JOIN AlbumRoots AS r ON r.id = a.albumRoot ORDER BY a.albumRoot, a.relativePath, a.id"
        ).fetchall()
    return (
        tuple(CollectionLocation(
            row["id"], str(row["label"] or row["id"]),
            _collection_path(row["identifier"], row["specificPath"]),
        ) for row in roots if root_ids is None or row["id"] in root_ids),
        tuple(CatalogAlbum(row["id"], row["albumRoot"], row["relativePath"]) for row in albums),
    )


def _collection_path(identifier: str, specific_path: str) -> Optional[Path]:
    try:
        location = urlsplit(identifier or "")
        query = parse_qs(location.query)
        specific = Path(specific_path or "/")
        if ".." in specific.parts:
            return None
        if location.scheme == "volumeid":
            candidates = query.get("path", []) + query.get("mountpath", [])
            if not candidates and query.get("uuid"):
                mount = _macos_volume_mount(query["uuid"][0])
                candidates = [mount] if mount else []
        elif location.scheme == "networkshareid":
            candidates = query.get("mountpath", [])
        else:
            return None
        for value in candidates:
            base = Path(value)
            if base.is_absolute():
                candidate = base / str(specific).lstrip("/")
                if candidate.is_dir():
                    return candidate
    except (OSError, ValueError):
        # The operator can map a missing or unreadable collection in Settings.
        return None
    return None


def _macos_volume_mount(value: str) -> Optional[str]:
    if sys.platform != "darwin":
        return None
    try:
        volume_uuid = str(UUID(value)).upper()
        result = subprocess.run(
            ["/usr/sbin/diskutil", "info", "-plist", volume_uuid],
            capture_output=True, check=True, timeout=2,
        )
        info = plistlib.loads(result.stdout)
    except (OSError, ValueError, plistlib.InvalidFileException, subprocess.SubprocessError):
        return None
    if not isinstance(info, dict) or str(info.get("VolumeUUID", "")).upper() != volume_uuid:
        return None
    mount = info.get("MountPoint")
    return mount if isinstance(mount, str) and Path(mount).is_absolute() else None
