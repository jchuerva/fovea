import os
import sqlite3
import sys
from contextlib import ExitStack
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from uuid import uuid4

from fovea.caption import _source_fingerprint
from fovea.catalog.application import (
    ApplicationConflict,
    Candidate,
    CatalogApplication,
    intended_state,
    resolve_photo,
    select_candidates,
    source_roots,
)
from fovea.catalog.errors import CatalogError
from fovea.config import Policy, Settings
from fovea.models import AnalysisCapability, ModelProviderError, ProviderRequest
from fovea.models.florence2 import RAW_SUFFIXES
from fovea.run_store import (
    DIRECT_RESULT_SCHEMA, OUTPUTS, RunStore, Value, catalog_identity, new_direct_record,
    new_record, pending_key, save_json, valid_value,
)
from fovea.runtime import Analyzer, florence_runtime, selection_for

Record = Tuple[Path, dict]
History = Dict[tuple, List[Record]]


def model_provenance(model_id: str) -> dict:
    selection = selection_for(model_id)
    return {
        "provider": selection.provider, "id": selection.model_id, "revision": selection.revision,
    }


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Counts:
    generated: int = 0
    applied: int = 0
    review: int = 0
    pending: int = 0
    skipped: int = 0
    failures: int = 0

    def report(self) -> None:
        print(
            f"Outputs: {self.generated} generated, {self.applied} applied, "
            f"{self.review} awaiting review, {self.pending} pending application. "
            f"Skipped: {self.skipped} photos. Failures: {self.failures}."
        )


def _progress(completed: int, total: int) -> None:
    message = f"{completed} of {total} photos analyzed"
    if sys.stdout.isatty():
        width = 20
        filled = completed * width // total
        message = f"[{'#' * filled}{'-' * (width - filled)}] {message}"
    print(message, flush=True)


def _save(path: Path, record: dict) -> None:
    try:
        save_json(path, record)
    except (OSError, ValueError) as error:
        raise RuntimeError(f"Persistence failed; could not safely save {path}: {error}") from error


def _details(error: Exception) -> str:
    if isinstance(error, (CatalogError, ModelProviderError)):
        return f"{error.message} {error.action}"
    return str(error)


def _failure(
    counts: Counts, record: Record, name: str, stage: str, error: Exception, *,
    persist: bool = True,
) -> None:
    path, data = record
    photo = data["photo"]
    message = _details(error)
    label = (
        f"{photo['file_name']} (album {photo['album_id']})"
        if "id" in photo else photo["source_path"]
    )
    print(f"{stage}: {label}, {name}: {message} [{path}]")
    counts.failures += 1
    if persist:
        data["outputs"][name]["error"] = {
            "stage": stage, "category": getattr(error, "code", type(error).__name__),
            "message": message,
        }
        _save(path, data)


def _apply_output(
    application: CatalogApplication, record: Record, name: str, counts: Counts,
) -> None:
    path, data = record
    state = data["outputs"][name]
    approved = data["approved"][name]
    prepared = state.get("prepared")
    if state.get("receipt"):
        if approved is not None and approved != prepared["value"]:
            raise ApplicationConflict("A different approval was already applied; analyze again.")
        return
    if approved is None:
        if data["generated"][name] is not None:
            counts.review += 1
        return
    policy = Policy(state["policy"])
    photo, before = data["photo"], state["before"]
    if prepared is not None and approved != prepared["value"]:
        if application.apply(photo, name, policy, before, prepared, allow_write=False) is False:
            state["receipt"] = now()
            _save(path, data)
            raise ApplicationConflict("The earlier approval was already applied; analyze again.")
        prepared = None  # Still at the original before-state; no prior write to reconcile.
    if prepared is None:
        prepared = {"value": approved, "after": intended_state(name, policy, before, approved)}
        state["prepared"] = prepared
        _save(path, data)
    application.apply(photo, name, policy, before, prepared)
    state["receipt"] = now()
    state.pop("error", None)
    _save(path, data)
    counts.applied += 1


