import json
import plistlib
import sqlite3
import threading
from datetime import datetime, timezone
from urllib.parse import urlencode
from unittest.mock import MagicMock, Mock

import pytest

from conftest import file_hash
from fovea import analysis
from fovea.catalog import CatalogConfig, CatalogDiscovery
from fovea.catalog import locations as catalog
from fovea.catalog.captions import write_empty_caption
from fovea.models import AnalysisResult, ModelProviderError, ModelProviderErrorCode, ProviderOutput


def test_catalog_paths_are_resolved_without_scanning_unindexed_files(caption_catalog):
    locations, albums = catalog.catalog_locations(caption_catalog.database_path)
    assert locations[0].path == caption_catalog.config.album_root_paths[1]
    assert {album.relative_path for album in albums} == {"/", "/Trips", "/Trips/Day", "/Other"}
    config = CatalogConfig(caption_catalog.database_path, {1: locations[0].path}, ())
    discovery = CatalogDiscovery(config).discover_resolved(album_ids=(2, 4))
    assert {media.image_id for media in discovery.resolved_media} == {10, 16}
    assert {media.source_path.name for media in discovery.resolved_media} == {
        "morning.jpg", "other.jpg",
    }


def test_uuid_collection_requires_a_local_folder(caption_catalog):
    with sqlite3.connect(caption_catalog.database_path) as connection:
        connection.execute("UPDATE AlbumRoots SET identifier = 'volumeid:?uuid=unknown'")
    locations, albums = catalog.catalog_locations(caption_catalog.database_path)
    assert locations[0].path is None
    assert len(albums) == 4


def test_macos_uuid_locates_the_collection_relative_to_its_mount(caption_catalog, monkeypatch):
    root = caption_catalog.config.album_root_paths[1]
    volume_uuid = "7BEC96FA-66FE-4364-88DF-340366779941"
    with sqlite3.connect(caption_catalog.database_path) as connection:
        connection.execute(
            "UPDATE AlbumRoots SET identifier = ?, specificPath = ?",
            ("volumeid:?" + urlencode({"uuid": volume_uuid}), f"/{root.name}"),
        )
    monkeypatch.setattr(catalog.sys, "platform", "darwin")
    diskutil = Mock(return_value=Mock(stdout=plistlib.dumps({
        "VolumeUUID": volume_uuid, "MountPoint": str(root.parent),
    })))
    monkeypatch.setattr(catalog.subprocess, "run", diskutil)
    locations, _ = catalog.catalog_locations(caption_catalog.database_path)
    assert locations[0].path == root
    assert diskutil.call_args.args[0] == ["/usr/sbin/diskutil", "info", "-plist", volume_uuid]


def test_caption_writer_preserves_manual_comments_and_rejects_changed_sources(caption_catalog):
    path = caption_catalog.database_path
    before = file_hash(path)
    assert not write_empty_caption(
        path, image_id=10, fingerprint="hash-morning", caption="AI replacement",
        provider="florence-2", tags=["car"],
    )
    assert file_hash(path) == before
    with pytest.raises(ValueError, match="changed"):
        write_empty_caption(path, image_id=16, fingerprint="old-hash", caption="AI caption")
    with pytest.raises(ValueError, match="changed"):
        write_empty_caption(
            path, image_id=16, fingerprint="hash-other", caption="AI caption", album_id=2,
        )
    assert file_hash(path) == before
    assert write_empty_caption(
        path, image_id=16, fingerprint="hash-other", caption="An outdoor view.",
    )
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=10"
        ).fetchone()[0] == "Keep my caption"
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16"
        ).fetchall() == [("An outdoor view.",)]


def test_provider_tags_are_hierarchical_separate_and_idempotent(caption_catalog):
    path = caption_catalog.database_path
    for provider in ("florence-2", "MobileCLIP", "florence-2"):
        with sqlite3.connect(path) as connection:
            connection.execute("UPDATE ImageComments SET comment='' WHERE imageid=16")
        assert write_empty_caption(
            path, image_id=16, fingerprint="hash-other", caption="An outdoor view.",
            provider=provider, tags=["car", "car"],
        )
    with sqlite3.connect(path) as connection:
        paths = connection.execute(
            "SELECT parent.name || '/' || child.name FROM ImageTags it "
            "JOIN Tags child ON child.id=it.tagid JOIN Tags parent ON parent.id=child.pid "
            "WHERE it.imageid=16 ORDER BY parent.name"
        ).fetchall()
        assert paths == [("Manual/car",), ("MobileCLIP/car",), ("florence/car",)]
        assert connection.execute(
            "SELECT COUNT(*) FROM TagsTree tree JOIN Tags tag ON tag.id=tree.id "
            "WHERE tag.name='car' AND tree.pid=0"
        ).fetchone()[0] == 3


