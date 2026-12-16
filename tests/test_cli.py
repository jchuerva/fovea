import json
import os
import shutil
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

from conftest import file_hash
from fovea import cli, workflow
from fovea.catalog import application
from fovea.models import AnalysisResult, ModelProviderError, ModelProviderErrorCode, ProviderOutput
from fovea.run_store import load_record
from fovea.runtime import SELECTION


@pytest.fixture
def cli_state(tmp_path, monkeypatch):
    state = tmp_path / "state"
    monkeypatch.setattr(cli, "STATE_DIRECTORY", state)
    config = tmp_path / "empty.yaml"
    config.write_text("{}\n")
    return state, config


def generation_args(fixture, cli_state, *options):
    return [
        "--config", str(cli_state[1]), *options,
        str(fixture.config.album_root_paths[1] / "Other" / "other.jpg"),
    ]


def run_args(fixture, cli_state, *options):
    return [
        "--config", str(cli_state[1]), "--database", str(fixture.database_path),
        "--album-id", "4", *options,
    ]


def result_file(cli_state):
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    return path


class FakeAnalyzer:
    def __init__(self, monkeypatch, *, on_request=None):
        self.requests = []
        self.selections = []
        self.starts = 0
        self.on_request = on_request
        monkeypatch.setattr(workflow, "florence_runtime", self.runtime)

    @contextmanager
    def runtime(self, state, directory, selection=SELECTION):
        self.starts += 1
        self.selections.append(selection)
        self.selection = selection
        yield self

    def analyze(self, request):
        name = request.capability.value
        self.requests.append(name)
        if self.on_request is not None:
            self.on_request(request)
        value = "Generated caption" if name == "caption" else ["car"]
        return AnalysisResult.from_provider(
            request, self.selection, ProviderOutput({name: value}), datetime.now(timezone.utc),
        )


def test_direct_analysis_is_catalog_free_and_deduplicates_folders_and_files(
    tmp_path, cli_state, monkeypatch,
):
    root = tmp_path / "photos"
    nested = root / "nested"
    nested.mkdir(parents=True)
    first = root / "one.JPG"
    second = nested / "two.png"
    first.write_bytes(b"one")
    second.write_bytes(b"two")
    (root / "video.mp4").write_bytes(b"video")
    analyzer = FakeAnalyzer(monkeypatch)

    def unexpected(*args, **kwargs):
        pytest.fail("direct input analysis must not access the catalog")

    monkeypatch.setattr(cli, "require_catalog", unexpected)
    monkeypatch.setattr(workflow, "select_candidates", unexpected)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(root), str(first),
    ]) == 0
    directory, = (cli_state[0] / "runs").iterdir()
    manifest = json.loads((directory / "run.json").read_text())
    assert manifest["catalog"] is None
    records = [load_record(path) for path in directory.glob("image-*.json")]
    assert len(records) == 2
    assert {record["photo"]["source_path"] for record in records} == {
        str(first.resolve()), str(second.resolve()),
    }
    assert all(set(record["photo"]) == {"source_path", "source_fingerprint"}
               for record in records)
    assert all(record["approved"]["caption"] is None for record in records)
    assert analyzer.requests == ["caption", "caption"]


def test_direct_analysis_rejects_missing_input_without_starting_runtime(
    tmp_path, cli_state, monkeypatch, capsys,
):
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", str(tmp_path / "missing"),
    ]) == 1
    assert not analyzer.starts
    assert "missing" in capsys.readouterr().err


def test_direct_analysis_accepts_explicit_file_list(tmp_path, cli_state, monkeypatch):
    sources = [tmp_path / "a.jfif", tmp_path / "b.ppm"]
    for source in sources:
        source.write_bytes(source.name.encode())
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        *(str(path) for path in sources),
    ]) == 0
    records = [
        load_record(path) for path in (cli_state[0] / "runs").glob("*/image-*.json")
    ]
    assert {record["photo"]["source_path"] for record in records} == {
        str(path.resolve()) for path in sources
    }
    assert analyzer.requests == ["caption", "caption"]


