from dataclasses import asdict, dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, Mapping, Tuple


@dataclass(frozen=True)
class FolderScope:
    """A catalog-owned album subtree selected for discovery."""

    album_root: int
    relative_path: str


@dataclass(frozen=True)
class CatalogConfig:
    database_path: Path
    album_root_paths: Mapping[int, Path]
    selected_folders: Tuple[FolderScope, ...]

    @classmethod
    def for_connection_test(cls, database_path: Path) -> "CatalogConfig":
        return cls(
            database_path=database_path,
            album_root_paths=MappingProxyType({}),
            selected_folders=(),
        )


@dataclass(frozen=True)
class CatalogConnection:
    status: str
    schema: str
    database_version: str
    sqlite_version: str
    album_root_count: int
    album_count: int
    photo_count: int

    def to_public_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DiscoveredPhoto:
    reference: str
    name: str
    album_relative_path: str
    source_fingerprint: str
    media_kind: str = "photo"

    def to_public_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ResolvedMedia:
    """Privileged result for trusted analysis code."""

    reference: str
    source_path: Path
    image_id: int = 0


@dataclass(frozen=True)
class DiscoveryIssue:
    reference: str
    category: str
    message: str

    def to_public_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DiscoveryBatch:
    schema: str
    photos: Tuple[DiscoveredPhoto, ...]
    issues: Tuple[DiscoveryIssue, ...] = ()

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "photos": [photo.to_public_dict() for photo in self.photos],
            "issues": [issue.to_public_dict() for issue in self.issues],
        }


@dataclass(frozen=True)
class ResolvedDiscovery:
    """Privileged bundle; callers must serialize only its public batch."""

    public: DiscoveryBatch
    resolved_media: Tuple[ResolvedMedia, ...]
