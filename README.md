# Fovea

Fovea generates local Florence-2 captions and object tags for photos in a
digiKam catalog, without changing original media.

## Settings

Create `settings.yaml` in the checkout:

```yaml
catalog:
  database: /absolute/path/to/digikam4.db
  # Omit album_ids for the whole catalog.
  album_ids: [12, 38]

florence:
  enabled: false
  model: microsoft/Florence-2-base-ft

outputs:
  caption: missing  # "off" | missing | replace
  tags: missing     # "off" | missing | replace
```

Set `enabled: true` when ready to generate results. `model` is optional (`--model` overrides it); it defaults to
`microsoft/Florence-2-base-ft`, with `microsoft/Florence-2-large-ft` as an
alternative. Results from different models are never treated as compatible.
Album IDs select exact albums, not their descendants; an explicit empty list is
invalid. They apply to catalog-scope `analyze` and `run`, not direct inputs.
Direct-input analysis does not need a database path or read a catalog.

| Policy | Caption | Tags |
|---|---|---|
| `off` | Leave captions alone. | Leave tags alone. |
| `missing` | Fill only photos with no nonempty caption in any language. | Generate tagging that has not been applied or already saved. |
| `replace` | Regenerate and replace the default caption, subject to the direct-input ownership safeguard below. | Regenerate and replace Florence-owned tag assignments. |

Quote `"off"` when using it in YAML. CLI arguments override YAML for one
invocation and never rewrite it. Use `--config` for another settings file.

## Analyze and Apply

Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
Run these commands from the checkout:

```bash
# Analyze files and folders recursively without reading digiKam.
uv run --locked --no-dev fovea analyze /absolute/path/to/photo.jpg /absolute/path/to/photos

# After reviewing the JSON, bind this direct-input run to a catalog.
uv run --locked --no-dev fovea apply --run RUN_ID --database /absolute/path/to/digikam4.db

# Existing catalog-scope analysis, retained for compatibility.
uv run --locked --no-dev fovea analyze

# Apply a catalog-scope run to its saved target.
uv run --locked --no-dev fovea apply --run RUN_ID

# Existing full automatic flow: analyze, approve, and apply.
uv run --locked --no-dev fovea run

# Override the YAML selection and process tags only.
uv run --locked --no-dev fovea run --album-id 12 --caption off --tags missing
```

For direct inputs, Fovea records each source's absolute canonical path and
SHA-256, not catalog identity, native IDs, or catalog metadata. At apply time
it matches that exact canonical path in the supplied catalog and verifies the
target identity and source fingerprint. Unmatched, ambiguous, or changed
sources are not written. `missing` may skip an approved output when the
catalog already has the relevant metadata; it cannot check that during direct
analysis. With `replace`, direct-input apply refuses to overwrite an existing
nonempty `x-default` caption: its ownership is unknown and it may be manual.
Folder traversal selects JPEG, PNG, TIFF, WebP, BMP, GIF, HEIC/HEIF, portable
bitmap formats, and supported camera RAW extensions; other files are ignored.

`--all-albums` overrides a YAML album selection. Florence setup happens
automatically only when inference is needed; `apply` never loads the model.
Each command runs once and exits. A terminal progress bar shows "X of Y photos
analyzed"; counts separate application, awaiting review, skips, and failures.

**Close digiKam before `run` or `apply`.** Fovea backs up the catalog before
writing. Replacement affects only the `x-default` caption and Florence-owned
tags; other-language captions, titles, unrelated tags, and originals remain
unchanged.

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
