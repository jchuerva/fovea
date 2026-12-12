import json
import logging
import re
import sqlite3
import subprocess
import threading
from pathlib import Path
from unittest.mock import Mock, PropertyMock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from conftest import file_hash
from fovea import web
from fovea.web import create_server


@pytest.fixture
def settings_server(tmp_path):
    server = create_server("127.0.0.1", 0, state_directory=tmp_path / "state")
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture
def catalog_picker(monkeypatch):
    picker = Mock()
    monkeypatch.setattr(web, "MACOS_CATALOG_PICKER_AVAILABLE", True)
    monkeypatch.setattr(web, "choose_catalog_file", picker)
    return picker


def picker_request(settings_server, headers):
    return Request(
        f"{settings_server}/settings",
        data=urlencode({"action": "choose_catalog"}).encode(),
        headers=headers,
    )


def test_non_loopback_host_is_rejected():
    with pytest.raises(ValueError, match="loopback"):
        create_server("0.0.0.0", 0)


def test_settings_page_is_available(settings_server, catalog_picker):
    with urlopen(f"{settings_server}/settings") as response:
        body = response.read().decode("utf-8")

    assert response.status == 200
    assert "Choose and test catalog" in body
    assert "Enter a path manually" in body
    assert "Test catalog connection" in body
    assert "Ready to test" in body
    assert "Content-Security-Policy" in response.headers
    catalog_picker.assert_not_called()


def test_picked_catalog_is_checked_in_place(
    settings_server, catalog_picker, catalog_fixture, caplog
):
    path = catalog_fixture.database_path
    database_hash = file_hash(path)
    catalog_picker.return_value = path
    with caplog.at_level(logging.INFO, logger="fovea.connection"):
        with urlopen(picker_request(settings_server, {"Origin": settings_server})) as response:
            body = response.read().decode("utf-8")

    catalog_picker.assert_called_once_with()
    assert "Catalog is readable" in body
    assert str(path) not in body
    assert str(path) not in caplog.text
    assert [json.loads(record.message)["status"] for record in caplog.records] == ["readable"]
    assert file_hash(path) == database_hash


@pytest.mark.parametrize("picker_failed", [False, True])
def test_picker_can_be_canceled_or_fail_without_checking_a_catalog(
    settings_server, catalog_picker, caplog, picker_failed
):
    catalog_picker.return_value = None
    if picker_failed:
        catalog_picker.side_effect = subprocess.CalledProcessError(
            1, "osascript", stderr=b"private native error"
        )
    with caplog.at_level(logging.INFO, logger="fovea.connection"):
        with urlopen(picker_request(settings_server, {"Origin": settings_server})) as response:
            body = response.read().decode("utf-8")

    catalog_picker.assert_called_once_with()
    if picker_failed:
        assert "File picker unavailable" in body
        assert "<details open>" in body
        assert "private native error" not in body
    else:
        assert "Ready to test" in body
    assert not caplog.records


@pytest.mark.parametrize("headers", [
    {"Origin": "https://example.invalid"},
    {"Origin": "http://example.invalid", "Host": "example.invalid"},
])
def test_picker_rejects_untrusted_origins(settings_server, catalog_picker, headers):
    with pytest.raises(HTTPError) as error:
        urlopen(picker_request(settings_server, headers))

    assert error.value.code == 403
    catalog_picker.assert_not_called()


def test_settings_confirms_readable_catalog_without_changing_it(
    settings_server, catalog_fixture, caplog
):
    database_hash = file_hash(catalog_fixture.database_path)
    media_hashes = {
        path: file_hash(path) for path in catalog_fixture.original_files
    }
    form = urlencode({"database_path": str(catalog_fixture.database_path)}).encode()
    request = Request(
        f"{settings_server}/settings",
        data=form,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )

    with caplog.at_level(logging.INFO, logger="fovea.connection"):
        with urlopen(request) as response:
            body = response.read().decode("utf-8")

    assert "Catalog is readable" in body
    assert "digikam-sqlite-v1" in body
    assert "fixture-1" in body
    assert str(catalog_fixture.database_path) not in body
    assert file_hash(catalog_fixture.database_path) == database_hash
    assert {
        path: file_hash(path) for path in catalog_fixture.original_files
    } == media_hashes
    records = [json.loads(record.message) for record in caplog.records]
    assert len(records) == 1
    assert records[0]["status"] == "readable"
    assert records[0]["photo_count"] == 7
    assert str(catalog_fixture.database_path) not in records[0].values()
    assert str(catalog_fixture.database_path) not in caplog.text


