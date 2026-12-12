import hashlib
import sqlite3
from pathlib import Path, PurePosixPath
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.catalog.models import (
    CatalogConfig,
    DiscoveryBatch,
    DiscoveryIssue,
    DiscoveredPhoto,
    ResolvedDiscovery,
    ResolvedMedia,
)
from fovea.catalog.reader import CatalogReader, SCHEMA_NAME, catalog_connection


class SqliteCatalogDiscovery:
    def __init__(self, config: CatalogConfig) -> None:
        self.config = config
        self.reader = CatalogReader(config.database_path)

    def connection_details(self):
        return self.reader.connection_details()

    def discover(self) -> DiscoveryBatch:
        return self.discover_resolved().public

    def discover_resolved(
        self, *, album_ids: Optional[Sequence[int]] = None,
    ) -> ResolvedDiscovery:
        with catalog_connection(self.config.database_path) as connection:
            self.reader.validate_schema(connection)
            albums = _load_albums(connection)
            if album_ids is None:
                selected_album_ids = _validate_scopes(albums, self.config)
            else:
                selected = set(album_ids)
                if not selected.issubset(albums.values()):
                    raise CatalogError(
                        CatalogErrorCode.INVALID_SCOPE,
                        "A selected album is no longer in this catalog.",
                        "Test the catalog again and select its albums.",
                    )
                selected_album_ids = tuple(sorted(selected))
            allowed_roots = _validate_roots(self.config, albums, selected_album_ids)
            rows = load_album_photos(connection, selected_album_ids)

        photos: List[DiscoveredPhoto] = []
        resolved_media: List[ResolvedMedia] = []
        issues: List[DiscoveryIssue] = []
        for row in rows:
            reference = _media_reference(row["unique_hash"])
            root_path = allowed_roots[row["album_root"]]
            resolved = _resolve_source(root_path, row["album_relative_path"], row["name"])
            if resolved is None:
                issues.append(
                    DiscoveryIssue(
                        reference=reference,
                        category="unresolved_source",
                        message=(
                            "The cataloged source is missing, unreadable, "
                            "or outside its album root."
                        ),
                    )
                )
                continue

            photo = DiscoveredPhoto(
                reference=reference,
                name=row["name"],
                album_relative_path=row["album_relative_path"],
                source_fingerprint=row["unique_hash"],
            )
            photos.append(photo)
            resolved_media.append(ResolvedMedia(
                reference=reference, source_path=resolved, image_id=row["image_id"],
            ))

        return ResolvedDiscovery(
            public=DiscoveryBatch(schema=SCHEMA_NAME, photos=tuple(photos), issues=tuple(issues)),
            resolved_media=tuple(resolved_media),
        )


def _load_albums(connection: sqlite3.Connection) -> Dict[Tuple[int, str], int]:
    rows = connection.execute(
        "SELECT id, albumRoot, relativePath FROM Albums ORDER BY id"
    ).fetchall()
    return {
        (row["albumRoot"], _normalize_album_path(row["relativePath"])): row["id"]
        for row in rows
    }


def _validate_scopes(
    albums: Mapping[Tuple[int, str], int],
    config: CatalogConfig,
) -> Tuple[int, ...]:
    if not config.selected_folders:
        return ()

    all_albums = set()
    for scope in config.selected_folders:
        normalized_scope = _normalize_scope_path(scope.relative_path)
        if (scope.album_root, normalized_scope) not in albums:
            raise CatalogError(
                CatalogErrorCode.INVALID_SCOPE,
                "The selected catalog folder is not part of this catalog.",
                "Choose a folder that is already represented in the catalog.",
            )
        for (root_id, album_path), album_id in albums.items():
            if root_id == scope.album_root and _is_descendant(album_path, normalized_scope):
                all_albums.add(album_id)
    return tuple(sorted(all_albums))


