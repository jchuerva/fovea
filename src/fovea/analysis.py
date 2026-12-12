import argparse
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import uuid
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fovea.caption import _caption_request
from fovea.catalog import CatalogConfig, CatalogDiscovery, CatalogError
from fovea.catalog.captions import (
    backup_catalog,
    has_caption,
    validate_caption_schema,
    write_empty_caption,
)
from fovea.catalog.discovery import load_album_photos
from fovea.catalog.reader import catalog_connection
from fovea.models import (
    AnalysisCapability,
    ModelProviderError,
    ProviderConfiguration,
    ProviderRegistry,
    ProviderRouter,
    SupervisedInferenceWorker,
)
from fovea.models.florence2 import register_florence_provider

DEFAULT_STATE_DIRECTORY = Path(__file__).resolve().parents[2] / ".fovea"


def _photo_name(row) -> str:
    # Catalog-relative (album path + file name), never the absolute local path.
    album = str(row["album_relative_path"]).rstrip("/")
    return f"{album}/{row['name']}"


def _photo_details(row, roots: Dict[int, Path], source: Optional[Path]) -> Dict[str, Any]:
    # These paths are stored only in private run records, not public model output.
    return {
        "source_reference": f"fovea:catalog:image:{row['image_id']}",
        "photo": _photo_name(row),
        "file_name": row["name"],
        "album_id": row["album_id"],
        "album_path": row["album_relative_path"],
        "collection_id": row["album_root"],
        "collection_path": str(roots[row["album_root"]]),
        "source_path": str(source) if source is not None else None,
        "expected_source_path": str(
            roots[row["album_root"]] / row["album_relative_path"].lstrip("/") / row["name"]
        ),
        "file_extension": Path(row["name"]).suffix.lower(),
    }


def _exception_type(error: Exception) -> str:
    # The supervised worker chains the child's exception type name as the cause.
    cause = error.__cause__
    if cause is not None and type(cause).__name__ == "_RemoteProviderError":
        return str(cause)
    return type(cause or error).__name__