def test_settings_reports_redacted_failure(settings_server, tmp_path, caplog):
    secret_path = tmp_path / "private" / "missing-digikam4.db"
    form = urlencode({"database_path": str(secret_path)}).encode()
    request = Request(f"{settings_server}/settings", data=form)

    with caplog.at_level(logging.INFO, logger="fovea.connection"):
        with urlopen(request) as response:
            body = response.read().decode("utf-8")

    assert "Catalog could not be read" in body
    assert "not_found" in body
    assert str(secret_path) not in body
    record = json.loads(caplog.records[-1].message)
    assert record["status"] == "error"
    assert record["category"] == "not_found"
    assert str(secret_path) not in caplog.text


def test_unknown_route_returns_not_found(settings_server):
    with pytest.raises(HTTPError) as error:
        urlopen(f"{settings_server}/unknown")

    assert error.value.code == 404


def analysis_request(settings_server, action, token, **values):
    if action in {"enable_provider", "disable_provider"}:
        values.setdefault("capability", "caption")
    if action != "choose_collection":
        values["action"] = action
    return Request(
        f"{settings_server}/settings",
        data=urlencode({"csrf_token": token, **values}, doseq=True).encode(),
        headers={"Origin": settings_server},
    )


def select_catalog(settings_server, database_path):
    with urlopen(Request(
        f"{settings_server}/settings",
        data=urlencode({"database_path": str(database_path)}).encode(),
    )) as response:
        return response.read().decode()


def form_token(body, name):
    return re.search(fr'name="{name}" value="([^"]+)"', body).group(1)


def test_settings_enables_and_runs_catalog_analysis_without_a_terminal(
    settings_server, caption_catalog, monkeypatch, enabled_caption_configuration,
):
    with sqlite3.connect(caption_catalog.database_path) as connection:
        connection.execute(
            "INSERT INTO AlbumRoots (id, label, identifier, specificPath) "
            "VALUES (2, 'Offline', 'volumeid:?uuid=unknown', '/')"
        )
        connection.execute("INSERT INTO Albums (id, albumRoot, relativePath) VALUES (5, 2, '/Off')")
    start = Mock(return_value=True)
    monkeypatch.setattr(web.AnalysisController, "start", start)
    body = select_catalog(settings_server, caption_catalog.database_path)
    token = form_token(body, "csrf_token")
    catalog_token = form_token(body, "catalog_token")
    assert 'name="album_id" value="3" disabled' in body
    assert "/Trips/Day" in body
    assert 'value="run_analysis" disabled' in body
    with urlopen(analysis_request(settings_server, "enable_provider", token)) as response:
        body = response.read().decode()
    assert "Disable Florence analysis" in body
    assert 'name="overwrite_existing" value="yes"\n' in body
    assert ".fovea/runs/" in body
    assert "location ready" in body
    assert 'value="run_analysis" disabled' not in body
    assert 'value="run_analysis" formnovalidate' in body
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=catalog_token,
    )) as response:
        assert "Select at least one album to analyze." in response.read().decode()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=catalog_token, album_id="2",
    )) as response:
        body = response.read().decode()
    assert "confirm it is closed" in body
    assert "Action needed:" in body[body.index('id="analysis-run"'):]
    start.assert_not_called()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=catalog_token,
        catalog_closed="yes", album_id=["2", "4"],
    )):
        pass
    start.assert_called_once_with(
        caption_catalog.database_path, dict(caption_catalog.config.album_root_paths),
        enabled_caption_configuration, album_ids=(4, 2), overwrite_existing=False,
    )
    start.reset_mock()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=catalog_token,
        catalog_closed="yes", album_id=["2", "4"], overwrite_existing="yes",
    )):
        pass
    assert start.call_args.kwargs["overwrite_existing"] is True
    with urlopen(f"{settings_server}/settings") as response:
        assert "Catalog is readable" in response.read().decode()


def test_analysis_controls_reject_cross_origin_posts(settings_server, monkeypatch):
    start = Mock()
    monkeypatch.setattr(web.AnalysisController, "start", start)
    with pytest.raises(HTTPError) as error:
        urlopen(analysis_request(settings_server, "run_analysis", "wrong-token"))
    assert error.value.code == 403
    start.assert_not_called()


