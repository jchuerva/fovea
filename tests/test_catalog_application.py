import sqlite3
from contextlib import closing

import pytest

from conftest import file_hash
from fovea.caption import _source_fingerprint
from fovea.catalog import application
from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.config import Policy, Settings
from fovea.models import FLORENCE_MODEL_ID
from fovea.run_store import catalog_identity, load_record, new_direct_record, save_json


def select(fixture, caption=Policy.MISSING, tags=Policy.MISSING, albums=(4,)):
    return application.select_candidates(
        Settings(fixture.database_path, albums, True, FLORENCE_MODEL_ID, caption, tags)
    )


def prepared_output(fixture, candidate, output, policy, value):
    photo = candidate.photo
    roots = application.source_roots(fixture.database_path, (photo["collection_id"],))
    source = application.resolve_photo(roots, photo)
    photo = {**photo, "source_fingerprint": _source_fingerprint(source)}
    before = candidate.before[output]
    prepared = {"value": value, "after": application.intended_state(output, policy, before, value)}
    return photo, output, policy, before, prepared


def test_selection_respects_independent_policies_and_exact_albums(caption_catalog):
    morning = select(caption_catalog, albums=(2,))[0]
    assert morning.photo["id"] == 10 and morning.needed == ("tags",)
    assert not select(caption_catalog, tags=Policy.OFF, albums=(2,))[0].needed
    assert {row.photo["id"] for row in select(caption_catalog, albums=None)} >= {10, 11, 16}
    assert 13 not in {row.photo["id"] for row in select(caption_catalog, albums=None)}
    with pytest.raises(ValueError, match="not present"):
        select(caption_catalog, albums=(99,))


def test_additive_tags_and_zero_labels_are_independently_applied(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            INSERT INTO Tags VALUES (3,0,'florence'), (4,3,'old');
            INSERT INTO ImageTags VALUES (16,4);
        """)
    original = {photo: file_hash(photo) for photo in caption_catalog.original_files}
    candidate = select(caption_catalog)[0]
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    args = prepared_output(caption_catalog, candidate, "tags", Policy.MISSING, [])
    assert app.apply(*args)
    assert not app.apply(*args)
    assert select(caption_catalog)[0].needed == ("caption",)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT tagid FROM ImageTags WHERE imageid=16 AND tagid IN (2,4) ORDER BY tagid"
        ).fetchall() == [(2,), (4,)]
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16 AND type=1"
        ).fetchone()[0] == ""
    assert original == {photo: file_hash(photo) for photo in caption_catalog.original_files}
    backups = list(tmp_path.glob("*.backup.db"))
    assert len(backups) == 1
    with closing(sqlite3.connect(backups[0])) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute("SELECT COUNT(*) FROM ImageTags").fetchone()[0] == 2


def test_conflict_and_rollback_leave_target_metadata_intact(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    candidate = select(caption_catalog)[0]
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    caption = prepared_output(caption_catalog, candidate, "caption", Policy.MISSING, "AI caption")
    tags = prepared_output(caption_catalog, candidate, "tags", Policy.MISSING, ["car"])
    with sqlite3.connect(path) as connection:
        connection.executescript("""
            INSERT INTO ImageComments (imageid,type,language,author,comment)
                VALUES (16,1,'es','','Manual');
            CREATE TRIGGER reject_marker BEFORE INSERT ON Tags
                WHEN NEW.name='tags_applied'
                BEGIN SELECT RAISE(ABORT,'reject marker'); END;
        """)
    with pytest.raises(application.ApplicationConflict, match="caption changed"):
        app.apply(*caption)
    with pytest.raises(sqlite3.IntegrityError, match="reject marker"):
        app.apply(*tags)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT name FROM Tags WHERE pid=0").fetchall() == [("Manual",)]
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16 AND language='es'"
        ).fetchone()[0] == "Manual"


def test_replace_tags_preserves_caption_marker_and_legacy_definitions(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            INSERT INTO Tags VALUES (3,0,'florence-2'), (4,3,'legacy');
            INSERT INTO Tags VALUES (5,0,'OtherProvider'), (6,5,'car');
            INSERT INTO ImageTags VALUES (16,4), (10,4), (16,6);
        """)
    candidate = select(caption_catalog, tags=Policy.REPLACE)[0]
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    assert app.apply(*prepared_output(
        caption_catalog, candidate, "caption", Policy.MISSING, "AI caption",
    ))
    tags = prepared_output(caption_catalog, candidate, "tags", Policy.REPLACE, ["wheel"])
    assert app.apply(*tags)
    assert not app.apply(*tags)
    after = select(caption_catalog)[0].before
    assert after["caption"]["marker"]
    assert after["tags"]["paths"] == [["florence", "wheel"]]
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT name FROM Tags WHERE id=4").fetchone()[0] == "legacy"
        assert connection.execute(
            "SELECT imageid, tagid FROM ImageTags WHERE tagid IN (2,4,6) ORDER BY imageid, tagid"
        ).fetchall() == [(10, 4), (16, 2), (16, 6)]
    photo = tags[0]
    roots = application.source_roots(path, (photo["collection_id"],))
    application.resolve_photo(roots, photo).write_bytes(b"changed")
    with pytest.raises(application.ApplicationConflict, match="Source contents changed"):
        app.apply(*tags)


