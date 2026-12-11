from pathlib import Path


def test_fixture_stays_in_temporary_directory(catalog_fixture, tmp_path):
    assert Path(catalog_fixture.database_path).is_relative_to(tmp_path)
    assert Path(catalog_fixture.album_root).is_relative_to(tmp_path)
    assert catalog_fixture.database_path.is_file()
    assert len(catalog_fixture.original_files) == 6


def test_fixture_hashes_are_stable(catalog_fixture):
    from conftest import file_hash

    first = {path: file_hash(path) for path in catalog_fixture.original_files}
    second = {path: file_hash(path) for path in catalog_fixture.original_files}

    assert first == second
    assert all(len(value) == 64 for value in first.values())
