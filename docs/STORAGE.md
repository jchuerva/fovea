# Storage and recovery

This is the storage contract for the
[planned CLI workflow](../openspec/changes/add-cli-analysis-workflow/design.md).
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

Each run has a versioned `run.json` and per-photo `image-ID.json` records. The
run captures effective settings, command mode, and catalog identity. Each photo
record contains its filename/path/album, native target identity, source hash,
model/revision, original generated suggestions, approved values, relevant
catalog preconditions, and independent output status/errors.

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

Analyze leaves approvals empty. Run automatically approves only newly
generated outputs, never older records awaiting review. Apply uses the
selected run's saved target and policies rather than later YAML changes.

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
Local JSON retains precise provenance. Deliberate reanalysis uses `replace`;
this version does not promise automatic freshness detection for already
completed catalog entries.

## Application and retry

Close digiKam before applying. Create a unique consistent SQLite backup before
each application session's first actual write; do not overwrite earlier backups.
Do not hold a write transaction during inference.

Before applying, verify the saved catalog/photo identity and source fingerprint.
Compare relevant metadata inside the transaction. A new manual caption or
changed replacement target is a conflict; unrelated metadata remains untouched.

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

See [Validation](VALIDATION.md) before treating the planned recovery behavior
as verified.
