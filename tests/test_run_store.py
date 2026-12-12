import os

import pytest

from fovea.run_store import (
    RunStore, catalog_identity, catalog_lock, load_record, new_record, pending_key, save_json,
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