def test_direct_analysis_reports_broken_folder_entry(tmp_path, cli_state, monkeypatch):
    root = tmp_path / "photos"
    root.mkdir()
    (root / "missing.jpg").symlink_to(root / "absent.jpg")
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", str(root),
    ]) == 1
    assert not analyzer.starts


def test_direct_analysis_rejects_non_image_file(tmp_path, cli_state, monkeypatch):
    source = tmp_path / "notes.txt"
    source.write_text("not an image")
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", str(source),
    ]) == 1
    assert not analyzer.starts


def test_direct_analysis_rejects_source_edit_during_inference(tmp_path, cli_state, monkeypatch):
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"original")
    FakeAnalyzer(monkeypatch, on_request=lambda request: source.write_bytes(b"changed"))
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 1
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    assert record["generated"]["caption"] is None
    assert "changed during inference" in record["outputs"]["caption"]["error"]["message"]


def test_direct_analysis_approved_result_applies_to_exact_catalog_source(
    caption_catalog, cli_state, monkeypatch,
):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    assert cli.main(["apply", "--run", path.parent.name]) == 1
    assert default_caption(caption_catalog) == ""
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    assert default_caption(caption_catalog) == "Reviewed caption"
    assert load_record(path)["outputs"]["caption"]["receipt"]
    assert analyzer.requests == ["caption"]


def test_run_with_image_paths_analyzes_and_applies_to_catalog(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main([
        "run", "--config", str(cli_state[1]), "--database", str(caption_catalog.database_path),
        "--enable-florence", "--tags", "false", str(source.parent), str(source),
    ]) == 0

    path = result_file(cli_state)
    record = load_record(path)
    manifest = json.loads((path.parent / "run.json").read_text())
    assert manifest["command"] == "run" and manifest["catalog"] is None
    assert record["approved"]["caption"] == "Generated caption"
    assert record["outputs"]["caption"]["receipt"]
    assert default_caption(caption_catalog) == "Generated caption"
    assert list(path.parent.glob("*.backup.db"))
    assert analyzer.requests == ["caption"]
    output = capsys.readouterr().out
    assert "1 applied" in output and "0 awaiting review" in output


def test_run_rejects_mixing_paths_with_album_selection(caption_catalog, cli_state, monkeypatch):
    analyzer = FakeAnalyzer(monkeypatch)
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    assert cli.main([
        "run", "--config", str(cli_state[1]), "--database", str(caption_catalog.database_path),
        "--album-id", "4", str(source),
    ]) == 1
    assert not analyzer.starts
    assert not (cli_state[0] / "runs").exists()


def test_direct_analysis_on_generates_and_apply_preserves_existing_caption(
    caption_catalog, cli_state, monkeypatch,
):
    source = caption_catalog.config.album_root_paths[1] / "Trips" / "morning.jpg"
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    assert record["generated"]["caption"] == "Generated caption"
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    with closing(sqlite3.connect(caption_catalog.database_path)) as connection:
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=10 AND type=1"
        ).fetchone()[0] == "Keep my caption"
    assert not list(path.parent.glob("*.backup.db"))


def test_direct_replace_does_not_overwrite_unknown_caption(caption_catalog, cli_state, monkeypatch):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    with sqlite3.connect(caption_catalog.database_path) as connection:
        connection.execute("UPDATE ImageComments SET comment='Manual' WHERE imageid=16")
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    record["outputs"]["caption"]["policy"] = "replace"
    manifest_path = path.parent / "run.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["settings"]["outputs"]["caption"] = "replace"
    workflow.save_json(manifest_path, manifest)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    before = file_hash(caption_catalog.database_path)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 1
    assert file_hash(caption_catalog.database_path) == before
    assert default_caption(caption_catalog) == "Manual"
    assert not list(path.parent.glob("*.backup.db"))
    assert "application_catalog" not in json.loads((path.parent / "run.json").read_text())


def test_direct_run_cannot_be_rebound_to_another_catalog(
    caption_catalog, cli_state, monkeypatch, tmp_path,
):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed"
    workflow.save_json(path, record)
    other = tmp_path / "other.db"
    shutil.copyfile(caption_catalog.database_path, other)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    before = file_hash(other)
    assert cli.main(["apply", "--run", path.parent.name, "--database", str(other)]) == 1
    assert file_hash(other) == before


