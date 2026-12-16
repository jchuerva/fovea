from pathlib import Path

import pytest

from fovea.config import Policy, load_settings, parse_args
from fovea.models import FLORENCE_MODEL_ID


def test_analyze_requires_images_and_never_uses_catalog_settings(tmp_path):
    with pytest.raises(SystemExit):
        parse_args(["analyze"])
    args = parse_args(["analyze", "/photos/image.jpg"])
    config = tmp_path / "settings.yaml"
    config.write_text("catalog: {database: relative.db, album_ids: []}\n")
    settings = load_settings(args, default_config=config)
    assert settings.database is None and settings.album_ids is None
    assert settings.caption is settings.tags is Policy.MISSING
    with pytest.raises(SystemExit):
        parse_args(["analyze", "--database", "/photos/digikam4.db", "/photos/image.jpg"])
    with pytest.raises(SystemExit):
        parse_args(["analyze", "--album-id", "7", "/photos/image.jpg"])


def test_run_paths_ignore_yaml_album_selection(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text(
        "catalog: {database: /photos/digikam4.db, album_ids: [7]}\n"
    )
    settings = load_settings(
        parse_args(["run", "/photos/image.jpg"]),
        default_config=config,
    )
    assert settings.album_ids is None


def test_all_albums_overrides_yaml_album_selection(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text(
        "catalog: {database: /photos/digikam4.db, album_ids: [7]}\n"
    )
    settings = load_settings(
        parse_args(["run", "--all-albums"]),
        default_config=config,
    )
    assert settings.album_ids is None


def test_cli_overrides_boolean_outputs_without_writing_yaml(tmp_path):
    config = tmp_path / "settings.yaml"
    yaml_text = (
        "catalog: {database: /photos/digikam4.db, album_ids: [7, 9]}\n"
        "florence: {enabled: true}\noutputs: {caption: false, tags: true}\n"
    )
    config.write_text(yaml_text)
    args = parse_args(["run", "--album-id", "5", "--album-id", "3", "--tags", "false"])
    settings = load_settings(args, default_config=config)
    assert (settings.album_ids, settings.enabled, settings.caption, settings.tags) == (
        (5, 3), True, Policy.OFF, Policy.OFF,
    )
    direct = load_settings(
        parse_args(["analyze", "/photos/image.jpg", "--caption", "false"]),
        default_config=config,
    )
    assert direct.database is None and direct.caption is Policy.OFF
    assert direct.tags is Policy.MISSING
    assert config.read_text() == yaml_text


def test_settings_example_uses_parseable_output_switches():
    config = Path(__file__).parents[1] / "settings.example.yaml"
    settings = load_settings(
        parse_args(["analyze", "/photos/image.jpg"]),
        default_config=config,
    )
    assert settings.caption is settings.tags is Policy.MISSING


@pytest.mark.parametrize(("text", "match"), [
    ("catalog: {database: relative.db}", "absolute path"),
    ("catalog: {album_ids: []}", "album_ids"),
    ("catalog: {album_ids: [true]}", "album_ids"),
    ("florence: {enabled: 'true'}", "boolean"),
    ("florence: {model: unknown/model}", "Unsupported Florence model"),
    ("catalog: {unknown: true}", "catalog must"),
    ("outputs: {tags: 'false'}", "outputs.tags must be a boolean"),
    ("outputs: {tags: replace}", "outputs.tags must be a boolean"),
    ("outputs: {tags: on}", "outputs.tags must be a boolean"),
])
def test_invalid_run_settings_rejected(tmp_path, text, match):
    config = tmp_path / "settings.yaml"
    config.write_text(text)
    with pytest.raises(ValueError, match=match):
        load_settings(parse_args(["run", "--database", "/photos/db"]), default_config=config)


def test_catalog_run_requires_database_and_explicit_empty_selection_is_invalid():
    with pytest.raises(SystemExit):
        parse_args(["run", "--album-id", "1", "--all-albums"])
    with pytest.raises(ValueError, match="catalog.database"):
        load_settings(parse_args(["run"]))


DB = ("--database", "/d.db")
LARGE = "microsoft/Florence-2-large-ft"


def test_model_defaults_then_yaml_then_explicit_cli(tmp_path):
    config = tmp_path / "settings.yaml"
    absent = tmp_path / "absent.yaml"
    assert load_settings(parse_args(["run", *DB]), default_config=absent).model == FLORENCE_MODEL_ID
    config.write_text(f"florence: {{model: {LARGE}}}\n")
    assert load_settings(parse_args(["run", *DB]), default_config=config).model == LARGE
    args = parse_args(["run", *DB, "--model", FLORENCE_MODEL_ID])
    assert load_settings(args, default_config=config).model == FLORENCE_MODEL_ID
    assert config.read_text() == f"florence: {{model: {LARGE}}}\n"


def test_unknown_cli_model_is_rejected(tmp_path):
    args = parse_args(["run", *DB, "--model", "other/model"])
    with pytest.raises(ValueError, match="Unsupported Florence model"):
        load_settings(args, default_config=tmp_path / "a")


def test_cli_output_switches_accept_only_true_or_false(tmp_path):
    with pytest.raises(SystemExit):
        parse_args(["analyze", "--caption", "on", "/photos/image.jpg"])
    with pytest.raises(SystemExit):
        parse_args(["analyze", "--tags", "off", "/photos/image.jpg"])
    settings = load_settings(
        parse_args([
            "analyze", "--caption", "false", "--tags", "true", "/photos/image.jpg",
        ]),
        default_config=tmp_path / "missing.yaml",
    )
    assert settings.caption is Policy.OFF and settings.tags is Policy.MISSING
