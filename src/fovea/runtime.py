import json
import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Protocol

from fovea.config import PROJECT_DIRECTORY
from fovea.models import (
    AnalysisResult, ModelProviderError, ModelProviderErrorCode, ProviderRequest, ProviderSelection,
    SupervisedInferenceWorker,
)
from fovea.models.florence2 import (
    FLORENCE_MODEL_ID, FLORENCE_PROVIDER_ID, Florence2CaptionProvider, florence_model,
)


def selection_for(model_id: str) -> ProviderSelection:
    model = florence_model(model_id)
    return ProviderSelection(FLORENCE_PROVIDER_ID, model.id, model.revision)


SELECTION = selection_for(FLORENCE_MODEL_ID)


class Analyzer(Protocol):
    def analyze(self, request: ProviderRequest) -> AnalysisResult:
        ...


class _RuntimeClient:
    def __init__(self, process: subprocess.Popen) -> None:
        self.process = process

    def analyze(self, request: ProviderRequest) -> AnalysisResult:
        sender, receiver = self.process.stdin, self.process.stdout
        if sender is None or receiver is None:
            raise RuntimeError("Florence runtime pipes are unavailable.")
        try:
            sender.write(json.dumps(request.to_dict()) + "\n")
            sender.flush()
            message = receiver.readline()
            if not message:
                raise EOFError("Florence runtime exited without returning a result.")
            response = json.loads(message)
        except (OSError, EOFError, ValueError) as error:
            raise RuntimeError("Florence runtime stopped. See runtime.log.") from error
        if "error" in response:
            info = response["error"]
            raise ModelProviderError(
                ModelProviderErrorCode(info["category"]), info["message"], info["action"],
            )
        return AnalysisResult.from_dict(response["result"])


@contextmanager
def florence_runtime(
    state: Path, directory: Path, selection: ProviderSelection = SELECTION,
) -> Iterator[Analyzer]:
    uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("Install uv and make sure it is on PATH before running Florence.")
    if not (PROJECT_DIRECTORY / "uv.lock").is_file():
        raise RuntimeError("Run Fovea from its source checkout to prepare Florence.")
    environment = state / "florence-runtime"
    log_path = directory / "runtime.log"
    with log_path.open("a", encoding="utf-8") as log:
        print(f"Preparing Florence runtime; log: {log_path}", flush=True)
        try:
            subprocess.run(
                [uv, "sync", "--locked", "--extra", "florence", "--no-dev",
                 "--project", str(PROJECT_DIRECTORY), "--python", sys.executable],
                env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(environment)},
                stdout=log, stderr=log, check=True, timeout=1800,
            )
        except subprocess.SubprocessError as error:
            raise RuntimeError(f"Florence setup failed. See {log_path}.") from error
        with subprocess.Popen(
            [str(environment / "bin" / "python"), "-m", "fovea.runtime", selection.model_id],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
            encoding="utf-8",
        ) as process:
            try:
                yield _RuntimeClient(process)
            finally:
                if process.stdin is not None:
                    try:
                        process.stdin.close()
                    except BrokenPipeError:
                        # A runtime crash is reported by the request that encountered it.
                        pass
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main(argv: list[str]) -> None:
    selection = selection_for(argv[0]) if argv else SELECTION
    # Reserve the pipe for protocol messages; model/worker output goes to runtime.log.
    with os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8") as replies:
        os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
        provider = Florence2CaptionProvider(selection)
        with SupervisedInferenceWorker(provider, selection, timeout_seconds=900) as worker:
            for line in sys.stdin:
                request = ProviderRequest.from_dict(json.loads(line))
                try:
                    response = {"result": worker.analyze(request).to_dict()}
                except ModelProviderError as error:
                    response = {"error": error.to_public_dict()}
                print(json.dumps(response), file=replies, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
