# Fovea

Fovea generates local Florence-2 captions and object tags for selected images.
Review suggestions before applying approved metadata to digiKam.

## Settings

Create `settings.yaml` in the checkout:

```yaml
catalog:
  # Required by `run` for safe catalog application.
  database: /absolute/path/to/digikam4.db

florence:
  enabled: false
  model: microsoft/Florence-2-base-ft

outputs:
  caption: true
  tags: true
```

Set `enabled: true` when ready to generate results. `model` is optional
(`--model` overrides it); it defaults to `microsoft/Florence-2-base-ft`, with
`microsoft/Florence-2-large-ft` as an alternative. Results from different
models are never treated as compatible.
`outputs.caption` and `outputs.tags` are independent boolean generation
switches (`true` to generate, `false` to disable). Direct-input `analyze`
generates every enabled output for every selected image; it does not inspect a
catalog or skip suggestions based on existing metadata. `run` can take
paths/folders to analyze and automatically apply the results to the configured
catalog. Both `analyze` and `run` require image paths or folders.

CLI `--caption true|false` and `--tags true|false` override YAML for one
invocation and never rewrite it. Use `--config` for another settings file.

## Analyze and Apply

Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
Development dependencies are excluded by default; add `--group dev` when
running tests.
With `uv.lock` present, `uv run` uses the lockfile and refreshes it only if
project dependencies have changed.
Run these commands from the checkout:

```bash
# Analyze files and folders recursively without reading digiKam.
uv run fovea analyze /absolute/path/to/photo.jpg /absolute/path/to/photos

# After reviewing the JSON, bind this direct-input run to a catalog.
uv run fovea apply --run RUN_ID --database /absolute/path/to/digikam4.db

# Run analysis and application for explicit images.
uv run fovea run --database /absolute/path/to/digikam4.db /absolute/path/to/photos

# Generate only tags for the selected direct inputs.
uv run fovea analyze --caption false --tags true /absolute/path/to/photos
```

For direct inputs, Fovea records each source's absolute canonical path and
SHA-256, not catalog identity, native IDs, or catalog metadata. At apply time
it matches that exact canonical path in the supplied catalog and verifies the
target identity and source fingerprint. Unmatched, ambiguous, or changed
sources are not written. Application may skip an approved output when the
catalog already has the relevant metadata; this safeguard is independent of
the generation switches. Direct-input apply never overwrites an
existing nonempty caption of unknown ownership or removes existing tags.
Folder traversal selects JPEG, PNG, TIFF, WebP, BMP, GIF, HEIC/HEIF, portable
bitmap formats, and supported camera RAW extensions; other files are ignored.

Florence setup happens automatically only when inference is needed; `apply`
never loads the model.
Each command runs once and exits. A terminal progress bar shows "X of Y photos
analyzed"; counts separate application, awaiting review, skips, and failures.

**Close digiKam before `run` or `apply`.** Fovea backs up the catalog before
writing and preserves existing captions, unrelated tags, and originals.

## Review and recover

Per-photo JSON files in `.fovea/runs/RUN_ID/` preserve the model's `generated`
suggestions separately from editable `approved` values:

```json
{
  "generated": {"caption": "A red car.", "tags": ["car", "wheel"]},
  "approved": {"caption": null, "tags": ["car", "vehicle"]}
}
```

This approves only the edited tags. Null means unapproved; `[]` approves a
successful tagging result with no labels. Apply uses the selected run's saved
policies, not later YAML edits. `analyze` results bind to the catalog supplied
at apply time; `run` binds to the configured catalog automatically.
Automatic runs never approve older records that are awaiting review.

If a database write fails during `run`, retry `apply --run RUN_ID` without
repeating inference; the run has already saved its catalog binding. For a run
created by `analyze`, supply `--database` when retrying. If the
photo or targeted metadata changed, Fovea retains a conflict rather than
overwriting newer work. See [Storage and recovery](docs/STORAGE.md).

The real settings file, results, runtime, and backups stay local and Git-ignored.
**Do not delete `.fovea/` as disposable cache:** unapplied results and review
edits live there. Older JSON toggle settings and run records remain untouched
but are not automatically migrated into approved CLI work.

## Documentation

- [Project overview](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Catalog boundaries](docs/CATALOG.md)
- [Model providers](docs/MODEL_PROVIDERS.md)
- [Storage and recovery](docs/STORAGE.md)
- [Validation plan](docs/VALIDATION.md)
- [Roadmap](docs/ROADMAP.md)
- [CLI OpenSpec change](openspec/changes/add-cli-analysis-workflow/proposal.md)
- [Direct-input workflow change](openspec/changes/add-direct-input-analysis/proposal.md)
