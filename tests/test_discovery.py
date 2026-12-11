from pathlib import Path
from types import MappingProxyType

import pytest

from fovea.catalog import (
    CatalogConfig,
    CatalogDiscovery,
    CatalogError,
    CatalogErrorCode,
    FolderScope,
)


def test_discovers_only_selected_cataloged_photos(catalog_fixture):
    result = CatalogDiscovery(catalog_fixture.config).discover_resolved()

    assert {photo.name for photo in result.public.photos} == {
        "morning.jpg",
        "portrait.raw",
    }
    assert {photo.name for photo in result.public.photos}.isdisjoint(
        {"clip.mp4", "other.jpg", "unindexed.jpg"}
    )
    assert len(result.resolved_media) == 2
    assert {issue.category for issue in result.public.issues} == {"unresolved_source"}
    assert len(result.public.issues) == 4


def test_references_are_stable_and_opaque(catalog_fixture):
    first = CatalogDiscovery(catalog_fixture.config).discover()
    second = CatalogDiscovery(catalog_fixture.config).discover()

    assert [photo.reference for photo in first.photos] == [
        photo.reference for photo in second.photos
    ]
    assert all(reference.startswith("fovea:v1:") for reference in (
        photo.reference for photo in first.photos
    ))
    assert "10" not in "".join(photo.reference for photo in first.photos)


def test_invalid_folder_scope_fails_without_partial_results(catalog_fixture):
    config = CatalogConfig(
        database_path=catalog_fixture.database_path,
        album_root_paths=catalog_fixture.config.album_root_paths,
        selected_folders=(FolderScope(album_root=1, relative_path="/NotCataloged"),),
    )

    with pytest.raises(CatalogError) as error:
        CatalogDiscovery(config).discover()

    assert error.value.code is CatalogErrorCode.INVALID_SCOPE


def test_parent_path_scope_is_rejected(catalog_fixture):
    config = CatalogConfig(
        database_path=catalog_fixture.database_path,
        album_root_paths=catalog_fixture.config.album_root_paths,
        selected_folders=(FolderScope(album_root=1, relative_path="/Trips/.."),),
    )

    with pytest.raises(CatalogError) as error:
        CatalogDiscovery(config).discover()

    assert error.value.code is CatalogErrorCode.INVALID_SCOPE


def test_missing_album_root_mapping_is_rejected(catalog_fixture):
    config = CatalogConfig(
        database_path=catalog_fixture.database_path,
        album_root_paths=MappingProxyType({}),
        selected_folders=(FolderScope(album_root=1, relative_path="/Trips"),),
    )

    with pytest.raises(CatalogError) as error:
        CatalogDiscovery(config).discover()

    assert error.value.code is CatalogErrorCode.INVALID_SCOPE


def test_resolved_sources_are_separate_from_public_serialization(catalog_fixture):
    result = CatalogDiscovery(catalog_fixture.config).discover_resolved()
    public = result.public.to_public_dict()

    assert len(result.resolved_media) == 2
    assert all(isinstance(item.source_path, Path) for item in result.resolved_media)
    assert str(catalog_fixture.album_root) not in str(public)
    assert "resolved_media" not in public


def test_end_to_end_discovery_preserves_database_and_originals(catalog_fixture):
    from conftest import file_hash

    before = {
        "database": file_hash(catalog_fixture.database_path),
        "media": {
            path: file_hash(path) for path in catalog_fixture.original_files
        },
    }

    CatalogDiscovery(catalog_fixture.config).discover_resolved()

    assert file_hash(catalog_fixture.database_path) == before["database"]
    assert {
        path: file_hash(path) for path in catalog_fixture.original_files
    } == before["media"]