def save_json(path: Path, data: Dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as destination:
        json.dump(data, destination)
    temporary.replace(path)


def run_catalog(job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding="utf-8"))
    database_path = Path(job["database_path"])
    roots = {int(key): Path(value) for key, value in job["roots"].items()}
    album_ids = tuple(job["album_ids"])
    overwrite_existing = job.get("overwrite_existing", False)
    if not isinstance(overwrite_existing, bool):
        raise ValueError("The overwrite option must be a boolean.")
    if not album_ids:
        raise ValueError("No albums were selected for analysis.")
    progress_path = job_path.parent / "progress.json"
    progress: Dict[str, Any] = {
        "state": "running", "message": "Discovering cataloged photos.",
        "completed": 0, "skipped": 0, "failed": 0, "caption": "",
    }
    save_json(progress_path, progress)
    with catalog_connection(database_path) as connection:
        validate_caption_schema(connection)
        rows = load_album_photos(connection, album_ids)
        existing = {row["image_id"] for row in rows if has_caption(connection, row["image_id"])}
    config = CatalogConfig(database_path, roots, selected_folders=())
    discovery = CatalogDiscovery(config).discover_resolved(album_ids=album_ids)
    sources = {media.image_id: media.source_path for media in discovery.resolved_media}
    progress["total"] = len(rows)
    if not rows:
        progress.update(state="completed", message="No cataloged photos in the selected albums.")
        save_json(progress_path, progress)
        return
    progress["message"] = "Backing up the catalog before writing captions."
    save_json(progress_path, progress)
    backup_catalog(database_path, job_path.parent / "digikam4.backup.db")
    configuration = ProviderConfiguration.from_dict(job["provider_configuration"])
    registry = ProviderRegistry()
    register_florence_provider(registry)
    router = ProviderRouter(configuration, registry)
    selection = router.selection_for(AnalysisCapability.CAPTION)
    with SupervisedInferenceWorker(
        router.provider_for(AnalysisCapability.CAPTION), selection, timeout_seconds=900,
    ) as worker:
        for row in rows:
            image_id = row["image_id"]
            source = sources.get(image_id)
            details = _photo_details(row, roots, source)
            if image_id in existing and not overwrite_existing:
                progress["skipped"] += 1
                save_json(job_path.parent / f"image-{image_id}.json", {
                    **details, "status": "skipped", "reason": "existing_caption",
                })
            elif source is None:
                progress["failed"] += 1
                progress["message"] = "A cataloged photo is unavailable or outside its collection."
                save_json(job_path.parent / f"image-{image_id}.error.json", {
                    **details,
                    "status": "failed",
                    "category": "unresolved_source",
                    "message": progress["message"],
                })
            else:
                progress["message"] = (
                    "Downloading/loading Florence and analyzing photos."
                    if progress["completed"] == 0 else "Analyzing photos and saving captions."
                )
                save_json(progress_path, progress)
                try:
                    request = replace(
                        _caption_request(source),
                        source_reference=f"fovea:catalog:image:{image_id}",
                    )
                    result = worker.analyze(request)
                    # Detect edits to the file while inference was running.
                    if _caption_request(source).source_fingerprint != request.source_fingerprint:
                        raise ValueError("A source photo changed during analysis.")
                    caption = result.data.get("caption")
                    detection = worker.analyze(replace(
                        request, request_id=uuid.uuid4().hex,
                        capability=AnalysisCapability.TAGS, options={},
                    ))
                    tags = detection.data.get("tags")
                    if _caption_request(source).source_fingerprint != request.source_fingerprint:
                        raise ValueError("A source photo changed during analysis.")
                    if not isinstance(caption, str) or not caption.strip():
                        raise ValueError("The provider returned no caption.")
                    if not isinstance(tags, (list, tuple)):
                        raise ValueError("The provider returned an invalid tag list.")
                    written = write_empty_caption(
                        database_path, image_id=image_id, fingerprint=row["unique_hash"],
                        caption=caption, provider=result.provider, tags=tags,
                        album_id=row["album_id"],
                        overwrite_existing=overwrite_existing,
                    )
                    save_json(job_path.parent / f"image-{image_id}.json", {
                        **result.to_dict(), **details,
                        "data": {"caption": caption, "tags": tags},
                        "status": "written" if written else "skipped",
                    })
                    if written:
                        progress["completed"] += 1
                        progress["caption"] = str(result.data["caption"])
                    else:
                        progress["skipped"] += 1
                except (ModelProviderError, sqlite3.Error, OSError, ValueError, KeyError) as error:
                    progress["failed"] += 1
                    progress["message"] = (
                        error.message if isinstance(error, ModelProviderError)
                        else "A photo could not be analyzed. Check its format and read access."
                    )
                    save_json(job_path.parent / f"image-{image_id}.error.json", {
                        **details,
                        "status": "failed",
                        "category": (
                            error.code.value if isinstance(error, ModelProviderError)
                            else "photo_analysis_failed"
                        ),
                        "message": progress["message"],
                        # Type names only: exception messages can contain private paths.
                        "exception_type": _exception_type(error),
                    })
            save_json(progress_path, progress)
    progress["state"] = "completed"
    progress["message"] = (
        "Finished. Some photos could not be analyzed; check their format and collection access."
        if progress["failed"] else (
            "Finished. Default captions and Florence tags were replaced."
            if overwrite_existing else "Finished. Existing captions were preserved."
        )
    )
    save_json(progress_path, progress)