def _apply_direct_output(
    application: CatalogApplication, record: Record, name: str, counts: Counts, manifest: dict,
) -> None:
    path, data = record
    state = data["outputs"][name]
    approved = data["approved"][name]
    prepared = state.get("prepared")
    if state.get("receipt"):
        if approved is not None and approved != prepared["value"]:
            raise ApplicationConflict("A different approval was already applied; analyze again.")
        return
    if approved is None:
        if data["generated"][name] is not None:
            counts.review += 1
        return
    policy = Policy(state["policy"])
    if "before" not in state:
        binding, snapshots, eligible = application.bind_direct(data["photo"], {name: policy})
        if data.get("application", binding) != binding:
            raise ApplicationConflict("The saved direct-input catalog binding changed.")
        if name not in eligible:
            print(f"Skipped {name}: existing catalog metadata [{path}]")
            counts.skipped += 1
            return
        if name == "caption" and policy is Policy.REPLACE and any(
            str(comment or "").strip() for _, _, comment in snapshots[name]["rows"]
        ):
            raise ApplicationConflict("Cannot replace a nonempty caption of unknown ownership.")
        if manifest.get("application_catalog") is None:
            manifest["application_catalog"] = application.target
            _save(path.parent / "run.json", manifest)
        data["application"] = binding
        state["before"] = snapshots[name]
        _save(path, data)
    before = state["before"]
    binding = data["application"]
    if prepared is not None and approved != prepared["value"]:
        if application.apply_direct(
            data["photo"], binding, name, policy, before, prepared, allow_write=False,
        ) is False:
            state["receipt"] = now()
            _save(path, data)
            raise ApplicationConflict("The earlier approval was already applied; analyze again.")
        prepared = None
    if prepared is None:
        prepared = {"value": approved, "after": intended_state(name, policy, before, approved)}
        state["prepared"] = prepared
        _save(path, data)
    application.apply_direct(data["photo"], binding, name, policy, before, prepared)
    state["receipt"] = now()
    state.pop("error", None)
    _save(path, data)
    counts.applied += 1


def _try_apply(
    application: CatalogApplication, record: Record, name: str, counts: Counts, *,
    automatic: bool, manifest: Optional[dict] = None,
) -> bool:
    """Return false on a catalog-wide failure that must stop automatic generation."""
    try:
        if record[1]["schema"] == DIRECT_RESULT_SCHEMA:
            if manifest is None:
                raise ValueError("Direct-input application requires a run manifest.")
            _apply_direct_output(application, record, name, counts, manifest)
        else:
            _apply_output(application, record, name, counts)
    except ApplicationConflict as error:
        _failure(counts, record, name, "application conflict", error)
        if not record[1]["outputs"][name].get("receipt"):
            counts.pending += 1
    except (CatalogError, sqlite3.Error, OSError, ValueError) as error:
        _failure(counts, record, name, "application", error)
        counts.pending += 1
        return not automatic
    return True


def apply_run(
    store: RunStore, directory: Path, manifest: dict, counts: Counts, *, target: dict,
) -> None:
    application = CatalogApplication(target, directory)
    settings = manifest.get("settings")
    if not isinstance(settings, dict) or not isinstance(settings.get("outputs"), dict):
        raise ValueError("Run manifest has no saved output policies.")
    albums = settings.get("album_ids")
    if albums is not None and (not isinstance(albums, list) or not albums):
        raise ValueError("Run manifest has an invalid album selection.")
    if manifest["catalog"] is None:
        saved = manifest.get("application_catalog")
        if saved is not None and saved != target:
            raise ValueError("The direct-input run is already bound to another catalog.")
    for path, data in store.records(directory):
        direct = data["schema"] == DIRECT_RESULT_SCHEMA
        if direct != (manifest["catalog"] is None):
            raise ValueError(f"Result does not match its run's catalog mode: {path}")
        if (not direct and albums is not None and data["photo"]["album_id"] not in albums) or any(
            settings["outputs"].get(name) != output["policy"]
            for name, output in data["outputs"].items()
        ):
            raise ValueError(f"Result does not match its run's saved intent: {path}")
        if all(
            output.get("receipt") or data["generated"][name] is None
            for name, output in data["outputs"].items()
        ):
            counts.skipped += 1
        for name in data["outputs"]:
            _try_apply(application, (path, data), name, counts, automatic=False, manifest=manifest)


