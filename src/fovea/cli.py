import sqlite3
import sys
from typing import Optional, Sequence

from fovea.catalog.errors import CatalogError
from fovea.config import database_path, load_settings, parse_args
from fovea.run_store import STATE_DIRECTORY, RunStore, catalog_lock, run_lock
from fovea.workflow import (
    Counts, analyze_paths, apply_run, generate_run, require_catalog, run_paths,
)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    counts = Counts()
    stage = "configuration"
    try:
        if args.command == "apply":
            stage = "application"
            store = RunStore(STATE_DIRECTORY)
            directory = store.directory(args.run_id)
            with run_lock(STATE_DIRECTORY, directory.name):
                manifest = store.manifest(directory)
                target = manifest["catalog"]
                if target is None:
                    if args.database is None:
                        raise ValueError("Direct-input runs require --database when applying.")
                    path = database_path(args.database)
                    target = require_catalog(path, manifest.get("application_catalog"))
                else:
                    path = database_path(target["path"])
                    if args.database is not None:
                        require_catalog(database_path(args.database), target)
                    require_catalog(path, target)
                with catalog_lock(STATE_DIRECTORY, target):
                    require_catalog(path, target)
                    print(f"Run {directory.name}: {directory}")
                    apply_run(store, directory, manifest, counts, target=target)
        else:
            settings = load_settings(args)
            stage = args.command
            if stage == "run" and args.paths and (args.album_ids or args.all_albums):
                raise ValueError("Image paths cannot be combined with album selection.")
            if not settings.enabled:
                print("Florence generation is disabled; no analysis or application was performed.")
                return 0
            if stage == "analyze":
                analyze_paths(settings, STATE_DIRECTORY, args.paths, counts)
            elif args.paths:
                assert settings.database is not None
                target = require_catalog(settings.database)
                with catalog_lock(STATE_DIRECTORY, target):
                    require_catalog(settings.database, target)
                    run_paths(settings, STATE_DIRECTORY, target, args.paths, counts)
            else:
                assert settings.database is not None
                target = require_catalog(settings.database)
                with catalog_lock(STATE_DIRECTORY, target):
                    require_catalog(settings.database, target)
                    generate_run(
                        settings, STATE_DIRECTORY, target, counts, automatic=stage == "run",
                    )
    except CatalogError as error:
        print(f"{stage}: {error.message} {error.action}", file=sys.stderr)
        counts.failures += 1
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        print(f"{stage}: {error}", file=sys.stderr)
        counts.failures += 1
    except KeyboardInterrupt:
        print(
            "Interrupted. Saved results can be recovered from their run directory.",
            file=sys.stderr,
        )
        return 130
    counts.report()
    return 1 if counts.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
