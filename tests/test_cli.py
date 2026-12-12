import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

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
        self.starts = 0
        self.on_request = on_request
        monkeypatch.setattr(workflow, "florence_runtime", self.runtime)

    @contextmanager
    def runtime(self, state, directory):
        self.starts += 1
        yield self

    def analyze(self, request):
        name = request.capability.value
        self.requests.append(name)
        if self.on_request is not None:
            self.on_request(request)
        value = "Generated caption" if name == "caption" else ["car"]
        return AnalysisResult.from_provider(
            request, SELECTION, ProviderOutput({name: value}), datetime.now(timezone.utc),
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
