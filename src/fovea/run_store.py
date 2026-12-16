import errno
import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple, Union
from uuid import uuid4

from fovea.config import PROJECT_DIRECTORY, Policy

STATE_DIRECTORY = PROJECT_DIRECTORY / ".fovea"
RUN_SCHEMA = "fovea-photo-run-v1"
RESULT_SCHEMA = "fovea-photo-result-v1"
DIRECT_RESULT_SCHEMA = "fovea-photo-result-v2"
OUTPUT_CONTRACT = "florence-photo-v1"
OUTPUTS = ("caption", "tags")
Value = Union[str, List[str]]


def catalog_identity(path: Path) -> dict:
    path = path.resolve(strict=True)
    if not path.is_file():
        raise ValueError("The catalog must be a regular file.")
    stat = path.stat()
    return {"path": str(path), "device": stat.st_dev, "inode": stat.st_ino}


def valid_value(output: str, value: object) -> bool:
    if output == "caption":
        return isinstance(value, str) and bool(value.strip())
    return output == "tags" and isinstance(value, list) and all(
        isinstance(label, str) and label.strip() not in {"", ".", ".."}
        and not any(character in label for character in ("/", "\\", "\0"))
        for label in value
    )


def read_json(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read result file {path}: {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"Expected a JSON object in {path}.")
    return payload


def sync_directory(path: Path) -> None:
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            os.fsync(directory)
        except OSError as error:
            if error.errno not in {errno.EINVAL, errno.ENOTSUP}:
                raise
    finally:
        os.close(directory)


def save_json(path: Path, payload: dict) -> None:
    """Replace a record only after its complete contents have reached disk."""
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".fovea-", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(payload, stream, indent=2, ensure_ascii=False, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        sync_directory(path.parent)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


@contextmanager
def catalog_lock(state: Path, target: dict) -> Iterator[None]:
    directory = state / "locks"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / f"{target['device']}-{target['inode']}.lock"
    with path.open("a", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Fovea invocation is using this catalog.") from error
        yield


@contextmanager
def run_lock(state: Path, run_id: str) -> Iterator[None]:
    directory = state / "locks"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / f"run-{run_id}.lock").open("a", encoding="utf-8") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Fovea invocation is applying this run.") from error
        yield


class RunStore:
    def __init__(self, state: Path) -> None:
        self.runs = state / "runs"

    def directory(self, run_id: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}", run_id):
            raise ValueError("Invalid run ID. Use the ID printed by Fovea.")
        directory = self.runs / run_id
        if directory.is_symlink():
            raise ValueError(f"Run directory cannot be a symlink: {directory}")
        return directory

    def create(self, manifest: dict) -> Path:
        self.runs.mkdir(mode=0o700, parents=True, exist_ok=True)
        directory = self.directory(uuid4().hex)
        directory.mkdir(mode=0o700)
        save_json(directory / "run.json", {**manifest, "schema": RUN_SCHEMA})
        sync_directory(self.runs)
        sync_directory(self.runs.parent)
        return directory

    @staticmethod
    def manifest(directory: Path) -> dict:
        path = directory / "run.json"
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Run {directory.name} is missing or is a legacy run, not replayable.")
        manifest = read_json(path)
        target = manifest.get("catalog")
        model = manifest.get("model")
        if (
            manifest.get("schema") != RUN_SCHEMA
            or not (
                _valid_catalog(target)
                or (target is None and "catalog" in manifest
                    and manifest.get("command") in ("analyze", "run"))
            )
            or not isinstance(model, dict)
            or any(not isinstance(model.get(key), str) or not model[key]
                   for key in ("provider", "id", "revision"))
            or not isinstance(manifest.get("started_at", ""), str)
            or ("application_catalog" in manifest and (
                target is not None or not _valid_catalog(manifest["application_catalog"])
            ))
        ):
            raise ValueError(f"Invalid or unsupported run manifest: {path}")
        return manifest

    @staticmethod
    def records(directory: Path) -> Iterator[Tuple[Path, dict]]:
        for path in sorted(directory.glob("image-*.json")):
            if path.is_symlink():
                raise ValueError(f"Result file cannot be a symlink: {path}")
            yield path, load_record(path)

    def pending(self, target: dict, model: dict) -> Dict[tuple, List[Tuple[Path, dict]]]:
        return {
            key: staged for key, history in self.history(target, model).items()
            if (staged := [
                (path, record) for path, record in history
                if record["generated"].get(key[-2]) is not None
                and not record["outputs"][key[-2]].get("receipt")
            ])
        }

    def history(self, target: dict, model: dict) -> Dict[tuple, List[Tuple[Path, dict]]]:
        history: Dict[tuple, List[Tuple[Path, dict]]] = {}
        matching = []
        for directory in sorted(self.runs.glob("*")):
            if directory.is_symlink() or not directory.is_dir():
                continue
            if not (directory / "run.json").exists():
                continue  # Earlier web jobs have job.json, not run.json.
            manifest = self.manifest(directory)
            if (manifest["catalog"] is None or manifest["catalog"] != target
                    or manifest["model"] != model):
                continue
            matching.append((manifest.get("started_at", ""), directory))
        for _, directory in sorted(matching):
            for path, record in self.records(directory):
                for name, output in record["outputs"].items():
                    key = pending_key(record["photo"], name, output["policy"])
                    history.setdefault(key, []).append((path, record))
        return history


def pending_key(photo: dict, output: str, policy: str) -> tuple:
    return (
        photo["id"], photo["catalog_hash"], photo["album_id"], photo["collection_id"],
        photo["album_path"], photo["file_name"], output, policy,
    )


def new_record(photo: dict, policies: Dict[str, str]) -> dict:
    return {
        "schema": RESULT_SCHEMA,
        "contract": OUTPUT_CONTRACT,
        "photo": photo,
        "generated": {name: None for name in policies},
        "approved": {name: None for name in policies},
        "outputs": {name: {"policy": policy} for name, policy in policies.items()},
    }


def new_direct_record(photo: dict, policies: Dict[str, str]) -> dict:
    """Create a catalog-independent record; use an opaque UUID filename."""
    record = new_record(photo, policies)
    record["schema"] = DIRECT_RESULT_SCHEMA
    return record


def _valid_catalog(target: object) -> bool:
    return (
        isinstance(target, dict)
        and isinstance(target.get("path"), str) and Path(target["path"]).is_absolute()
        and all(type(target.get(key)) is int for key in ("device", "inode"))
    )


def load_record(path: Path) -> dict:
    result = read_json(path)
    try:
        _validate_record(result, path.name)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid or unsupported result file {path}: {error}") from error
    return result


def _valid_snapshot(name: str, policy: Policy, state: object) -> bool:
    if not isinstance(state, dict) or type(state.get("marker")) is not bool:
        return False
    if name == "tags":
        paths = state.get("paths")
        return isinstance(paths, list) and all(
            isinstance(path, list) and path and all(isinstance(part, str) for part in path)
            for path in paths
        )
    rows = state.get("rows")
    return (
        (policy is not Policy.MISSING or type(state.get("other_caption")) is bool)
        and isinstance(rows, list)
        and all(isinstance(row, list) and len(row) == 3 for row in rows)
    )


def _validate_record(result: dict, file_name: str) -> None:
    schema = result["schema"]
    if schema not in (RESULT_SCHEMA, DIRECT_RESULT_SCHEMA) or result["contract"] != OUTPUT_CONTRACT:
        raise ValueError("unsupported result schema or output contract")
    photo = result["photo"]
    if schema == DIRECT_RESULT_SCHEMA:
        if (
            not isinstance(photo, dict)
            or set(photo) not in ({"source_path"}, {"source_path", "source_fingerprint"})
            or not isinstance(photo["source_path"], str)
            or not Path(photo["source_path"]).is_absolute()
            or os.path.normpath(photo["source_path"]) != photo["source_path"]
            or ("source_fingerprint" in photo and (
                not isinstance(photo["source_fingerprint"], str)
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", photo["source_fingerprint"])
            ))
            or not re.fullmatch(r"image-[a-f0-9]{32}\.json", file_name)
        ):
            raise ValueError("invalid direct-input photo or filename")
        binding = result.get("application")
        if binding is not None:
            if (
                "source_fingerprint" not in photo
                or not isinstance(binding, dict) or set(binding) != {"catalog", "photo"}
                or not _valid_catalog(binding["catalog"])
                or not isinstance(binding["photo"], dict)
                or any(binding["photo"].get(key) != value for key, value in photo.items())
            ):
                raise ValueError("invalid direct-input application binding")
            _validate_photo_identity(binding["photo"])
    else:
        _validate_photo_identity(photo)
        if file_name != f"image-{photo['id']}.json":
            raise ValueError("filename does not match photo ID")
    generated, approved, outputs = (result[key] for key in ("generated", "approved", "outputs"))
    if not all(isinstance(mapping, dict) for mapping in (generated, approved, outputs)):
        raise ValueError("output fields must be objects")
    if not outputs or outputs.keys() != generated.keys() or outputs.keys() != approved.keys():
        raise ValueError("output fields must identify the same outputs")
    for key, state in outputs.items():
        policy = Policy(state["policy"])
        if key not in OUTPUTS or policy is Policy.OFF:
            raise ValueError("invalid output or policy")
        for value in (generated[key], approved[key]):
            if value is not None and not valid_value(key, value):
                raise ValueError(f"invalid {key} value")
        before = state.get("before")
        if schema == DIRECT_RESULT_SCHEMA:
            if "source_fingerprint" not in photo and (
                generated[key] is not None or approved[key] is not None
                or any(field in state for field in ("before", "prepared", "receipt"))
            ):
                raise ValueError(f"missing {key} source fingerprint")
            if generated[key] is not None and (
                not isinstance(state.get("generated_at"), str) or not state["generated_at"]
            ):
                raise ValueError(f"missing {key} generation timestamp")
            if before is not None and (
                result.get("application") is None or not _valid_snapshot(key, policy, before)
            ):
                raise ValueError(f"invalid {key} apply-time snapshot")
        elif generated[key] is not None:
            if not _valid_snapshot(key, policy, before) or not re.fullmatch(
                r"sha256:[a-f0-9]{64}", photo["source_fingerprint"],
            ):
                raise ValueError(f"missing {key} source or write preconditions")
        if approved[key] is not None and generated[key] is None:
            raise ValueError(f"approval without generated {key}")
        prepared: Optional[dict] = state.get("prepared")
        if prepared is not None and (
            generated[key] is None or not valid_value(key, prepared["value"])
            or not _valid_snapshot(key, policy, prepared.get("after"))
            or (schema == DIRECT_RESULT_SCHEMA and (
                result.get("application") is None or not _valid_snapshot(key, policy, before)
            ))
        ):
            raise ValueError(f"invalid prepared {key} application")
        if "receipt" in state and (prepared is None or not isinstance(state["receipt"], str)
                                  or not state["receipt"]):
            raise ValueError(f"invalid {key} receipt")


def _validate_photo_identity(photo: dict) -> None:
    for field in ("id", "album_id", "collection_id"):
        if type(photo[field]) is not int or not 0 < photo[field] < 2**63:
            raise ValueError(f"invalid photo {field}")
    for field in ("file_name", "album_path"):
        if not isinstance(photo[field], str) or not photo[field]:
            raise ValueError(f"invalid photo {field}")
    if photo["catalog_hash"] is not None and not isinstance(photo["catalog_hash"], str):
        raise ValueError("invalid photo catalog_hash")
