import argparse
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Optional, Sequence, Tuple

import yaml

from fovea.models.florence2 import FLORENCE_MODEL_ID, florence_model

PROJECT_DIRECTORY = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_DIRECTORY / "settings.yaml"


class Policy(str, Enum):
    OFF = "off"
    MISSING = "missing"
    REPLACE = "replace"


@dataclass(frozen=True)
class Settings:
    database: Optional[Path]
    album_ids: Optional[Tuple[int, ...]]
    enabled: bool
    model: str
    caption: Policy
    tags: Policy


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze cataloged photos with Florence.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("analyze", "Save suggestions without writing to digiKam."),
        ("run", "Generate, save, and apply suggestions automatically."),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--config", type=Path)
        command.add_argument("--database")
        albums = command.add_mutually_exclusive_group()
        albums.add_argument("--album-id", action="append", type=int, dest="album_ids")
        albums.add_argument("--all-albums", action="store_true")
        enabled = command.add_mutually_exclusive_group()
        enabled.add_argument("--enable-florence", dest="enabled", action="store_true")
        enabled.add_argument("--disable-florence", dest="enabled", action="store_false")
        command.set_defaults(enabled=None)
        command.add_argument("--model")
        for output in ("caption", "tags"):
            command.add_argument(f"--{output}", choices=[policy.value for policy in Policy])
        if name == "analyze":
            command.add_argument("paths", nargs="*", type=Path, help="Image files or folders.")
    apply = commands.add_parser("apply", help="Apply approved results without inference.")
    apply.add_argument("--run", required=True, dest="run_id")
    apply.add_argument("--database", help="Require the saved run to target this catalog.")
    return parser.parse_args(argv)


def database_path(value: object) -> Path:
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise ValueError("catalog.database must be an absolute path.")
    return Path(value)


def _section(value: object, name: str, allowed: set[str]) -> dict:
    if not isinstance(value, dict) or not value.keys() <= allowed:
        raise ValueError(f"{name} must be a mapping containing only: {', '.join(sorted(allowed))}.")
    return value


def _album_ids(value: object) -> Tuple[int, ...]:
    if not isinstance(value, list) or not value or any(
        type(album) is not int or album <= 0 or album > 2**63 - 1 for album in value
    ):
        raise ValueError("catalog.album_ids must contain one or more positive SQLite IDs.")
    return tuple(dict.fromkeys(value))


def _policy(value: object, field: str) -> Policy:
    try:
        return Policy(value)
    except ValueError as error:
        message = f"outputs.{field} must be one of 'off', 'missing', or 'replace'."
        raise ValueError(message) from error


def load_settings(args: argparse.Namespace, *, default_config: Path = DEFAULT_CONFIG) -> Settings:
    path = args.config if args.config is not None else default_config
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if args.config is not None:
            raise
        raw = {}
    except yaml.YAMLError as error:
        raise ValueError(f"Invalid YAML configuration in {path}.") from error

    root = _section(raw, "settings", {"catalog", "florence", "outputs"})
    catalog = _section(root.get("catalog", {}), "catalog", {"database", "album_ids"})
    florence = _section(root.get("florence", {}), "florence", {"enabled", "model"})
    outputs = _section(root.get("outputs", {}), "outputs", {"caption", "tags"})
    if "database" in catalog:
        database_path(catalog["database"])
    albums = _album_ids(catalog["album_ids"]) if "album_ids" in catalog else None
    enabled = florence.get("enabled", False)
    if type(enabled) is not bool:
        raise ValueError("florence.enabled must be a boolean.")
    configured = florence.get("model", FLORENCE_MODEL_ID)
    model = florence_model(args.model if args.model is not None else configured)
    caption = _policy(outputs.get("caption", "missing"), "caption")
    tags = _policy(outputs.get("tags", "missing"), "tags")
    caption = _policy(args.caption, "caption") if args.caption is not None else caption
    tags = _policy(args.tags, "tags") if args.tags is not None else tags
    database = args.database if args.database is not None else catalog.get("database")
    if database is None and not getattr(args, "paths", None):
        raise ValueError("catalog.database must be an absolute path.")
    return Settings(
        database_path(database) if database is not None else None,
        None if args.all_albums else _album_ids(args.album_ids) if args.album_ids else albums,
        enabled if args.enabled is None else args.enabled,
        model.id,
        caption,
        tags,
    )
