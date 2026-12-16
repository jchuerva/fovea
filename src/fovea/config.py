import argparse
import re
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


OUTPUT_CHOICES = ("true", "false")


class _SettingsLoader(yaml.SafeLoader):
    pass


_SettingsLoader.yaml_implicit_resolvers = {
    initial: [
        (tag, pattern) for tag, pattern in resolvers
        if tag != "tag:yaml.org,2002:bool"
    ]
    for initial, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_SettingsLoader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|false)$", re.IGNORECASE), list("tTfF"),
)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Analyze photos with Florence.")
    commands = parser.add_subparsers(dest="command", required=True)
    analyze = commands.add_parser("analyze", help="Analyze image files and folders for review.")
    analyze.add_argument("--config", type=Path)
    enabled = analyze.add_mutually_exclusive_group()
    enabled.add_argument("--enable-florence", dest="enabled", action="store_true")
    enabled.add_argument("--disable-florence", dest="enabled", action="store_false")
    analyze.set_defaults(enabled=None)
    analyze.add_argument("--model")
    for output in ("caption", "tags"):
        analyze.add_argument(f"--{output}", choices=OUTPUT_CHOICES)
    analyze.add_argument("paths", nargs="+", type=Path, help="Image files or folders.")

    run = commands.add_parser("run", help="Generate, save, and apply suggestions automatically.")
    run.add_argument("--config", type=Path)
    run.add_argument("--database")
    albums = run.add_mutually_exclusive_group()
    albums.add_argument("--album-id", action="append", type=int, dest="album_ids")
    albums.add_argument(
        "--all-albums", action="store_true",
        help="Select every catalog album, overriding catalog.album_ids (catalog mode only).",
    )
    enabled = run.add_mutually_exclusive_group()
    enabled.add_argument("--enable-florence", dest="enabled", action="store_true")
    enabled.add_argument("--disable-florence", dest="enabled", action="store_false")
    run.set_defaults(enabled=None)
    run.add_argument("--model")
    for output in ("caption", "tags"):
        run.add_argument(f"--{output}", choices=OUTPUT_CHOICES)
    run.add_argument("paths", nargs="*", type=Path, help="Image files or folders.")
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


def _output(value: object, field: str) -> Policy:
    if type(value) is bool:
        enabled = value
    elif value in OUTPUT_CHOICES:
        enabled = value == "true"
    else:
        raise ValueError(f"outputs.{field} must be a boolean (true or false).")
    return Policy.MISSING if enabled else Policy.OFF


def load_settings(args: argparse.Namespace, *, default_config: Path = DEFAULT_CONFIG) -> Settings:
    path = args.config if args.config is not None else default_config
    try:
        raw = yaml.load(path.read_text(encoding="utf-8"), Loader=_SettingsLoader)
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
    for name, value in outputs.items():
        if type(value) is not bool:
            raise ValueError(f"outputs.{name} must be a boolean (true or false).")
    catalog_mode = args.command == "run"
    if catalog_mode and "database" in catalog:
        database_path(catalog["database"])
    catalog_selection = catalog_mode and not args.paths
    albums = _album_ids(catalog["album_ids"]) if (
        catalog_selection and "album_ids" in catalog
    ) else None
    enabled = florence.get("enabled", False)
    if type(enabled) is not bool:
        raise ValueError("florence.enabled must be a boolean.")
    configured = florence.get("model", FLORENCE_MODEL_ID)
    model = florence_model(args.model if args.model is not None else configured)
    caption = _output(outputs.get("caption", True), "caption")
    tags = _output(outputs.get("tags", True), "tags")
    caption = _output(args.caption, "caption") if args.caption is not None else caption
    tags = _output(args.tags, "tags") if args.tags is not None else tags
    database = args.database if catalog_mode and args.database is not None else (
        catalog.get("database") if catalog_mode else None
    )
    if catalog_mode and database is None:
        raise ValueError("catalog.database must be an absolute path.")
    album_ids = None
    if catalog_selection:
        album_ids = None if args.all_albums else (
            _album_ids(args.album_ids) if args.album_ids else albums
        )
    return Settings(
        database_path(database) if database is not None else None,
        album_ids,
        enabled if args.enabled is None else args.enabled,
        model.id,
        caption,
        tags,
    )