def _requests(
    candidate: Candidate, records: Dict[str, List[Record]], fingerprint: str,
    counts: Counts, *, automatic: bool,
) -> Tuple[Tuple[str, ...], Dict[str, Record]]:
    generate = []
    staged: Dict[str, Record] = {}
    completed = set()
    retry = False
    for name, history in records.items():
        matching = []
        for path, data in history:
            state = data["outputs"][name]
            unfinished = data["generated"][name] is not None and not state.get("receipt")
            if data["photo"].get("source_fingerprint") == fingerprint:
                matching.append((path, data))
            elif unfinished:
                print(f"Skipping stale {name} for {candidate.photo['file_name']}: {path}")
        pending = [
            (path, data) for path, data in matching
            if data["generated"][name] is not None and not data["outputs"][name].get("receipt")
        ]
        if len(pending) > 1:
            error = ApplicationConflict(
                "Multiple saved results match. Review them explicitly before continuing."
            )
            for record in pending:
                _failure(counts, record, name, "selection conflict", error, persist=False)
            retry = True
        elif pending:
            path, data = pending[0]
            state = data["outputs"][name]
            before = candidate.before[name]
            matches = before == state["before"] or before == (state.get("prepared") or {}).get(
                "after"
            )
            if not matches:
                error = ApplicationConflict(f"Catalog {name} changed since analysis.")
                _failure(counts, (path, data), name, "selection conflict", error, persist=False)
                counts.pending += data["approved"][name] is not None
            elif automatic and data["approved"][name] is not None:
                staged[name] = (path, data)
            elif data["approved"][name] is None:
                print(f"Awaiting review: {name} [{path}]")
                counts.review += 1
            else:
                print(f"Pending application: {name} [{path}]")
                counts.pending += 1
            retry = True
        elif name in candidate.needed:
            if matching:
                _, latest = matching[-1]
                state = latest["outputs"][name]
                if not state.get("receipt"):
                    retry = True
                elif candidate.before[name] == state["prepared"]["after"]:
                    completed.add(name)
            generate.append(name)
    return tuple(name for name in generate if not (retry and name in completed)), staged


def _infer(
    runtime: Analyzer, model: dict, name: str, source: Path, fingerprint: str,
) -> Tuple[Value, str]:
    request = ProviderRequest(
        request_id=uuid4().hex, capability=AnalysisCapability(name),
        source_reference=uuid4().hex, source_fingerprint=fingerprint, source_path=str(source),
    )
    result = runtime.analyze(request)
    value = result.data[name] if name in result.data else None
    if (
        result.capability != request.capability
        or result.source_reference != request.source_reference
        or result.source_fingerprint != fingerprint or result.provider != model["provider"]
        or result.model_id != model["id"] or result.model_revision != model["revision"]
        or not isinstance(value, (str, list)) or not valid_value(name, value)
    ):
        raise ValueError(f"Florence returned invalid {name} data or provenance.")
    return value, result.analyzed_at.isoformat()


IMAGE_SUFFIXES = RAW_SUFFIXES | {
    ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp", ".bmp", ".gif", ".heic", ".heif",
    ".jpe", ".jfif", ".pbm", ".pgm", ".ppm", ".pnm",
}


def _input_files(paths: List[Path]) -> List[Path]:
    sources = set()

    def traversal_error(error: OSError) -> None:
        raise error

    for path in paths:
        resolved = path.expanduser().resolve(strict=True)
        if resolved.is_dir():
            for root, _, names in os.walk(resolved, onerror=traversal_error):
                for name in names:
                    entry = Path(root) / name
                    if entry.suffix.lower() in IMAGE_SUFFIXES:
                        source = entry.resolve(strict=True)
                        if not source.is_file():
                            raise ValueError(f"Not a regular image file: {entry}")
                        sources.add(source)
        elif resolved.is_file():
            if resolved.suffix.lower() not in IMAGE_SUFFIXES:
                raise ValueError(f"Unsupported image file: {path}")
            sources.add(resolved)
        else:
            raise ValueError(f"Not a regular image file or directory: {path}")
    return sorted(sources)