class AnalysisController:
    def __init__(self, state_directory: Optional[Path] = None) -> None:
        self.directory = state_directory if state_directory is not None else DEFAULT_STATE_DIRECTORY
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._process: Optional[subprocess.Popen] = None
        self._job: Optional[Path] = None
        self._closing = False
        self._status: Dict[str, Any] = {"state": "idle", "message": "Ready to run."}

    @property
    def active(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def snapshot(self) -> Dict[str, Any]:
        with self._lock:
            status = dict(self._status)
            job = self._job
        if job is not None and status["state"] == "running":
            progress = job.parent / "progress.json"
            try:
                status.update(json.loads(progress.read_text(encoding="utf-8")))
            except FileNotFoundError:
                pass
            except (OSError, ValueError):
                status.update(
                    state="error", message="The analysis progress file could not be read.",
                )
        return status

    def reset_status(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Cannot change catalog while analysis is running.")
            self._job = None
            self._status = {"state": "idle", "message": "Ready to run."}

    def start(
        self, database_path: Path, roots: Dict[int, Path], configuration: ProviderConfiguration,
        *, album_ids: Tuple[int, ...], overwrite_existing: bool = False,
    ) -> bool:
        if not album_ids:
            raise ValueError("Select at least one album to analyze.")
        if not isinstance(overwrite_existing, bool):
            raise ValueError("The overwrite option must be a boolean.")
        registry = ProviderRegistry()
        register_florence_provider(registry)
        registry.validate(configuration)
        configuration.selection_for(AnalysisCapability.CAPTION)
        with self._lock:
            if self._closing or (self._thread is not None and self._thread.is_alive()):
                return False
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            job_directory = self.directory / "runs" / uuid.uuid4().hex
            job_directory.mkdir(parents=True, mode=0o700)
            self._job = job_directory / "job.json"
            save_json(self._job, {
                "database_path": str(database_path),
                "roots": {str(key): str(value) for key, value in roots.items()},
                "album_ids": album_ids,
                "overwrite_existing": overwrite_existing,
                "provider_configuration": configuration.to_dict(),
            })
            self._status = {
                "state": "installing", "message": "Preparing the isolated Florence runtime.",
            }
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()
            return True

    def _command(self, arguments, *, environment=None, timeout=1800) -> None:
        assert self._job is not None
        with (self._job.parent / "runtime.log").open("ab") as log:
            with self._lock:
                if self._closing:
                    raise RuntimeError("Analysis is shutting down.")
                self._process = subprocess.Popen(
                    arguments, stdout=log, stderr=log, env=environment,
                )
                process = self._process
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                raise
            finally:
                with self._lock:
                    self._process = None
            if code:
                if self._job is not None:
                    progress_path = self._job.parent / "progress.json"
                    if progress_path.exists():
                        progress = json.loads(progress_path.read_text(encoding="utf-8"))
                        if progress.get("state") == "error":
                            raise RuntimeError(progress["message"])
                raise RuntimeError("The Florence runtime command failed.")

    def _run(self) -> None:
        try:
            uv = shutil.which("uv")
            if uv is None:
                raise RuntimeError("Install uv once, then start Fovea again.")
            project = Path(__file__).resolve().parents[2]
            if not (project / "uv.lock").is_file():
                raise RuntimeError("Run Fovea from its source checkout to install Florence.")
            environment = dict(os.environ)
            environment["UV_PROJECT_ENVIRONMENT"] = str(self.directory / "florence-runtime")
            self._command([
                uv, "sync", "--locked", "--extra", "florence", "--no-dev",
                "--project", str(project), "--python", sys.executable,
            ], environment=environment)
            with self._lock:
                self._status = {"state": "running", "message": "Starting catalog analysis."}
            self._command([
                str(self.directory / "florence-runtime" / "bin" / "python"),
                "-m", "fovea.analysis", "--job", str(self._job),
            ], timeout=7 * 24 * 3600)
            status = self.snapshot()
            if status["state"] not in {"completed", "error"}:
                raise RuntimeError("Analysis ended without a completion report.")
            with self._lock:
                self._status = status
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            with self._lock:
                self._status = {
                    "state": "error",
                    "message": (
                        str(error) if isinstance(error, RuntimeError)
                        else "Florence failed. Check network, disk space, catalog and access."
                    ),
                }

    def close(self) -> None:
        with self._lock:
            self._closing = True
            process = self._process
            thread = self._thread
        if process is not None and process.poll() is None:
            process.terminate()
        if thread is not None:
            thread.join(timeout=10)
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--job", required=True, type=Path)
    args = parser.parse_args()

    def terminate(signum, frame):
        raise SystemExit(1)

    signal.signal(signal.SIGTERM, terminate)
    try:
        run_catalog(args.job)
    except (CatalogError, sqlite3.Error, OSError, ValueError) as error:
        message = (
            error.message if isinstance(error, CatalogError)
            else "Analysis could not finish. Check collection access, schema and disk space."
        )
        save_json(args.job.parent / "progress.json", {"state": "error", "message": message})
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