def test_invalid_provider_tag_rolls_back_without_altering_manual_metadata(caption_catalog):
    path = caption_catalog.database_path
    before = file_hash(path)
    with pytest.raises(ValueError, match="hierarchy segments"):
        write_empty_caption(
            path, image_id=16, fingerprint="hash-other", caption="A caption.",
            provider="florence-2", tags=["car", "../manual"],
        )
    assert file_hash(path) == before


@pytest.mark.parametrize("tags", [["bicycle"], []])
def test_replacement_refreshes_only_default_captions_and_florence_tags(caption_catalog, tags):
    path = caption_catalog.database_path
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            UPDATE ImageComments SET comment='Old caption' WHERE imageid=16;
            INSERT INTO ImageComments (imageid, type, language, author, comment)
                VALUES (16, 1, 'es', '', 'Keep my translation'),
                       (16, 3, 'x-default', '', 'Keep my title');
            INSERT INTO Tags (id, pid, name)
                VALUES (3, 0, 'florence'), (4, 3, 'car'),
                       (5, 0, 'florence-2'), (6, 5, 'wheel'),
                       (7, 0, 'MobileCLIP'), (8, 7, 'car');
            INSERT INTO ImageTags VALUES (16, 4), (16, 6), (16, 8), (10, 4);
        """)
    assert write_empty_caption(
        path, image_id=16, fingerprint="hash-other", caption="New caption",
        provider="florence-2", tags=tags, overwrite_existing=True,
    )
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT type, language, comment FROM ImageComments WHERE imageid=16 ORDER BY id"
        ).fetchall() == [
            (1, "x-default", "New caption"), (1, "es", "Keep my translation"),
            (3, "x-default", "Keep my title"),
        ]
        assert connection.execute(
            "SELECT parent.name || '/' || child.name FROM ImageTags it "
            "JOIN Tags child ON child.id=it.tagid JOIN Tags parent ON parent.id=child.pid "
            "WHERE it.imageid=16 ORDER BY parent.name"
        ).fetchall() == [
            ("Manual/car",), ("MobileCLIP/car",),
        ] + ([("florence/bicycle",)] if tags else [])
        assert connection.execute(
            "SELECT tagid FROM ImageTags WHERE imageid=10"
        ).fetchall() == [(4,)]


@pytest.mark.parametrize("overwrite_existing", [False, True])
def test_existing_caption_is_skipped_unless_replacement_is_selected(
    caption_catalog, tmp_path, monkeypatch, enabled_caption_configuration, overwrite_existing,
):
    worker = MagicMock()
    worker.__enter__.return_value = worker
    selection = next(iter(enabled_caption_configuration.assignments.values()))
    worker.analyze.side_effect = lambda request: AnalysisResult.from_provider(
        request, selection, ProviderOutput({"caption": "New caption"}
                                          if request.capability.value == "caption"
                                          else {"tags": ["person"]}),
        datetime.now(timezone.utc),
    )
    monkeypatch.setattr(analysis, "SupervisedInferenceWorker", lambda *args, **kwargs: worker)
    job_path = tmp_path / "job.json"
    analysis.save_json(job_path, {
        "database_path": str(caption_catalog.database_path),
        "roots": {"1": str(caption_catalog.config.album_root_paths[1])},
        "album_ids": [2],
        "overwrite_existing": overwrite_existing,
        "provider_configuration": enabled_caption_configuration.to_dict(),
    })
    analysis.run_catalog(job_path)
    assert worker.analyze.call_count == 2 * int(overwrite_existing)
    details = json.loads((tmp_path / "image-10.json").read_text())
    assert details["status"] == ("written" if overwrite_existing else "skipped")
    assert details["file_name"] == "morning.jpg"
    assert details["album_id"] == 2
    assert details["source_path"] == str(caption_catalog.album_root / "morning.jpg")
    missing = json.loads((tmp_path / "image-14.error.json").read_text())
    assert missing["status"] == "failed" and missing["source_path"] is None
    assert missing["album_path"] == "/Trips"


@pytest.mark.parametrize("fail_one", [False, True])
def test_catalog_run_backs_up_and_saves_only_empty_captions(
    caption_catalog, tmp_path, monkeypatch, enabled_caption_configuration, fail_one,
):
    path = caption_catalog.database_path
    original_hashes = {photo: file_hash(photo) for photo in caption_catalog.original_files}
    requests = []

    class FakeWorker:
        def __init__(self, provider, selection, **kwargs):
            self.selection = selection

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def analyze(self, request):
            requests.append(request)
            if fail_one and request.source_reference.endswith(":11"):
                raise ModelProviderError(
                    ModelProviderErrorCode.PROVIDER_FAILURE, "Unsupported photo.", "Check format.",
                )
            return AnalysisResult.from_provider(
                request, self.selection,
                ProviderOutput(data={"caption": "A test scene."}
                               if request.capability.value == "caption"
                               else {"tags": ["bicycle"]}),
                datetime.now(timezone.utc),
            )

    monkeypatch.setattr(analysis, "SupervisedInferenceWorker", FakeWorker)
    job_path = tmp_path / "job.json"
    analysis.save_json(job_path, {
        "database_path": str(path),
        "roots": {"1": str(caption_catalog.config.album_root_paths[1])},
        "album_ids": [3, 4],
        "provider_configuration": enabled_caption_configuration.to_dict(),
    })
    analysis.run_catalog(job_path)
    assert {request.source_reference for request in requests} == {
        "fovea:catalog:image:11", "fovea:catalog:image:16",
    }
    progress = json.loads((tmp_path / "progress.json").read_text())
    assert progress["state"] == "completed"
    assert (progress["completed"], progress["skipped"], progress["failed"], progress["total"]) == (
        1 if fail_one else 2, 0, 3 if fail_one else 2, 4,
    )
    with sqlite3.connect(tmp_path / "digikam4.backup.db") as backup:
        assert backup.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16"
        ).fetchone()[0] == ""
        assert backup.execute("SELECT name FROM Tags WHERE pid=0").fetchall() == [("Manual",)]
        assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=11 AND type=3"
        ).fetchone()[0] == "Keep my title"
        caption = connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=11 AND type=1"
        ).fetchone()
        assert caption == (None if fail_one else ("A test scene.",))
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=10 AND type=1"
        ).fetchall() == [("Keep my caption",)]
        assert connection.execute(
            "SELECT it.imageid, parent.name || '/' || child.name FROM ImageTags it "
            "JOIN Tags child ON child.id=it.tagid JOIN Tags parent ON parent.id=child.pid "
            "ORDER BY it.imageid, parent.name"
        ).fetchall() == (
            ([] if fail_one else [(11, "florence/bicycle")])
            + [(16, "Manual/car"), (16, "florence/bicycle")]
        )
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert {photo: file_hash(photo) for photo in caption_catalog.original_files} == original_hashes
    result_name = "image-11.error.json" if fail_one else "image-11.json"
    details = json.loads((tmp_path / result_name).read_text())
    assert details["file_name"] == "portrait.raw"
    assert details["album_id"] == 3
    assert details["album_path"] == "/Trips/Day"
    assert details["source_path"] == str(
        caption_catalog.config.album_root_paths[1] / "Trips/Day/portrait.raw"
    )
    if fail_one:
        details = json.loads((tmp_path / "image-11.error.json").read_text())
        assert details["photo"] == "/Trips/Day/portrait.raw"
        assert details["exception_type"] == "ModelProviderError"
        assert details["file_extension"] == ".raw"
    missing = json.loads((tmp_path / "image-12.error.json").read_text())
    assert missing["photo"] == "/Trips/Day/missing.jpg"
    assert missing["category"] == "unresolved_source"


def test_setup_runs_once_in_an_isolated_environment_and_blocks_duplicate_run(
    caption_catalog, tmp_path, monkeypatch, enabled_caption_configuration,
):
    started = threading.Event()
    release = threading.Event()
    calls = []
    controller = analysis.AnalysisController(tmp_path / "state")
    monkeypatch.setattr(analysis.shutil, "which", lambda name: "/usr/local/bin/uv")

    def command(arguments, **kwargs):
        calls.append((arguments, kwargs))
        if len(calls) == 1:
            started.set()
            assert release.wait(5)
        else:
            analysis.save_json(controller._job.parent / "progress.json", {
                "state": "completed", "message": "Finished.",
            })

    monkeypatch.setattr(controller, "_command", command)
    roots = dict(caption_catalog.config.album_root_paths)
    assert controller.start(
        caption_catalog.database_path, roots, enabled_caption_configuration, album_ids=(3, 4),
    )
    assert started.wait(5)
    assert controller.snapshot()["state"] == "installing"
    assert not controller.start(
        caption_catalog.database_path, roots, enabled_caption_configuration, album_ids=(3, 4),
    )
    release.set()
    controller._thread.join(timeout=5)
    assert not controller.active
    assert controller.snapshot()["state"] == "completed"
    assert "--locked" in calls[0][0] and "--extra" in calls[0][0]
    assert calls[0][1]["environment"]["UV_PROJECT_ENVIRONMENT"] == str(
        tmp_path / "state" / "florence-runtime"
    )
    assert calls[1][0][0].endswith("florence-runtime/bin/python")
    controller.reset_status()
    assert controller.snapshot()["state"] == "idle"
    assert "completed" not in controller.snapshot()
    controller.close()


def test_missing_installer_is_visible_without_starting_a_worker(
    caption_catalog, tmp_path, monkeypatch, enabled_caption_configuration,
):
    monkeypatch.setattr(analysis.shutil, "which", lambda name: None)
    controller = analysis.AnalysisController(tmp_path)
    command = Mock()
    monkeypatch.setattr(controller, "_command", command)
    assert controller.start(
        caption_catalog.database_path, dict(caption_catalog.config.album_root_paths),
        enabled_caption_configuration, album_ids=(4,),
    )
    controller._thread.join(timeout=5)
    assert controller.snapshot()["state"] == "error"
    assert "Install uv" in controller.snapshot()["message"]
    command.assert_not_called()
    controller.close()
