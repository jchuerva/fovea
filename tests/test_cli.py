import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

from conftest import file_hash
from fovea import cli, workflow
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
        "--config", str(cli_state[1]), "--database", str(fixture.database_path),
        "--album-id", "4", *options,
    ]


def result_file(cli_state, image_id=16):
    path, = (cli_state[0] / "runs").glob(f"*/image-{image_id}.json")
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
    args = generation_args(caption_catalog, cli_state)
    assert cli.main(["run", *args]) == 0
    both_off = ["--enable-florence", "--caption", "off", "--tags", "off"]
    assert cli.main(["analyze", *args, *both_off]) == 0
    assert not analyzer.starts
    assert not (cli_state[0] / "runs").exists()


def test_run_never_auto_approves_analyzed_output(caption_catalog, cli_state, monkeypatch, capsys):
    analyzer = FakeAnalyzer(monkeypatch)
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
    assert cli.main(["analyze", *args]) == 0
    path = result_file(cli_state)
    initial = path.read_bytes()
    assert load_record(path)["approved"] == {"caption": None, "tags": None}
    assert cli.main(["run", *args]) == 0
    assert path.read_bytes() == initial
    assert default_caption(caption_catalog) == ""
    assert analyzer.starts == 1 and analyzer.requests == ["caption", "tags"]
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
    args = generation_args(
        caption_catalog, cli_state, "--enable-florence", "--caption", "replace", "--tags", "off",
    )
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
    apply = ["apply", "--run", path.parent.name]
    assert cli.main([*apply, "--database", str(other)]) == 1
    assert default_caption(caption_catalog) == "Old"
    assert cli.main(apply) == 0
    assert default_caption(caption_catalog) == "Reviewed caption"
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
    args = generation_args(caption_catalog, cli_state, "--enable-florence", "--tags", "off")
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

    assert cli.main(["apply", "--run", path.parent.name]) == 0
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
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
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
    args = generation_args(caption_catalog, cli_state, "--enable-florence")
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
    args = generation_args(caption_catalog, cli_state, "--enable-florence", "--tags", "off")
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