def test_direct_run_binds_only_after_an_eligible_target_is_found(
    caption_catalog, cli_state, monkeypatch, tmp_path,
):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    manifest_path = path.parent / "run.json"
    other = tmp_path / "other.db"
    shutil.copyfile(caption_catalog.database_path, other)
    with sqlite3.connect(other) as connection:
        connection.execute("DELETE FROM Images WHERE id=16")
    assert cli.main(["apply", "--run", path.parent.name, "--database", str(other)]) == 0
    assert "application_catalog" not in json.loads(manifest_path.read_text())
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed"
    workflow.save_json(path, record)
    assert cli.main(["apply", "--run", path.parent.name, "--database", str(other)]) == 1
    assert "application_catalog" not in json.loads(manifest_path.read_text())
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    assert default_caption(caption_catalog) == "Reviewed"


def test_direct_replay_after_write_before_receipt(caption_catalog, cli_state, monkeypatch):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed"
    workflow.save_json(path, record)
    save = workflow.save_json

    def fail_receipt(result_path, data):
        if result_path == path and data["outputs"]["caption"].get("receipt"):
            raise OSError("interrupted before receipt")
        save(result_path, data)

    monkeypatch.setattr(workflow, "save_json", fail_receipt)
    args = ["apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path)]
    assert cli.main(args) == 1
    assert default_caption(caption_catalog) == "Reviewed"
    monkeypatch.setattr(workflow, "save_json", save)
    before = file_hash(caption_catalog.database_path)
    assert cli.main(args) == 0
    assert file_hash(caption_catalog.database_path) == before
    assert load_record(path)["outputs"]["caption"]["receipt"]


@pytest.mark.parametrize("problem", ["changed", "missing", "moved", "not-cataloged", "ambiguous"])
def test_direct_apply_rejects_unidentifiable_sources_without_writes(
    caption_catalog, cli_state, monkeypatch, problem,
):
    source = caption_catalog.config.album_root_paths[1] / "Other" / "other.jpg"
    FakeAnalyzer(monkeypatch)
    assert cli.main([
        "analyze", "--config", str(cli_state[1]), "--enable-florence", "--tags", "false",
        str(source),
    ]) == 0
    path, = (cli_state[0] / "runs").glob("*/image-*.json")
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    if problem == "changed":
        source.write_bytes(b"changed")
    elif problem == "missing":
        source.unlink()
    elif problem == "moved":
        source.rename(source.with_name("renamed.jpg"))
    else:
        with sqlite3.connect(caption_catalog.database_path) as connection:
            if problem == "not-cataloged":
                connection.execute("DELETE FROM Images WHERE id=16")
            else:
                connection.execute(
                    "INSERT INTO Images (id, album, name, status, category, uniqueHash) "
                    "VALUES (99, 4, 'other.jpg', 1, 1, 'duplicate')"
                )
    before = file_hash(caption_catalog.database_path)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 1
    assert file_hash(caption_catalog.database_path) == before
    assert not list(path.parent.glob("*.backup.db"))


def default_caption(fixture, image_id=16):
    with closing(sqlite3.connect(fixture.database_path)) as connection:
        return connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=? AND type=1 "
            "AND language='x-default'", (image_id,),
        ).fetchone()[0]


def test_disabled_and_off_outputs_require_no_runtime_or_run(
    caption_catalog, cli_state, monkeypatch,
):
    analyzer = FakeAnalyzer(monkeypatch)
    assert cli.main(["run", *run_args(caption_catalog, cli_state)]) == 0
    both_off = ["--enable-florence", "--caption", "false", "--tags", "false"]
    assert cli.main(["analyze", *generation_args(caption_catalog, cli_state, *both_off)]) == 0
    assert not analyzer.starts
    assert not (cli_state[0] / "runs").exists()