def test_unresolved_collection_can_be_supplied_on_settings(
    settings_server, caption_catalog, monkeypatch,
):
    with sqlite3.connect(caption_catalog.database_path) as connection:
        connection.execute("UPDATE AlbumRoots SET identifier='volumeid:?uuid=unknown'")
    start = Mock(return_value=True)
    monkeypatch.setattr(web.AnalysisController, "start", start)
    body = select_catalog(settings_server, caption_catalog.database_path)
    token = form_token(body, "csrf_token")
    selection = {
        "catalog_token": form_token(body, "catalog_token"),
        "album_id": "2",
        "catalog_closed": "yes",
    }
    with urlopen(analysis_request(settings_server, "enable_provider", token)) as response:
        assert 'name="root_1"' in response.read().decode()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, root_1="/missing/collection & photos", **selection,
    )) as response:
        body = response.read().decode()
    assert 'value="/missing/collection &amp; photos"' in body
    assert 'name="catalog_closed" value="yes" required checked' in body
    assert 'name="album_id" value="2" checked' in body
    feedback = body[body.index('id="analysis-run"'):]
    assert 'role="alert"' in feedback
    assert "Choose an accessible collection folder for Collection 1: Fixture." in feedback
    assert "Ready to run" not in feedback
    start.assert_not_called()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token,
        root_1=str(caption_catalog.config.album_root_paths[1]), **selection,
    )):
        pass
    start.assert_called_once()
    folder_picker = Mock(return_value=caption_catalog.config.album_root_paths[1])
    monkeypatch.setattr(web, "MACOS_CATALOG_PICKER_AVAILABLE", True)
    monkeypatch.setattr(web, "choose_collection_folder", folder_picker)
    with urlopen(analysis_request(
        settings_server, "choose_collection", token, choose_collection="1", **selection,
    )) as response:
        body = response.read().decode()
    assert "location ready" in body
    assert 'name="album_id" value="2" checked' in body
    folder_picker.assert_called_once_with()
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, **selection,
    )):
        pass
    assert start.call_count == 2


def test_run_analysis_rejects_unknown_albums_and_stale_catalog_selection(
    settings_server, caption_catalog, monkeypatch,
):
    start = Mock()
    monkeypatch.setattr(web.AnalysisController, "start", start)
    body = select_catalog(settings_server, caption_catalog.database_path)
    token = form_token(body, "csrf_token")
    with urlopen(analysis_request(settings_server, "enable_provider", token)):
        pass
    old_token = form_token(body, "catalog_token")
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=old_token,
        album_id="999", catalog_closed="yes",
    )) as response:
        assert "not in this catalog" in response.read().decode()

    select_catalog(settings_server, caption_catalog.database_path)
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_token=old_token,
        album_id="2", catalog_closed="yes",
    )) as response:
        assert "The selected catalog changed." in response.read().decode()
    start.assert_not_called()


def test_run_feedback_stays_anchored_until_analysis_finishes(
    settings_server, caption_catalog, monkeypatch,
):
    status = {"state": "idle", "message": "Ready to run."}

    def start(*args, **kwargs):
        status.update(state="installing", message="Preparing the isolated Florence runtime.")
        return True

    monkeypatch.setattr(web.AnalysisController, "start", start)
    monkeypatch.setattr(web.AnalysisController, "snapshot", lambda self: dict(status))
    monkeypatch.setattr(web.AnalysisController, "active", PropertyMock(
        side_effect=lambda: status["state"] in {"installing", "running"},
    ))
    body = select_catalog(settings_server, caption_catalog.database_path)
    token = form_token(body, "csrf_token")
    with urlopen(analysis_request(settings_server, "enable_provider", token)):
        pass
    with urlopen(analysis_request(
        settings_server, "run_analysis", token, catalog_closed="yes",
        catalog_token=form_token(body, "catalog_token"), album_id="2",
    )) as response:
        assert response.geturl() == f"{settings_server}/settings#analysis-run"
        assert response.headers["Refresh"] == "3; url=/settings#analysis-run"
        feedback = response.read().decode().split('id="analysis-run"', 1)[1]
    assert "Installing:" in feedback
    assert 'value="run_analysis" disabled' in feedback
    assert '<progress aria-label="Catalog analysis progress"></progress>' in feedback

    status.update(state="running", message="Analyzing photos.", total=7,
                  completed=2, skipped=1, failed=1)
    with urlopen(f"{settings_server}/settings") as response:
        assert response.headers["Refresh"] == "3; url=/settings#analysis-run"
        feedback = response.read().decode().split('id="analysis-run"', 1)[1]
    assert '<progress aria-label="Catalog analysis progress" max="7" value="4">' in feedback
    assert "4 of 7 photos processed" in feedback
    assert "2 OK · 1 failed · 1 skipped" in feedback
    status.update(state="completed", message="Finished.", completed=3, skipped=3)
    with urlopen(f"{settings_server}/settings") as response:
        assert response.headers["Refresh"] is None
        feedback = response.read().decode().split('id="analysis-run"', 1)[1]
    assert "Completed:" in feedback
    assert "7 of 7 photos processed" in feedback
    assert "3 OK · 1 failed · 3 skipped" in feedback
    assert '<progress aria-label="Catalog analysis progress" max="7" value="7">' in feedback
