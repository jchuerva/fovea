import sqlite3
import sys
from typing import Optional, Sequence

from fovea.catalog.errors import CatalogError
from fovea.config import database_path, load_settings, parse_args
from fovea.run_store import STATE_DIRECTORY, RunStore, catalog_lock
from fovea.workflow import Counts, apply_run, generate_run, require_catalog


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    counts = Counts()
    stage = "configuration"
    try:
        if args.command == "apply":
            stage = "application"
            store = RunStore(STATE_DIRECTORY)
            directory = store.directory(args.run_id)
            manifest = store.manifest(directory)
            target = manifest["catalog"]
            path = database_path(target["path"])
            if args.database is not None:
                require_catalog(database_path(args.database), target)
            require_catalog(path, target)
            with catalog_lock(STATE_DIRECTORY, target):
                require_catalog(path, target)
                print(f"Run {directory.name}: {directory}")
                apply_run(store, directory, manifest, counts)
        else:
            settings = load_settings(args)
            if not settings.enabled:
                print("Florence generation is disabled; no analysis or application was performed.")
                return 0
            stage = args.command
            target = require_catalog(settings.database)
            with catalog_lock(STATE_DIRECTORY, target):
                require_catalog(settings.database, target)
                generate_run(settings, STATE_DIRECTORY, target, counts, automatic=stage == "run")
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
