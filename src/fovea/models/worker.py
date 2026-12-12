import multiprocessing
import resource
import sys
import time
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Dict, Optional

from fovea.models.contracts import (
    ModelProvider,
    ProviderOutput,
    ProviderRequest,
    ProviderSelection,
)
from fovea.models.errors import ModelProviderError, ModelProviderErrorCode
from fovea.models.results import AnalysisResult


class SupervisedInferenceWorker:
    """Run one serial inference stream in a replaceable Python process."""

    MAX_IN_FLIGHT = 1

    def __init__(
        self,
        provider: ModelProvider,
        selection: ProviderSelection,
        *,
        timeout_seconds: float,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        self.provider = provider
        self.selection = selection
        self.timeout_seconds = timeout_seconds
        self._context = multiprocessing.get_context("spawn")
        self._connection = None
        self._process = None
        self._request_lock = Lock()

    def __enter__(self) -> "SupervisedInferenceWorker":
        self.start()
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.close()

    def start(self) -> None:
        with self._request_lock:
            self._start_locked()

    def _start_locked(self) -> None:
        if self._process is not None and self._process.is_alive():
            return
        self._reset_locked(force=False)
        parent_connection, child_connection = self._context.Pipe(duplex=True)
        process = self._context.Process(
            target=_inference_process,
            args=(
                self.provider,
                self.selection,
                child_connection,
            ),
            name="fovea-inference",
        )
        process.start()
        child_connection.close()
        self._connection = parent_connection
        self._process = process

    def analyze(self, request: ProviderRequest) -> AnalysisResult:
        with self._request_lock:
            self._start_locked()
            connection = self._connection
            process = self._process
            if connection is None or process is None:
                raise RuntimeError("Inference worker did not start")
            try:
                connection.send(request.to_dict())
            except (BrokenPipeError, EOFError, OSError) as error:
                self._reset_locked(force=True)
                raise self._worker_crash_error() from error

            if not connection.poll(self.timeout_seconds):
                self._reset_locked(force=True)
                raise ModelProviderError(
                    ModelProviderErrorCode.WORKER_TIMEOUT,
                    "The inference request exceeded its timeout.",
                    "Retry the request; the worker will restart on the next attempt.",
                )

            try:
                response = connection.recv()
            except (EOFError, OSError) as error:
                self._reset_locked(force=True)
                raise self._worker_crash_error() from error

            if response.get("status") == "ok":
                return AnalysisResult.from_dict(response["result"])

            if response.get("status") != "error":
                self._reset_locked(force=True)
                raise self._worker_crash_error()

            error = response["error"]
            raise ModelProviderError(
                ModelProviderErrorCode.PROVIDER_FAILURE,
                "The provider could not complete the inference request.",
                "Check the model runtime and retry the request.",
            ) from _remote_error(error.get("exception_type"))

    @staticmethod
    def _worker_crash_error() -> ModelProviderError:
        return ModelProviderError(
            ModelProviderErrorCode.WORKER_CRASH,
            "The inference worker stopped before returning a result.",
            "Retry the request; a new worker will be started.",
        )

    def close(self) -> None:
        with self._request_lock:
            connection = self._connection
            process = self._process
            if connection is not None and process is not None and process.is_alive():
                try:
                    connection.send(None)
                except (BrokenPipeError, EOFError, OSError):
                    pass
            self._reset_locked(force=False)

    def _reset_locked(self, *, force: bool) -> None:
        connection = self._connection
        process = self._process
        self._connection = None
        self._process = None
        if connection is not None:
            connection.close()
        if process is None:
            return
        if not process.is_alive():
            process.join()
            return
        if force:
            process.terminate()
        process.join(timeout=2)
        if process.is_alive():
            process.kill()
            process.join(timeout=2)


class _RemoteProviderError(Exception):
    def __init__(self, exception_type: Optional[str]) -> None:
        super().__init__(exception_type or "UnknownProviderError")


def _remote_error(exception_type: Optional[str]) -> _RemoteProviderError:
    return _RemoteProviderError(exception_type)


def _inference_process(
    provider: ModelProvider,
    selection: ProviderSelection,
    connection,
) -> None:
    try:
        while True:
            try:
                request_data = connection.recv()
            except EOFError:
                return
            if request_data is None:
                return
            request = ProviderRequest.from_dict(request_data)
            started = time.monotonic()
            try:
                output = provider.analyze(request)
            except Exception as error:
                connection.send(
                    {
                        "status": "error",
                        "error": {
                            "category": "provider_failure",
                            "exception_type": type(error).__name__,
                        },
                    }
                )
                continue
            latency_ms = round((time.monotonic() - started) * 1000, 2)
            diagnostics: Dict[str, Any] = dict(output.diagnostics)
            diagnostics.update(
                {
                    "inference_latency_ms": latency_ms,
                    "worker_peak_rss_bytes": _peak_rss_bytes(),
                }
            )
            result = AnalysisResult.from_provider(
                request=request,
                selection=selection,
                output=ProviderOutput(
                    data=output.data,
                    diagnostics=diagnostics,
                ),
                analyzed_at=datetime.now(timezone.utc),
            )
            connection.send(
                {
                    "status": "ok",
                    "result": result.to_dict(),
                }
            )
    finally:
        connection.close()


def _peak_rss_bytes() -> int:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return int(usage)
    return int(usage * 1024)