def analyze_paths(
    settings: Settings, state: Path, paths: List[Path], counts: Counts, *,
    command: str = "analyze",
) -> Optional[Path]:
    sources = _input_files(paths)
    policies = {name: getattr(settings, name).value for name in OUTPUTS
                if getattr(settings, name) is not Policy.OFF}
    if not sources or not policies:
        counts.skipped += len(sources)
        return None
    model = model_provenance(settings.model)
    directory = RunStore(state).create({
        "catalog": None, "model": model, "started_at": now(), "command": command,
        "settings": {"outputs": policies, "enabled": settings.enabled, "model": settings.model},
    })
    print(f"Run {directory.name}: {directory}")
    _progress(0, len(sources))
    with ExitStack() as stack:
        runtime = None
        for index, source in enumerate(sources, 1):
            path = directory / f"image-{uuid4().hex}.json"
            photo = {"source_path": str(source)}
            data = new_direct_record(photo, policies)
            data["model"] = model
            try:
                photo["source_fingerprint"] = _source_fingerprint(source)
            except OSError as error:
                for name in policies:
                    _failure(counts, (path, data), name, "source", error)
                _progress(index, len(sources))
                continue
            for name in policies:
                try:
                    if not source.is_file() or _source_fingerprint(source) != photo[
                        "source_fingerprint"
                    ]:
                        raise ApplicationConflict("Source contents changed since selection.")
                    if runtime is None:
                        runtime = stack.enter_context(florence_runtime(
                            state, directory, selection_for(settings.model),
                        ))
                    value, analyzed_at = _infer(
                        runtime, model, name, source, photo["source_fingerprint"],
                    )
                    if not source.is_file() or _source_fingerprint(source) != photo[
                        "source_fingerprint"
                    ]:
                        raise ApplicationConflict("Source contents changed during inference.")
                except (ApplicationConflict, OSError) as error:
                    _failure(counts, (path, data), name, "source", error)
                    continue
                except (ModelProviderError, ValueError) as error:
                    _failure(counts, (path, data), name, "inference", error)
                    continue
                except RuntimeError as error:
                    _failure(counts, (path, data), name, "runtime", error)
                    return
                data["generated"][name] = value
                data["outputs"][name]["generated_at"] = analyzed_at
                _save(path, data)
                counts.generated += 1
                if command == "analyze":
                    counts.review += 1
            _progress(index, len(sources))
    return directory


def run_paths(
    settings: Settings, state: Path, target: dict, paths: List[Path], counts: Counts,
) -> None:
    directory = analyze_paths(settings, state, paths, counts, command="run")
    if directory is None:
        return

    store = RunStore(state)
    manifest = store.manifest(directory)
    manifest["application_catalog"] = target
    _save(directory / "run.json", manifest)
    for path, data in store.records(directory):
        changed = False
        for name in data["outputs"]:
            value = data["generated"][name]
            if value is not None:
                data["approved"][name] = value
                changed = True
        if changed:
            _save(path, data)
    apply_run(store, directory, manifest, counts, target=target)