def test_catalog_run_does_not_consume_direct_input_review_file(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["analyze", *args]) == 0
    path = result_file(cli_state)
    initial = path.read_bytes()
    assert load_record(path)["approved"] == {"caption": None, "tags": None}
    assert cli.main(["run", *run_args(caption_catalog, cli_state, "--enable-florence")]) == 0
    assert path.read_bytes() == initial
    assert default_caption(caption_catalog) == "Generated caption"
    assert analyzer.starts == 2 and analyzer.requests == ["caption", "tags"] * 2
    output = capsys.readouterr().out
    assert "1 of 1 photos analyzed" in output and "\r" not in output
    assert "2 awaiting review" in output
    assert not list(path.parent.glob("*.backup.db"))


def test_apply_uses_saved_policy_without_settings_or_runtime(
    caption_catalog, cli_state, monkeypatch, tmp_path,
):
    analyzer = FakeAnalyzer(monkeypatch)
    with closing(sqlite3.connect(caption_catalog.database_path)) as connection, connection:
        connection.execute("UPDATE ImageComments SET comment='Old' WHERE imageid=16")
    args = generation_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    assert cli.main(["analyze", *args]) == 0
    path = result_file(cli_state)
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    cli_state[1].write_text("not valid YAML: [")

    def unexpected(*args):
        pytest.fail("apply must not read settings or prepare a runtime")

    monkeypatch.setattr(cli, "load_settings", unexpected)
    monkeypatch.setattr(workflow, "florence_runtime", unexpected)
    other = tmp_path / "other.db"
    other.touch()
    apply = [
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]
    assert cli.main([*apply[:-1], str(other)]) == 1
    assert default_caption(caption_catalog) == "Old"
    assert cli.main(apply) == 0
    assert default_caption(caption_catalog) == "Old"
    assert analyzer.requests == ["caption"]


def test_failure_in_one_request_retains_the_other_output(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    def fail_tags(request):
        if request.capability.value == "tags":
            raise ModelProviderError(ModelProviderErrorCode.WORKER_TIMEOUT, "Timeout", "Retry")

    analyzer = FakeAnalyzer(monkeypatch, on_request=fail_tags)
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["analyze", *args]) == 1
    path = result_file(cli_state)
    record = load_record(path)
    assert analyzer.starts == 1
    assert record["generated"] == {"caption": "Generated caption", "tags": None}
    assert record["outputs"]["tags"]["error"]["stage"] == "inference"
    assert path.name in capsys.readouterr().out


def test_source_edit_during_inference_rejects_generated_output(
    caption_catalog, cli_state, monkeypatch,
):
    def change_source(request):
        Path(request.source_path).write_bytes(b"changed")

    FakeAnalyzer(monkeypatch, on_request=change_source)
    args = run_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    assert cli.main(["run", *args]) == 1
    path = result_file(cli_state)
    record = load_record(path)
    assert record["generated"]["caption"] is None
    assert "changed during inference" in record["outputs"]["caption"]["error"]["message"]
    assert default_caption(caption_catalog) == ""
    assert not list(path.parent.glob("*.backup.db"))


