from pathlib import Path

import pytest

from fovea.config import Policy, load_settings, parse_args


def test_cli_only_defaults_to_disabled_whole_catalog(tmp_path):
    args = parse_args(["analyze", "--database", "/photos/digikam4.db"])
    settings = load_settings(args, default_config=tmp_path / "absent.yaml")
    assert settings.database == Path("/photos/digikam4.db")
    assert settings.album_ids is None and not settings.enabled
    assert settings.caption is settings.tags is Policy.MISSING


def test_cli_overrides_only_explicit_values_and_never_writes_yaml(tmp_path):
    config = tmp_path / "settings.yaml"
    yaml_text = (
        "catalog: {database: /photos/digikam4.db, album_ids: [7, 9]}\n"
        'florence: {enabled: true}\noutputs: {caption: "off", tags: replace}\n'
    )
    config.write_text(yaml_text)
    args = parse_args(["run", "--album-id", "5", "--album-id", "3", "--tags", "missing"])
    settings = load_settings(args, default_config=config)
    assert (settings.album_ids, settings.enabled, settings.caption, settings.tags) == (
        (5, 3), True, Policy.OFF, Policy.MISSING,
    )
    settings = load_settings(parse_args(["analyze", "--all-albums", "--disable-florence"]),
                             default_config=config)
    assert settings.album_ids is None and not settings.enabled
    assert settings.tags is Policy.REPLACE
    assert config.read_text() == yaml_text


@pytest.mark.parametrize(("text", "match"), [
    ("catalog: {database: relative.db}", "absolute path"),
    ("catalog: {album_ids: []}", "album_ids"),
    ("catalog: {album_ids: [true]}", "album_ids"),
    ("florence: {enabled: 'true'}", "boolean"),
    ("florence: {model: unknown/model}", "Only"),
    ("outputs: {tags: false}", "outputs.tags"),
    ("catalog: {unknown: true}", "catalog must"),
])
def test_invalid_settings_rejected(tmp_path, text, match):
    config = tmp_path / "settings.yaml"
    config.write_text(text)
    with pytest.raises(ValueError, match=match):
        load_settings(parse_args(["run"]), default_config=config)


def test_conflicting_album_flags_and_missing_config(tmp_path):
    with pytest.raises(SystemExit):
        parse_args(["run", "--album-id", "1", "--all-albums"])
    with pytest.raises(FileNotFoundError):
        load_settings(parse_args(["run", "--config", str(tmp_path / "absent.yaml")]))