def generate_run(
    settings: Settings, state: Path, target: dict, counts: Counts, *, automatic: bool,
) -> None:
    settings = replace(settings, database=Path(target["path"]))
    model = model_provenance(settings.model)
    candidates = select_candidates(settings)
    policies = {name: getattr(settings, name).value for name in OUTPUTS
                if getattr(settings, name) is not Policy.OFF}
    if not candidates or not policies:
        counts.skipped += len(candidates)
        return
    store = RunStore(state)
    history = store.history(target, model)
    work = []
    for candidate in candidates:
        records = {}
        for name, policy in policies.items():
            previous = history.get(pending_key(candidate.photo, name, policy), [])
            # Prepared writes can already be visible even though their local receipt is missing.
            if name in candidate.needed or (automatic and any(
                data["generated"][name] is not None and not data["outputs"][name].get("receipt")
                for _, data in previous
            )):
                records[name] = previous
        if records:
            work.append((candidate, records))
        else:
            counts.skipped += 1
    if not work:
        return

    roots = source_roots(settings.database, (item.photo["collection_id"] for item, _ in work))
    directory: Optional[Path] = None

    def current_run() -> Path:
        nonlocal directory
        if directory is None:
            directory = store.create({
                "catalog": target, "model": model, "started_at": now(),
                "command": "run" if automatic else "analyze",
                "settings": {
                    "album_ids": settings.album_ids, "outputs": policies,
                    "enabled": settings.enabled, "model": settings.model,
                },
            })
            print(f"Run {directory.name}: {directory}")
        return directory

    planned = []
    for candidate, records in work:
        photo = {**candidate.photo, "source_path": None}
        try:
            source = resolve_photo(roots, photo)
            photo["source_path"] = str(source)
            if any(records.values()):
                photo["source_fingerprint"] = _source_fingerprint(source)
        except (ApplicationConflict, OSError) as error:
            path = current_run() / f"image-{photo['id']}.json"
            data = new_record(photo, {name: policies[name] for name in records})
            data["model"] = model
            for name in records:
                _failure(counts, (path, data), name, "source", error)
            continue
        if "source_fingerprint" in photo:
            generate, staged = _requests(
                candidate, records, photo["source_fingerprint"], counts, automatic=automatic,
            )
        else:
            generate, staged = candidate.needed, {}
        if generate or staged:
            planned.append((candidate, photo, source, generate, staged))

    runtime = None
    application = None
    total = sum(bool(generate) for _, _, _, generate, _ in planned)
    completed = 0
    if total:
        _progress(0, total)
    with ExitStack() as stack:
        for candidate, photo, source, generate, staged in planned:
            if automatic and application is None:
                application = CatalogApplication(target, current_run())
            for name, record in staged.items():
                assert application is not None  # Only automatic mode stages writes.
                print(f"Resuming {name} [{record[0]}]")
                if not _try_apply(application, record, name, counts, automatic=True):
                    return
            if not generate:
                continue
            path = current_run() / f"image-{photo['id']}.json"
            data = new_record(photo, {name: policies[name] for name in generate})
            data["model"] = model
            for name in generate:
                try:
                    if resolve_photo(roots, photo) != source:
                        raise ApplicationConflict("Source contents changed since selection.")
                    fingerprint = _source_fingerprint(source)
                    if photo.setdefault("source_fingerprint", fingerprint) != fingerprint:
                        raise ApplicationConflict("Source contents changed since selection.")
                except (ApplicationConflict, OSError) as error:
                    _failure(counts, (path, data), name, "source", error)
                    continue
                if runtime is None:
                    try:
                        runtime = stack.enter_context(florence_runtime(
                            state, current_run(), selection_for(settings.model),
                        ))
                    except (OSError, RuntimeError) as error:
                        _failure(counts, (path, data), name, "setup", error)
                        return
                try:
                    value, analyzed_at = _infer(runtime, model, name, source, fingerprint)
                except (ModelProviderError, ValueError) as error:
                    _failure(counts, (path, data), name, "inference", error)
                    continue
                except (OSError, RuntimeError) as error:
                    _failure(counts, (path, data), name, "runtime", error)
                    return
                try:
                    if resolve_photo(roots, photo) != source or (
                        _source_fingerprint(source) != fingerprint
                    ):
                        raise ApplicationConflict("Source contents changed during inference.")
                except (ApplicationConflict, OSError) as error:
                    _failure(counts, (path, data), name, "source", error)
                    continue
                data["generated"][name] = value
                data["outputs"][name].update(
                    before=candidate.before[name], generated_at=analyzed_at,
                )
                _save(path, data)
                counts.generated += 1
                if application is None:
                    counts.review += 1
                else:
                    data["approved"][name] = value
                    _save(path, data)
                    if not _try_apply(application, (path, data), name, counts, automatic=True):
                        return
            completed += 1
            _progress(completed, total)


def require_catalog(path: Path, saved: Optional[dict] = None) -> dict:
    current = catalog_identity(path)
    if saved is not None and current != saved:
        raise ValueError("The saved catalog target does not match; it may have moved or changed.")
    return current
