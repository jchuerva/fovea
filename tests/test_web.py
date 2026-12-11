import json
import logging
import subprocess
import threading
from pathlib import Path
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from conftest import file_hash
from fovea import web
from fovea.web import create_server


@pytest.fixture
def settings_server():
    server = create_server("127.0.0.1", 0)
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
