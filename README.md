# Fovea

Fovea generates local Florence-2 captions and object tags for photos in a
digiKam catalog, without changing original media.

**CLI transition:** The workflow below is the approved target, documented before
implementation. These commands are not available yet; the current entry point
still starts the web settings page. Follow the
[implementation checklist](openspec/changes/add-cli-analysis-workflow/tasks.md)
for progress.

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

Set `enabled: true` when ready to generate results. One pinned model is supported
initially. Album IDs select exact albums, not their descendants; an explicit
empty list is invalid.

| Policy | Caption | Tags |
|---|---|---|
| `off` | Leave captions alone. | Leave tags alone. |
| `missing` | Fill only photos with no nonempty caption in any language. | Generate tagging that has not been applied or already saved. |
| `replace` | Regenerate and replace the default caption. | Regenerate and replace Florence-owned tag assignments. |

Quote `"off"` when using it in YAML. CLI arguments override YAML for one
invocation and never rewrite it. Use `--config` for another settings file.

## Run

Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
The proposed commands, run from the checkout, are:

```bash
# Full automatic flow: analyze, save results, approve, and apply.
uv run --locked --no-dev fovea run

# Generate suggestions without modifying digiKam.
uv run --locked --no-dev fovea analyze

# After reviewing the JSON records, use the run ID printed by analyze.
uv run --locked --no-dev fovea apply --run RUN_ID

# Override the YAML selection and process tags only.
uv run --locked --no-dev fovea run --album-id 12 --caption off --tags missing
```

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
target and policies, not later YAML edits. Automatic runs never approve older
records that are awaiting review.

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
