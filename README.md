# Fovea

Fovea generates local Florence-2 captions and object tags for selected images.
Review suggestions before applying approved metadata to digiKam.

## Settings

Create `settings.yaml` in the checkout:

```yaml
catalog:
  # Used by the automatic catalog workflow (`run`), not `analyze`.
  database: /absolute/path/to/digikam4.db
  # Omit album_ids for the whole catalog.
  album_ids: [12, 38]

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
paths/folders for analyze-then-apply, or use catalog album selection when no
paths are supplied.

CLI `--caption true|false` and `--tags true|false` override YAML for one
invocation and never rewrite it. Use `--config` for another settings file.

## Analyze and Apply

Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run these commands from the checkout:

```bash
# Analyze files and folders recursively without reading digiKam.
uv run --locked --no-dev fovea analyze /absolute/path/to/photo.jpg /absolute/path/to/photos

# After reviewing the JSON, bind this direct-input run to a catalog.
uv run --locked --no-dev fovea apply --run RUN_ID --database /absolute/path/to/digikam4.db

# Run analysis and application for explicit images.
uv run --locked --no-dev fovea run --database /absolute/path/to/digikam4.db /absolute/path/to/photos

# Or run the catalog-aware workflow for selected albums.
uv run --locked --no-dev fovea run --album-id 12

# Apply a catalog run to its saved target.
uv run --locked --no-dev fovea apply --run RUN_ID

# Generate only tags for the selected direct inputs.
uv run --locked --no-dev fovea analyze --caption false --tags true /absolute/path/to/photos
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

`run --all-albums` selects every catalog album and overrides YAML
`catalog.album_ids`; use it only in catalog mode (without paths). Florence setup
happens automatically only when inference is needed; `apply` never loads the
model.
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
policies, not later YAML edits. Catalog-scope runs retain their saved target;
direct-input runs bind to the explicitly supplied catalog at apply time.
Automatic runs never approve older records that are awaiting review.

If a database write fails, retry `apply` without repeating inference. If the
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
