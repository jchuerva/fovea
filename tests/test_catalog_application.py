import sqlite3
from contextlib import closing

import pytest

from conftest import file_hash
from fovea.caption import _source_fingerprint
from fovea.catalog import application
from fovea.catalog.errors import CatalogError, CatalogErrorCode
from fovea.config import Policy, Settings
from fovea.models import FLORENCE_MODEL_ID
from fovea.run_store import catalog_identity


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
