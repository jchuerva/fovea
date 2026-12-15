# Storage and recovery

This is the storage contract for the
[CLI workflow](../openspec/changes/add-cli-analysis-workflow/design.md).
The [direct-input workflow](../openspec/changes/add-direct-input-analysis/design.md)
uses v2 records.
Generated suggestions and review decisions live in local JSON files. digiKam
contains applied metadata. No additional database is required.

## Store roles

| Store | Role | Fovea policy |
|---|---|---|
| `settings.yaml` | Operator configuration | Read it; never silently rewrite it from CLI arguments. |
| `.fovea/runs/` | Generated results, approvals, receipts, errors, and backups | Durable private data, not disposable cache. |
| `digikam4.db` | Catalog and applied metadata | Use native comments/tags only; never alter the schema. |
| Original media | Analysis input | Read only. |

The real YAML and `.fovea/` are Git-ignored. Existing JSON toggle files and
pre-CLI run records stay untouched, but do not authorize or resume new writes.

## Per-photo records

Catalog-aware `run` has a versioned `run.json` and per-photo `image-ID.json`
records. They capture catalog identity, native target identity, source hash,
model/revision, original suggestions, approvals, catalog preconditions, and
independent output status/errors.

Direct-input analysis uses reviewable v2 records with an absolute canonical
source path and SHA-256, model provenance, suggestions, approvals, and output
status. Generation records no catalog identity, native IDs, or catalog metadata,
and does not read a database. At apply, the explicitly supplied catalog is
matched by exact canonical source path; identity, metadata preconditions, and
recovery state are established then. These records contain private paths.

```json
{
  "generated": {
    "caption": "A red car.",
    "tags": ["car", "wheel"]
  },
  "approved": {
    "caption": null,
    "tags": ["car", "vehicle"]
  }
}
```

This abbreviated example approves only the edited tags. Edit the `approved`
values, not the original suggestions or recovery metadata. Null means not
approved; `[]` approves tagging with no labels; an approved caption must be
nonempty.

`analyze` requires input paths and leaves approvals empty. Run automatically
approves only newly generated outputs, never older records awaiting review. Apply uses the
selected run's saved policies rather than later YAML changes. Catalog-scope
runs use their saved target; direct-input runs bind to the explicit apply
database, and retries must respect that binding. `on`/`off` controls generation;
direct-input results use conservative missing-only application semantics.

Save each successful output before attempting a catalog write or starting
another output that could fail. A caption can be applied while tagging remains
failed or unapproved. Compatible saved output prevents redundant inference;
stale or conflicting records remain visible rather than being silently reused.

## Catalog metadata and markers

- Caption: native `ImageComments`, type 1, language `x-default`.
- Semantic tags: native `florence/<label>` assignments.
- Applied markers: `fovea/florence/caption_applied` and
  `fovea/florence/tags_applied`.

Each marker commits with its output, including zero-label tagging. Generation
alone adds no marker. Markers live outside the semantic `florence/` namespace so
replacing object tags cannot remove caption application history.

Markers mean "applied previously," not "current for this source and model."
Local JSON retains precise provenance. The catalog-aware `run` checks existing
metadata before generation; direct-input `analyze` generates enabled outputs
without that check.

## Application and retry

Close digiKam before applying. Create a unique consistent SQLite backup before
each application session's first actual write; do not overwrite earlier backups.
Do not hold a write transaction during inference.

Before applying, verify catalog/photo identity and source fingerprint. For a
direct-input run, first find exactly one catalog source with the saved canonical
path and establish its identity and metadata preconditions at apply time.
Missing, ambiguous, changed, or subsequently retargeted sources are not written.
Under `missing`, existing eligible metadata can cause an output to be skipped;
changes after application preconditions are captured are conflicts, not permission
to overwrite. Compare relevant metadata inside the transaction. Unrelated
metadata remains untouched.

Direct-input application uses missing-only semantics: nonempty captions and
already-applied tags are preserved.

The filesystem and catalog are separate commits. Persist the intended write
and its before/after state before writing the catalog. On replay:

1. If targeted metadata and its marker already equal the intended result,
   record completion without rewriting.
2. If the original preconditions still match, apply the output and marker.
3. Otherwise, retain a conflict without overwriting newer data.

A generic marker alone cannot establish which replacement committed. Preserve
prepared-attempt evidence if an operator changes approval before recovery.

Temporary database locks receive bounded retries. Persistent catalog-wide
failures stop automatic generation and keep pending results for another apply.
Missing/replaced catalogs, changed sources, and malformed records fail visibly.
Never guess a target from a filename or numeric photo ID alone.

## File durability and retention

Use same-directory temporary writes, flush/fsync, atomic replacement, and parent
directory synchronization where supported. Keep one Fovea writer per catalog's
local state. A failed save must not be reported as durable success.

Never automatically delete unapproved or unapplied results. Keep applied
records for provenance and review history. Legacy records without the new
schema/preconditions are inspectable, not automatically replayable.

The old proposed catalog `ImageProperties` envelopes and vector-index layout
are not prerequisites of this workflow. Embedding storage, identity
reconciliation, and index rebuilds belong to later changes.

See the [validation plan](VALIDATION.md) for recovery checks.