def test_analyze_edit_tags_then_apply_preserves_caption_and_originals(
    caption_catalog, cli_state, monkeypatch,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
    catalog_before = file_hash(caption_catalog.database_path)
    originals = {path: file_hash(path) for path in caption_catalog.original_files}
    assert cli.main(["analyze", *args]) == 0
    assert file_hash(caption_catalog.database_path) == catalog_before
    path = result_file(cli_state)
    record = load_record(path)
    record["approved"]["tags"] = ["vehicle"]
    workflow.save_json(path, record)

    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    restored = load_record(path)
    assert restored["generated"] == {"caption": "Generated caption", "tags": ["car"]}
    assert restored["outputs"]["tags"]["receipt"]
    assert "receipt" not in restored["outputs"]["caption"]
    assert default_caption(caption_catalog) == ""
    assert analyzer.starts == 1 and analyzer.requests == ["caption", "tags"]
    with closing(sqlite3.connect(caption_catalog.database_path)) as connection:
        applied_tags = connection.execute("""
            SELECT child.name FROM ImageTags it JOIN Tags child ON child.id=it.tagid
            WHERE it.imageid=16 ORDER BY child.name
        """).fetchall()
        assert applied_tags == [("car",), ("tags_applied",), ("vehicle",)]
    assert {path: file_hash(path) for path in originals} == originals


def test_automatic_run_applies_both_outputs_and_missing_mode_skips_completed_photo(
    caption_catalog, cli_state, monkeypatch,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = run_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["run", *args]) == 0
    path = result_file(cli_state)
    record = load_record(path)
    assert record["approved"] == record["generated"]
    assert all(state.get("receipt") for state in record["outputs"].values())
    assert default_caption(caption_catalog) == "Generated caption"
    backup, = path.parent.glob("*.backup.db")
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert connection.execute(
            "SELECT comment FROM ImageComments WHERE imageid=16 AND type=1"
        ).fetchone()[0] == ""
    assert cli.main(["run", *args]) == 0
    assert analyzer.requests == ["caption", "tags"] and analyzer.starts == 1
    assert list((cli_state[0] / "runs").iterdir()) == [path.parent]


def test_persistent_write_failure_stops_generation_and_approved_result_can_retry(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    analyzer = FakeAnalyzer(monkeypatch)
    db = caption_catalog.database_path
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("""
            CREATE TRIGGER fail_caption BEFORE UPDATE ON ImageComments
            WHEN NEW.imageid=16 BEGIN SELECT RAISE(ABORT, 'cannot write caption'); END
        """)
    args = run_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["run", *args]) == 1
    path = result_file(cli_state)
    record = load_record(path)
    assert record["outputs"]["caption"]["error"]["stage"] == "application"
    assert record["approved"]["caption"] == "Generated caption"
    assert record["generated"]["tags"] is None
    assert analyzer.requests == ["caption"]
    assert "1 pending application" in capsys.readouterr().out
    with closing(sqlite3.connect(db)) as connection, connection:
        connection.execute("DROP TRIGGER fail_caption")

    assert cli.main(["apply", "--run", path.parent.name]) == 0
    assert default_caption(caption_catalog) == "Generated caption"
    assert analyzer.requests == ["caption"] and analyzer.starts == 1
    assert "error" not in load_record(path)["outputs"]["caption"]


@pytest.mark.parametrize("retry_with", ["apply", "run"])
def test_replay_after_catalog_commit_before_receipt_does_not_write_again(
    caption_catalog, cli_state, monkeypatch, retry_with,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = run_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    save = workflow.save_json

    def fail_receipt(path, data):
        if data["outputs"]["caption"].get("receipt"):
            raise OSError("interrupted before receipt")
        save(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(workflow, "save_json", fail_receipt)
        assert cli.main(["run", *args]) == 1
    path = result_file(cli_state)
    state = load_record(path)["outputs"]["caption"]
    assert state["prepared"]["value"] == "Generated caption" and "receipt" not in state
    assert default_caption(caption_catalog) == "Generated caption"
    committed = file_hash(caption_catalog.database_path)

    retry = ["apply", "--run", path.parent.name] if retry_with == "apply" else ["run", *args]
    assert cli.main(retry) == 0
    assert load_record(path)["outputs"]["caption"]["receipt"]
    assert file_hash(caption_catalog.database_path) == committed
    assert len(list((cli_state[0] / "runs").glob("*/*.backup.db"))) == 1
    assert analyzer.requests == ["caption"] and analyzer.starts == 1


def test_unknown_model_is_rejected_before_setup(caption_catalog, cli_state, monkeypatch, capsys):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(caption_catalog, cli_state, "--enable-florence", "--model", "other/m")
    assert cli.main(["analyze", *args]) == 1
    assert "Unsupported Florence model" in capsys.readouterr().err
    assert not analyzer.starts and not (cli_state[0] / "runs").exists()


def test_selected_model_is_recorded_and_results_are_not_reused_across_models(
    caption_catalog, cli_state, monkeypatch,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["analyze", *args]) == 0
    assert cli.main(["analyze", *args, "--model", "microsoft/Florence-2-large-ft"]) == 0
    manifests = [
        json.loads(path.read_text())["model"]
        for path in sorted((cli_state[0] / "runs").glob("*/run.json"))
    ]
    assert {item["id"]: item["revision"] for item in manifests} == {
        "microsoft/Florence-2-base-ft": "f6c1a25888ffc1d945ee8a1a77ac833c7303d46e",
        "microsoft/Florence-2-large-ft": "4a12a2b54b7016a48a22037fbd62da90cd566f2a",
    }
    assert [item.model_id for item in analyzer.selections] == [
        "microsoft/Florence-2-base-ft", "microsoft/Florence-2-large-ft",
    ]
    assert analyzer.requests == ["caption", "tags"] * 2


def catalog_dump(path):
    with closing(sqlite3.connect(path)) as connection:
        return {
            table: connection.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
            for table in ("ImageComments", "Tags", "ImageTags", "TagsTree", "Images")
        }


def analyzed_record(fixture, cli_state, monkeypatch, *options):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(fixture, cli_state, "--enable-florence", *options)
    assert cli.main(["analyze", *args]) == 0
    return analyzer, args, result_file(cli_state)


def test_backup_is_consistent_and_restores_original_metadata(
    caption_catalog, cli_state, monkeypatch, tmp_path,
):
    original_metadata = catalog_dump(caption_catalog.database_path)
    originals = {path: file_hash(path) for path in caption_catalog.original_files}
    FakeAnalyzer(monkeypatch)
    assert cli.main(["run", *run_args(caption_catalog, cli_state, "--enable-florence")]) == 0
    assert catalog_dump(caption_catalog.database_path) != original_metadata
    backup, = result_file(cli_state).parent.glob("*.backup.db")
    with closing(sqlite3.connect(backup)) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    restored = tmp_path / "restore" / "digikam4.db"
    restored.parent.mkdir()
    shutil.copy(backup, restored)
    assert catalog_dump(restored) == original_metadata
    assert {path: file_hash(path) for path in originals} == originals


def test_failed_backup_is_reported_and_leaves_catalog_unwritten(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    FakeAnalyzer(monkeypatch)

    def fail_backup(database, backup):
        raise OSError("backup disk full")

    before = file_hash(caption_catalog.database_path)
    args = run_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    with monkeypatch.context() as patch:
        patch.setattr(application, "backup_catalog", fail_backup)
        assert cli.main(["run", *args]) == 1
    assert file_hash(caption_catalog.database_path) == before
    path = result_file(cli_state)
    state = load_record(path)["outputs"]["caption"]
    assert state["error"]["stage"] == "application"
    assert "backup disk full" in state["error"]["message"]
    assert "receipt" not in state
    output = capsys.readouterr().out
    assert "1 pending application" in output and "Failures: 1" in output
    assert not list(path.parent.glob("*.backup.db"))

    assert cli.main(["apply", "--run", path.parent.name]) == 0
    assert default_caption(caption_catalog) == "Generated caption"


def test_failed_json_write_is_reported_and_blocks_the_catalog_write(
    caption_catalog, cli_state, monkeypatch, capsys,
):
    _, args, path = analyzed_record(caption_catalog, cli_state, monkeypatch, "--tags", "false")
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    before = file_hash(caption_catalog.database_path)

    def fail_save(path, data):
        raise OSError("disk full")

    monkeypatch.setattr(workflow, "save_json", fail_save)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 1
    captured = capsys.readouterr()
    assert "Persistence failed" in captured.err and "disk full" in captured.err
    assert "1 applied" not in captured.out
    assert file_hash(caption_catalog.database_path) == before
    assert "prepared" not in load_record(path)["outputs"]["caption"]
    assert not list(path.parent.glob("*.backup.db"))


@pytest.mark.parametrize("damage", [
    "truncated", "invalid-tag", "approval-without-generation", "wrong-schema", "wrong-filename",
])
def test_malformed_review_record_is_reported_and_not_applied(
    caption_catalog, cli_state, monkeypatch, capsys, damage,
):
    _, _, path = analyzed_record(caption_catalog, cli_state, monkeypatch)
    record = load_record(path)
    record["approved"] = {"caption": "Approved caption", "tags": ["vehicle"]}
    if damage == "invalid-tag":
        record["approved"]["tags"] = ["bad/label"]
    elif damage == "approval-without-generation":
        record["generated"]["caption"] = None
    elif damage == "wrong-schema":
        record["schema"] = "unknown"
    if damage == "truncated":
        path.write_text(json.dumps(record)[:40])
    elif damage == "wrong-filename":
        path.rename(path.with_name("image-99.json"))
        path = path.with_name("image-99.json")
        path.write_text(json.dumps(record))
    else:
        path.write_text(json.dumps(record))
    before = file_hash(caption_catalog.database_path)
    capsys.readouterr()

    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 1
    captured = capsys.readouterr()
    assert "result file" in captured.err and "0 applied" in captured.out
    assert "Failures: 1" in captured.out
    assert file_hash(caption_catalog.database_path) == before
    assert not list(path.parent.glob("*.backup.db"))


@pytest.mark.parametrize("retry_with", ["apply", "run"])
def test_stop_after_preparation_replays_without_inference_or_overwriting_newer_metadata(
    caption_catalog, cli_state, monkeypatch, retry_with, capsys,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = run_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    with monkeypatch.context() as patch:
        def interrupted(self, *arguments, **options):
            raise KeyboardInterrupt

        patch.setattr(workflow.CatalogApplication, "apply", interrupted)
        assert cli.main(["run", *args]) == 130
    path = result_file(cli_state)
    state = load_record(path)["outputs"]["caption"]
    assert state["prepared"]["value"] == "Generated caption" and "receipt" not in state
    assert default_caption(caption_catalog) == ""

    with closing(sqlite3.connect(caption_catalog.database_path)) as connection, connection:
        connection.execute("UPDATE ImageComments SET comment='Newer manual' WHERE imageid=16")
    newer = file_hash(caption_catalog.database_path)
    retry = ["apply", "--run", path.parent.name] if retry_with == "apply" else ["run", *args]
    capsys.readouterr()
    assert cli.main(retry) == 1
    assert "caption changed" in capsys.readouterr().out
    assert default_caption(caption_catalog) == "Newer manual"
    assert file_hash(caption_catalog.database_path) == newer
    assert "receipt" not in load_record(path)["outputs"]["caption"]
    assert analyzer.requests == ["caption"] and analyzer.starts == 1


@pytest.mark.parametrize("retry_with", ["apply", "run"])
def test_stop_after_preparation_replay_applies_once_without_repeating_inference(
    caption_catalog, cli_state, monkeypatch, retry_with,
):
    analyzer = FakeAnalyzer(monkeypatch)
    args = run_args(caption_catalog, cli_state, "--enable-florence", "--tags", "false")
    with monkeypatch.context() as patch:
        def interrupted(self, *arguments, **options):
            raise KeyboardInterrupt

        patch.setattr(workflow.CatalogApplication, "apply", interrupted)
        assert cli.main(["run", *args]) == 130
    path = result_file(cli_state)
    retry = ["apply", "--run", path.parent.name] if retry_with == "apply" else ["run", *args]
    assert cli.main(retry) == 0
    assert default_caption(caption_catalog) == "Generated caption"
    assert load_record(path)["outputs"]["caption"]["receipt"]
    assert analyzer.requests == ["caption"] and analyzer.starts == 1


def test_replaced_catalog_blocks_apply_without_touching_either_file(
    caption_catalog, cli_state, monkeypatch, tmp_path,
):
    _, _, path = analyzed_record(caption_catalog, cli_state, monkeypatch)
    record = load_record(path)
    record["approved"]["caption"] = "Reviewed caption"
    workflow.save_json(path, record)
    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 0
    record = load_record(path)
    record["approved"]["tags"] = ["car"]
    workflow.save_json(path, record)
    backups_before = {
        backup: file_hash(backup) for backup in path.parent.glob("*.backup.db")
    }
    database = caption_catalog.database_path
    replacement = tmp_path / "replacement.db"
    shutil.copy(database, replacement)
    old_inode = database.stat().st_ino
    os.replace(replacement, database)
    assert database.stat().st_ino != old_inode
    before = file_hash(database)

    assert cli.main([
        "apply", "--run", path.parent.name, "--database", str(caption_catalog.database_path),
    ]) == 1
    assert file_hash(database) == before
    assert default_caption(caption_catalog) == "Reviewed caption"
    assert {
        backup: file_hash(backup) for backup in path.parent.glob("*.backup.db")
    } == backups_before