def _validate_roots(
    config: CatalogConfig,
    albums: Mapping[Tuple[int, str], int],
    selected_album_ids: Sequence[int],
) -> Dict[int, Path]:
    if not selected_album_ids:
        return {}

    selected_ids = set(selected_album_ids)
    needed_roots = {
        root_id for (root_id, _), album_id in albums.items()
        if album_id in selected_ids
    }
    missing_roots = needed_roots.difference(config.album_root_paths)
    if missing_roots:
        raise CatalogError(
            CatalogErrorCode.INVALID_SCOPE,
            "A selected catalog album root has no authorized local location.",
            "Provide a local path for every selected catalog album root.",
        )

    allowed = {}
    for root_id in needed_roots:
        root = Path(config.album_root_paths[root_id])
        try:
            resolved = root.resolve(strict=True)
        except OSError as error:
            raise CatalogError(
                CatalogErrorCode.INVALID_SCOPE,
                "A selected catalog album root is not accessible.",
                "Check that the configured album root exists and is readable.",
            ) from error
        if not resolved.is_dir():
            raise CatalogError(
                CatalogErrorCode.INVALID_SCOPE,
                "A selected catalog album root is not a directory.",
                "Choose a local directory for the album root.",
            )
        allowed[root_id] = resolved
    return allowed


def load_album_photos(
    connection: sqlite3.Connection,
    selected_album_ids: Sequence[int],
) -> List[sqlite3.Row]:
    if not selected_album_ids:
        return []
    if len(selected_album_ids) > 500:
        rows = []
        for offset in range(0, len(selected_album_ids), 500):
            rows.extend(load_album_photos(connection, selected_album_ids[offset:offset + 500]))
        return sorted(rows, key=lambda row: row["image_id"])
    placeholders = ", ".join("?" for _ in selected_album_ids)
    query = f"""
        SELECT
            i.id AS image_id,
            i.album AS album_id,
            i.name AS name,
            i.uniqueHash AS unique_hash,
            a.albumRoot AS album_root,
            a.relativePath AS album_relative_path
        FROM Images AS i
        JOIN Albums AS a ON a.id = i.album
        WHERE i.album IN ({placeholders})
          AND i.status = ?
          AND i.category = ?
        ORDER BY i.id
    """
    return list(
        connection.execute(query, (*selected_album_ids, 1, 1)).fetchall()
    )


def _resolve_source(root: Path, album_relative_path: str, name: str):
    if not name or Path(name).name != name or ".." in PurePosixPath(name).parts:
        return None
    relative = _relative_parts(album_relative_path)
    if relative is None:
        return None
    try:
        candidate = root.joinpath(*relative, name).resolve(strict=True)
        candidate.relative_to(root)
    except (OSError, ValueError):
        return None
    if not candidate.is_file():
        return None
    try:
        with candidate.open("rb"):
            pass
    except OSError:
        return None
    return candidate


def _relative_parts(value: str):
    normalized = _normalize_album_path(value)
    if normalized == "/":
        return ()
    parts = PurePosixPath(normalized.lstrip("/")).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        return None
    return parts


def _normalize_scope_path(value: str) -> str:
    raw = str(value).replace("\\", "/")
    parts = PurePosixPath(raw).parts
    if any(part == ".." for part in parts):
        raise CatalogError(
            CatalogErrorCode.INVALID_SCOPE,
            "The selected catalog folder is invalid.",
            "Choose a folder from the catalog rather than a parent-relative path.",
        )
    return _normalize_album_path(raw)


def _normalize_album_path(value: str) -> str:
    text = str(value or "").replace("\\", "/").strip()
    normalized = "/" + text.strip("/")
    return "/" if normalized == "/" else normalized


def _is_descendant(candidate: str, selected: str) -> bool:
    return selected == "/" or candidate == selected or candidate.startswith(selected + "/")


def _media_reference(source_identity: str) -> str:
    digest = hashlib.sha256(f"fovea-discovery-v1\0{source_identity}".encode("utf-8")).hexdigest()
    return f"fovea:v1:{digest[:24]}"
