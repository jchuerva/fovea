import plistlib
import sqlite3
from contextlib import closing
from unittest.mock import Mock
from urllib.parse import urlencode

from fovea.catalog import CatalogConfig, CatalogDiscovery, locations


def test_catalog_paths_are_resolved_without_scanning_unindexed_files(caption_catalog):
    roots, albums = locations.catalog_locations(caption_catalog.database_path)
    assert roots[0].path == caption_catalog.config.album_root_paths[1]
    assert {album.relative_path for album in albums} == {"/", "/Trips", "/Trips/Day", "/Other"}
    config = CatalogConfig(caption_catalog.database_path, {1: roots[0].path}, ())
    discovery = CatalogDiscovery(config).discover_resolved(album_ids=(2, 4))
    assert {media.image_id for media in discovery.resolved_media} == {10, 16}
    assert {media.source_path.name for media in discovery.resolved_media} == {
        "morning.jpg", "other.jpg",
    }


def test_unavailable_uuid_has_no_resolved_path(caption_catalog):
    with closing(sqlite3.connect(caption_catalog.database_path)) as connection, connection:
        connection.execute("UPDATE AlbumRoots SET identifier = 'volumeid:?uuid=unknown'")
    roots, albums = locations.catalog_locations(caption_catalog.database_path)
    assert roots[0].path is None
    assert len(albums) == 4


def test_macos_uuid_locates_the_collection_relative_to_its_mount(caption_catalog, monkeypatch):
    root = caption_catalog.config.album_root_paths[1]
    volume_uuid = "7BEC96FA-66FE-4364-88DF-340366779941"
    with closing(sqlite3.connect(caption_catalog.database_path)) as connection, connection:
        connection.execute(
            "UPDATE AlbumRoots SET identifier = ?, specificPath = ?",
            ("volumeid:?" + urlencode({"uuid": volume_uuid}), f"/{root.name}"),
        )
    monkeypatch.setattr(locations.sys, "platform", "darwin")
    diskutil = Mock(return_value=Mock(stdout=plistlib.dumps({
        "VolumeUUID": volume_uuid, "MountPoint": str(root.parent),
    })))
    monkeypatch.setattr(locations.subprocess, "run", diskutil)
    roots, _ = locations.catalog_locations(caption_catalog.database_path)
    assert roots[0].path == root
    assert diskutil.call_args.args[0] == ["/usr/sbin/diskutil", "info", "-plist", volume_uuid]