def test_replace_caption_preserves_translation_title_and_tags(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.executescript("""
            UPDATE ImageComments SET comment='Old caption' WHERE imageid=16;
            INSERT INTO ImageComments (imageid, type, language, author, comment)
                VALUES (16, 1, 'es', '', 'Keep translation'),
                       (16, 3, 'x-default', '', 'Keep title');
        """)
    candidate = select(caption_catalog, caption=Policy.REPLACE, tags=Policy.OFF)[0]
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    assert app.apply(*prepared_output(
        caption_catalog, candidate, "caption", Policy.REPLACE, "New caption",
    ))
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16 ORDER BY id"
        ).fetchall() == [("New caption",), ("Keep translation",), ("Keep title",)]
        assert connection.execute(
            "SELECT imageid FROM ImageTags WHERE tagid=2"
        ).fetchall() == [(16,)]


def test_application_bounds_busy_retry_even_when_opening_the_read_connection(
    caption_catalog, tmp_path, monkeypatch,
):
    path = caption_catalog.database_path
    candidate = select(caption_catalog)[0]
    args = prepared_output(caption_catalog, candidate, "tags", Policy.MISSING, [])
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    attempts = []
    delays = []

    def busy(*args, **kwargs):
        attempts.append(True)
        raise CatalogError(CatalogErrorCode.CATALOG_LOCKED, "Busy.", "Close digiKam.")

    monkeypatch.setattr(application, "catalog_connection", busy)
    monkeypatch.setattr(application.time, "sleep", delays.append)
    with pytest.raises(sqlite3.OperationalError, match="remains locked"):
        app.apply(*args)
    assert len(attempts) == 3 and len(delays) == 2
    assert not list(tmp_path.glob("*.backup.db"))


def direct_photo(fixture):
    source = fixture.config.album_root_paths[1] / "Other" / "other.jpg"
    return {"source_path": str(source.resolve()), "source_fingerprint": _source_fingerprint(source)}


