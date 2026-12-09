import json
import logging
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from conftest import file_hash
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


def test_non_loopback_host_is_rejected():
    with pytest.raises(ValueError, match="loopback"):
        create_server("0.0.0.0", 0)


def test_settings_page_is_available(settings_server):
    with urlopen(f"{settings_server}/settings") as response:
        body = response.read().decode("utf-8")

    assert response.status == 200
    assert "Test catalog connection" in body
    assert "Ready to test" in body
    assert "Content-Security-Policy" in response.headers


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
