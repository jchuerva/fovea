import os

import pytest

from fovea.run_store import (
    RunStore, catalog_identity, catalog_lock, load_record, new_direct_record, new_record,
    pending_key, run_lock, save_json,
)


def test_interrupted_atomic_replace_keeps_previous_record(tmp_path, monkeypatch):
    path = tmp_path / "record.json"
    save_json(path, {"value": "previous"})

    def fail(*args):
        raise OSError("disk error")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError, match="disk error"):
        save_json(path, {"value": "new"})
    assert '"previous"' in path.read_text()
    assert list(tmp_path.iterdir()) == [path]


def test_pending_lookup_preserves_approvals_and_ignores_legacy(tmp_path):
    catalog = tmp_path / "catalog.db"
    catalog.touch()
    target = catalog_identity(catalog)
    model = {"provider": "florence-2", "id": "base", "revision": "test"}
    store = RunStore(tmp_path)
    directory = store.create({"catalog": target, "model": model})
    legacy = store.runs / "legacy"
    legacy.mkdir()
    (legacy / "job.json").write_text("{}")
    photo = {
        "id": 3, "album_id": 2, "collection_id": 1, "file_name": "photo.jpg",
        "album_path": "/Trip", "catalog_hash": "catalog-hash",
        "source_fingerprint": "sha256:" + "a" * 64,
    }
    record = new_record(photo, {"tags": "missing"})
    record["outputs"]["tags"]["before"] = {"marker": False, "paths": []}
    record["generated"]["tags"] = ["car"]
    path = directory / "image-3.json"
    save_json(path, record)
    key = pending_key(photo, "tags", "missing")
    assert store.pending(target, model)[key][0][1]["approved"]["tags"] is None
    record["approved"]["tags"] = []
    record["outputs"]["tags"]["prepared"] = {
        "value": ["car"], "after": {"marker": True, "paths": [["florence", "car"]]},
    }
    save_json(path, record)
    restored = store.pending(target, model)[key][0][1]
    assert restored["approved"]["tags"] == []
    assert restored["outputs"]["tags"]["prepared"]["value"] == ["car"]
    assert not store.pending(target, {**model, "revision": "other"})
    assert (legacy / "job.json").is_file()
    record["approved"]["tags"] = "car"
    save_json(path, record)
    with pytest.raises(ValueError, match="image-3.json"):
        load_record(path)
    record["approved"]["tags"] = []
    record["outputs"]["tags"]["before"]["paths"] = "not a snapshot"
    save_json(path, record)
    with pytest.raises(ValueError, match="preconditions"):
        load_record(path)


def test_catalog_lock_is_exclusive_and_reusable(tmp_path):
    path = tmp_path / "catalog.db"
    path.touch()
    target = catalog_identity(path)
    with catalog_lock(tmp_path, target):
        with pytest.raises(ValueError, match="Another Fovea"):
            with catalog_lock(tmp_path, target):
                pytest.fail("second writer acquired the lock")
    with catalog_lock(tmp_path, target):
        pass


def test_run_lock_prevents_concurrent_application_to_different_catalogs(tmp_path):
    with run_lock(tmp_path, "a" * 32):
        with pytest.raises(ValueError, match="applying this run"):
            with run_lock(tmp_path, "a" * 32):
                pytest.fail("second apply acquired the run lock")
        with run_lock(tmp_path, "b" * 32):
            pass


def test_direct_records_and_history_are_catalog_independent(tmp_path):
    catalog = tmp_path / "catalog.db"
    catalog.touch()
    target = catalog_identity(catalog)
    model = {"provider": "p", "id": "m", "revision": "r"}
    store = RunStore(tmp_path)
    directory = store.create({"catalog": None, "command": "analyze", "model": model})
    assert store.manifest(directory)["catalog"] is None
    photo = {"source_path": str(tmp_path / "photo.jpg"), "source_fingerprint": "sha256:" + "a" * 64}
    record = new_direct_record(photo, {"tags": "missing"})
    record["generated"]["tags"] = ["car"]
    record["outputs"]["tags"]["generated_at"] = "now"
    path = directory / ("image-" + "a" * 32 + ".json")
    save_json(path, record)
    assert load_record(path) == record
    assert store.history(target, model) == {}
    assert store.history(None, model) == {}
    record["approved"]["tags"] = ["car"]
    record["outputs"]["tags"]["prepared"] = {
        "value": ["car"], "after": {"marker": True, "paths": [["florence", "car"]]},
    }
    save_json(path, record)
    with pytest.raises(ValueError, match="prepared"):
        load_record(path)
    record["application"] = {
        "catalog": target, "photo": {**photo, "id": 3, "album_id": 2, "collection_id": 1,
                                     "file_name": "photo.jpg", "album_path": "/",
                                     "catalog_hash": None},
    }
    record["outputs"]["tags"]["before"] = {"marker": False, "paths": []}
    save_json(path, record)
    assert load_record(path) == record
    record["application"]["photo"]["source_path"] = "/other"
    save_json(path, record)
    with pytest.raises(ValueError, match="binding"):
        load_record(path)


@pytest.mark.parametrize("change", ["filename", "relative", "noncanonical", "fingerprint", "extra"])
def test_invalid_direct_identity_is_rejected(tmp_path, change):
    photo = {"source_path": str(tmp_path / "photo.jpg"), "source_fingerprint": "sha256:" + "a" * 64}
    path = tmp_path / ("image-" + "a" * 32 + ".json")
    if change == "filename":
        path = tmp_path / "image-3.json"
    elif change == "relative":
        photo["source_path"] = "photo.jpg"
    elif change == "noncanonical":
        photo["source_path"] += "/../photo.jpg"
    elif change == "fingerprint":
        photo["source_fingerprint"] = "sha256:" + "A" * 64
    else:
        photo["id"] = 3
    save_json(path, new_direct_record(photo, {"caption": "missing"}))
    with pytest.raises(ValueError, match="direct-input"):
        load_record(path)


def test_null_catalog_valid_for_direct_analyze_and_run(tmp_path):
    store = RunStore(tmp_path)
    for command in ("analyze", "run"):
        directory = store.create({
            "catalog": None, "command": command,
            "model": {"provider": "p", "id": "m", "revision": "r"},
        })
        assert store.manifest(directory)["command"] == command
    directory = store.create({
        "catalog": None, "command": "apply",
        "model": {"provider": "p", "id": "m", "revision": "r"},
    })
    with pytest.raises(ValueError, match="manifest"):
        store.manifest(directory)


def test_direct_source_failure_can_be_saved_but_not_approved(tmp_path):
    photo = {"source_path": str(tmp_path / "missing.jpg")}
    record = new_direct_record(photo, {"caption": "missing"})
    record["outputs"]["caption"]["error"] = {"stage": "source"}
    path = tmp_path / ("image-" + "b" * 32 + ".json")
    save_json(path, record)
    assert load_record(path) == record
    record["generated"]["caption"] = "description"
    record["outputs"]["caption"]["generated_at"] = "now"
    save_json(path, record)
    with pytest.raises(ValueError, match="fingerprint"):
        load_record(path)
