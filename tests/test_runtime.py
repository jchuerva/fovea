from unittest.mock import MagicMock, Mock

import pytest

from fovea import runtime


def test_install_uses_locked_dependencies_and_launches_the_isolated_python(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.shutil, "which", lambda name: "/usr/local/bin/uv")
    sync = Mock()
    process = MagicMock()
    launch = Mock(return_value=process)
    monkeypatch.setattr(runtime.subprocess, "run", sync)
    monkeypatch.setattr(runtime.subprocess, "Popen", launch)

    with runtime.florence_runtime(tmp_path, tmp_path):
        pass

    env = str(tmp_path / "florence-runtime")
    assert sync.call_args.args[0][:6] == [
        "/usr/local/bin/uv", "sync", "--locked", "--extra", "florence", "--no-dev",
    ]
    assert sync.call_args.kwargs["env"]["UV_PROJECT_ENVIRONMENT"] == env
    assert launch.call_args.args[0] == [
        f"{env}/bin/python", "-m", "fovea.runtime", runtime.SELECTION.model_id,
    ]


def test_missing_uv_does_not_launch_a_runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(runtime.shutil, "which", lambda name: None)
    launch = Mock()
    monkeypatch.setattr(runtime.subprocess, "Popen", launch)
    with pytest.raises(RuntimeError, match="Install uv"), runtime.florence_runtime(
        tmp_path, tmp_path,
    ):
        pytest.fail("No runtime is available")
    launch.assert_not_called()
