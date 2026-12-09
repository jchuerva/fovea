"""Read-only digiKam catalog discovery."""

from pathlib import Path

from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.catalog.models import (
    CatalogConfig,
    CatalogConnection,
    DiscoveryBatch,
    DiscoveryIssue,
    DiscoveredPhoto,
    FolderScope,
    ResolvedDiscovery,
    ResolvedMedia,
)

__all__ = [
    "CatalogConfig",
    "CatalogConnection",
    "CatalogError",
    "CatalogErrorCode",
    "DiscoveryBatch",
    "DiscoveryIssue",
    "DiscoveredPhoto",
    "FolderScope",
    "ResolvedDiscovery",
    "ResolvedMedia",
]


class CatalogDiscovery:
    """Late-bound facade for the SQLite catalog implementation."""

    def __new__(cls, *args, **kwargs):
        from fovea.catalog.discovery import SqliteCatalogDiscovery

        return SqliteCatalogDiscovery(*args, **kwargs)

    @classmethod
    def from_connection_path(cls, database_path: Path):
        return cls(CatalogConfig.for_connection_test(Path(database_path))).connection_details()