def test_direct_bind_apply_recovery_and_policy_skip(caption_catalog, tmp_path):
    app = application.CatalogApplication(catalog_identity(caption_catalog.database_path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, before, needed = app.bind_direct(
        photo, {"caption": Policy.MISSING, "tags": Policy.MISSING},
    )
    assert binding["photo"]["id"] == 16
    assert needed == ("caption", "tags")
    prepared = {"value": "Approved", "after": application.intended_state(
        "caption", Policy.MISSING, before["caption"], "Approved",
    )}
    assert app.apply_direct(photo, binding, "caption", Policy.MISSING, before["caption"], prepared)
    assert app.apply_direct(
        photo, binding, "caption", Policy.MISSING, before["caption"], prepared,
    ) is False
    _, _, needed = app.bind_direct(photo, {"caption": Policy.MISSING, "tags": Policy.MISSING})
    assert needed == ("tags",)
    assert len(list(tmp_path.glob("*.backup.db"))) == 1


@pytest.mark.parametrize("case", ["missing", "changed", "moved", "ambiguous", "unavailable"])
def test_direct_resolution_refuses_unsafe_sources_without_writes(caption_catalog, tmp_path, case):
    path = caption_catalog.database_path
    photo = direct_photo(caption_catalog)
    source = application.Path(photo["source_path"])
    with sqlite3.connect(path) as connection:
        if case == "missing":
            connection.execute("DELETE FROM Images WHERE id=16")
        elif case == "changed":
            source.write_bytes(b"modified")
        elif case == "moved":
            source.rename(source.with_name("moved.jpg"))
        elif case == "ambiguous":
            connection.execute(
                "INSERT INTO Images (id,album,name,status,category,uniqueHash) "
                "VALUES (99,4,'other.jpg',1,1,'duplicate')"
            )
        else:
            connection.execute("UPDATE AlbumRoots SET identifier='unavailable'")
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    with pytest.raises(application.ApplicationConflict):
        app.bind_direct(photo, {"tags": Policy.MISSING})
    assert not list(tmp_path.glob("*.backup.db"))
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM ImageTags").fetchone()[0] == 1


def test_direct_rechecks_uniqueness_in_write_transaction(caption_catalog, tmp_path, monkeypatch):
    path = caption_catalog.database_path
    photo = direct_photo(caption_catalog)
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    binding, snapshots, _ = app.bind_direct(photo, {"tags": Policy.MISSING})
    before = snapshots["tags"]
    prepared = {"value": ["car"], "after": application.intended_state(
        "tags", Policy.MISSING, before, ["car"],
    )}
    backup = application.backup_catalog

    def race(database, destination):
        backup(database, destination)
        with sqlite3.connect(database) as connection:
            connection.execute(
                "INSERT INTO Images (id,album,name,status,category,uniqueHash) "
                "VALUES (99,4,'other.jpg',1,1,'duplicate')"
            )

    monkeypatch.setattr(application, "backup_catalog", race)
    with pytest.raises(application.ApplicationConflict, match="multiple"):
        app.apply_direct(photo, binding, "tags", Policy.MISSING, before, prepared)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM ImageTags").fetchone()[0] == 1


def test_direct_bound_catalog_identity_cannot_be_switched(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, snapshots, _ = app.bind_direct(photo, {"tags": Policy.REPLACE})
    before = snapshots["tags"]
    prepared = {
        "value": [], "after": application.intended_state("tags", Policy.REPLACE, before, []),
    }
    binding["catalog"] = {**binding["catalog"], "inode": 0}
    with pytest.raises(application.ApplicationConflict, match="binding"):
        app.apply_direct(photo, binding, "tags", Policy.REPLACE, before, prepared)


def test_direct_missing_policy_reports_skip_without_backup(caption_catalog, tmp_path):
    app = application.CatalogApplication(catalog_identity(caption_catalog.database_path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, before, _ = app.bind_direct(photo, {"tags": Policy.MISSING})
    prepared = {"value": [], "after": application.intended_state(
        "tags", Policy.MISSING, before["tags"], [],
    )}
    assert app.apply_direct(photo, binding, "tags", Policy.MISSING, before["tags"], prepared)
    fresh_app = application.CatalogApplication(app.target, tmp_path / "unused")
    _, _, needed = fresh_app.bind_direct(photo, {"tags": Policy.MISSING})
    assert needed == ()
    assert not fresh_app.backed_up
    assert not (tmp_path / "unused").exists()


def test_direct_persisted_preparation_recovers_after_committed_write(caption_catalog, tmp_path):
    app = application.CatalogApplication(catalog_identity(caption_catalog.database_path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, snapshots, _ = app.bind_direct(photo, {"tags": Policy.MISSING})
    before = snapshots["tags"]
    record = new_direct_record(photo, {"tags": "missing"})
    record["generated"]["tags"] = ["car"]
    record["approved"]["tags"] = ["car"]
    record["application"] = binding
    record["outputs"]["tags"].update(
        generated_at="now", before=before,
        prepared={"value": ["car"], "after": application.intended_state(
            "tags", Policy.MISSING, before, ["car"],
        )},
    )
    path = tmp_path / ("image-" + "c" * 32 + ".json")
    save_json(path, record)
    assert app.apply_direct(photo, binding, "tags", Policy.MISSING, before,
                            record["outputs"]["tags"]["prepared"])
    restored = load_record(path)
    replay = application.CatalogApplication(app.target, tmp_path)
    assert replay.apply_direct(
        restored["photo"], restored["application"], "tags", Policy.MISSING,
        restored["outputs"]["tags"]["before"], restored["outputs"]["tags"]["prepared"],
    ) is False
    assert not replay.backed_up


def test_direct_rechecks_fingerprint_after_backup(caption_catalog, tmp_path, monkeypatch):
    path = caption_catalog.database_path
    photo = direct_photo(caption_catalog)
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    binding, snapshots, _ = app.bind_direct(photo, {"tags": Policy.MISSING})
    before = snapshots["tags"]
    prepared = {"value": [], "after": application.intended_state(
        "tags", Policy.MISSING, before, [],
    )}
    backup = application.backup_catalog

    def race(database, destination):
        backup(database, destination)
        application.Path(photo["source_path"]).write_bytes(b"changed")

    monkeypatch.setattr(application, "backup_catalog", race)
    with pytest.raises(application.ApplicationConflict, match="changed"):
        app.apply_direct(photo, binding, "tags", Policy.MISSING, before, prepared)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM ImageTags").fetchone()[0] == 1


@pytest.mark.parametrize("marker", [False, True])
def test_direct_replace_refuses_nonempty_caption_even_with_marker(
    caption_catalog, tmp_path, marker,
):
    path = caption_catalog.database_path
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE ImageComments SET comment='Human edit' WHERE imageid=16")
        if marker:
            application.assign_tag_path(connection, 16, application.MARKERS["caption"])
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, snapshots, _ = app.bind_direct(photo, {"caption": Policy.REPLACE})
    before = snapshots["caption"]
    prepared = {"value": "AI", "after": application.intended_state(
        "caption", Policy.REPLACE, before, "AI",
    )}
    with pytest.raises(application.ApplicationConflict, match="unknown ownership"):
        app.apply_direct(photo, binding, "caption", Policy.REPLACE, before, prepared)
    assert not list(tmp_path.glob("*.backup.db"))
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16"
        ).fetchone()[0] == "Human edit"


def test_direct_replace_allows_empty_default_and_preserves_translation(caption_catalog, tmp_path):
    path = caption_catalog.database_path
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO ImageComments (imageid,type,language,author,comment) "
            "VALUES (16,1,'es','','Manual translation')"
        )
    app = application.CatalogApplication(catalog_identity(path), tmp_path)
    photo = direct_photo(caption_catalog)
    binding, snapshots, _ = app.bind_direct(photo, {"caption": Policy.REPLACE})
    before = snapshots["caption"]
    prepared = {"value": "AI", "after": application.intended_state(
        "caption", Policy.REPLACE, before, "AI",
    )}
    assert app.apply_direct(photo, binding, "caption", Policy.REPLACE, before, prepared)
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT language, comment FROM ImageComments WHERE imageid=16 ORDER BY id"
        ).fetchall() == [("x-default", "AI"), ("es", "Manual translation")]


def test_direct_detects_source_change_during_lookup(caption_catalog, tmp_path, monkeypatch):
    photo = direct_photo(caption_catalog)
    app = application.CatalogApplication(catalog_identity(caption_catalog.database_path), tmp_path)
    resolve = application._resolve_source
    modified = False

    def race(root, album_path, name):
        nonlocal modified
        result = resolve(root, album_path, name)
        if result == application.Path(photo["source_path"]) and not modified:
            result.write_bytes(b"changed")
            modified = True
        return result

    monkeypatch.setattr(application, "_resolve_source", race)
    with pytest.raises(application.ApplicationConflict, match="changed"):
        app.bind_direct(photo, {"tags": Policy.MISSING})
    assert not list(tmp_path.glob("*.backup.db"))
