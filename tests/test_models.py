import json
from pathlib import Path

from fovea.catalog import CatalogConfig, DiscoveredPhoto, FolderScope


def test_connection_config_carries_only_request_time_database_path():
    config = CatalogConfig.for_connection_test(Path("/private/catalog/digikam4.db"))

    assert config.database_path == Path("/private/catalog/digikam4.db")
    assert not config.album_root_paths
    assert not config.selected_folders


def test_public_photo_serialization_excludes_native_and_absolute_paths():
    photo = DiscoveredPhoto(
        reference="fovea:v1:abc123",
        name="image.jpg",
        album_relative_path="/Trips",
        source_fingerprint="hash-value",
    )

    payload = json.dumps(photo.to_public_dict())

    assert "/private/" not in payload
    assert "native_id" not in payload
    assert '"reference": "fovea:v1:abc123"' in payload


def test_folder_scope_is_catalog_owned():
    scope = FolderScope(album_root=1, relative_path="/Trips")

    assert scope.album_root == 1
    assert scope.relative_path == "/Trips"
