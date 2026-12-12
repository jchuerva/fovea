# Design

## Context

See `proposal.md` for motivation and the two capability specs for observable behavior.

The current `fovea` entry point starts `web.py`. Its `AnalysisController` installs an isolated runtime and launches `analysis.py`, which loads album rows, checks captions per photo, resolves all selected sources, then combines inference and writes. Result JSON is currently saved only after the catalog write. `write_empty_caption()` couples caption eligibility and tag assignment, and `Florence2Runtime.caption()` always runs captioning and object detection together.

Useful existing boundaries are `ProviderRequest`/`ProviderOutput`/`AnalysisResult`, the supervised worker, catalog-only discovery, collection resolution, image decoding, and the SQLite backup helper. The new workflow extends those instead of introducing services or another provider framework. Python >=3.9 and a source-checkout deployment remain supported.

## Goals / Non-Goals

**Goals:**

- Make selection, generation, review, and application explicit and independently retryable.
- Persist an expensive successful output before another output or catalog write can fail.
- Keep inference independent of digiKam and protect metadata changed after selection.
- Keep operator configuration small and keep the same pipeline behind all three commands.

**Non-Goals:**

- No web server, review UI, daemon, polling loop, scheduler, queue service, or additional database.
- No video processing, embeddings, search index, new model integration, or arbitrary model/package installation.
- No automatic reconciliation after catalog reimport, catalog replacement, or external edits to pending write targets.
- No automatic source/model freshness guarantee for photos skipped solely using catalog completion markers.

## Decisions

### One configuration source and three explicit commands

Add a typed configuration module and `cli.py`; point `fovea` to the latter once coordination is implemented. Load the source checkout's `settings.yaml` by default, with `--config` selecting another file. Keep `.fovea/` anchored to the checkout rather than the invocation's working directory.

Use a small safe YAML parser dependency. Apply defaults, then YAML, then only explicitly supplied argparse values. Validate unknown fields, types, positive album IDs, absolute database paths, output policies, and the model allowlist before any setup or writes. Quote `"off"` in documented YAML: YAML boolean coercion must not silently turn an output policy into an enabled/disabled flag.

Default Florence generation to disabled, outputs to `missing`, and the model to the existing pinned base-ft selection. Repeated `--album-id` replaces the YAML selection; `--all-albums` clears it and conflicts with explicit IDs. `--enable-florence` and `--disable-florence` provide an explicit CLI override.

`analyze` and `run` consume effective settings. `apply --run <id>` uses the saved run's target, output policies, and approvals, not a new model choice or a changed YAML target. A mismatched explicit catalog override fails. Applying approved output does not require generation to be enabled.

Alternative rejected: implicitly writing CLI arguments back to YAML, which makes an invocation unexpectedly change future behavior.

### A catalog adapter and a catalog-independent analyzer

Keep catalog selection, snapshots, and application under `catalog/`. A thin coordinator in `analysis.py` connects those functions to generation and the file store:

```text
settings -> select pending outputs -> infer -> persist generated output
                                            -> review/automatic approval
                                            -> prepare application
                                            -> catalog transaction -> receipt
```

Extend the existing provider contract with explicit caption/tag output selection and independently serializable outcomes. The adapter supplies an opaque reference and a readable source; native photo IDs, album details, policies, and tag prefixes stay in the coordinator's catalog context.

Use one output per supervised request so a caption can be saved before tagging begins, including when the later task times out or crashes. Keep the model loaded in the same serial worker. Reuse decoding for Pillow, HEIC, and RAW inputs and preserve the standalone diagnostic's documented caption/provenance contract.

Alternative rejected: generating both outputs in one all-or-nothing response, which can discard a successful caption when object detection fails.

### Determine work before opening unnecessary sources

Batch-load the chosen catalog rows and output eligibility rather than issuing a caption query per photo. Omitted album selection explicitly enumerates all catalog albums; selected IDs remain exact, with no inherited subtree behavior in the CLI.

For each output:

- `off`: no generation or application by this invocation.
- Caption `missing`: any existing nonempty type-1 caption protects the photo. Otherwise look for compatible pending output before generating.
- Tags `missing`: an applied marker means tagging already completed, including zero labels. Otherwise look for compatible pending output before generating.
- `replace`: generate again for previously applied outputs, but reuse a compatible unfinished result rather than duplicating interrupted work.

Build a disposable in-memory lookup of supported local result records, keyed by catalog/photo identity, catalog source version, model/revision, output contract, and policy. This is not a new persistent index or database. Verify the actual file fingerprint before reusing or applying a staged output; do not open files for photos fully excluded by completed-output policy. Compare the source fingerprint before and after each generated output so an in-flight source edit cannot produce an accepted result with misleading provenance.

Unapproved compatible records remain awaiting review. Automatic mode can replay already-approved compatible work within its current selection and policies, but never promotes an older unapproved record to approved. Conflicting or multiple competing records require a clear error instead of choosing an arbitrary winner.

Resolve only needed collections using the existing resolver, including macOS UUID mounts. Report an unavailable collection and its affected photos; do not replace the removed folder picker with implicit filesystem scanning.

### Versioned per-photo JSON is the durable handoff

Reuse `.fovea/runs/<run-id>/`. `run.json` captures the effective settings, command mode, target identity, and start time. Each `image-<id>.json` records:

- A versioned schema and output-contract version.
- Catalog path/file identity, photo ID, catalog hash, album/collection identity, filename, and source path.
- The analyzed file's SHA-256 and exact provider/model/revision.
- Independent generated values, generation errors, and timestamps.
- Approved values, initially null for review runs.
- Relevant catalog before-state and the prepared intended after-state.
- Per-output application receipt or failure stage/category/message.

Only the approval values are edited during ordinary review. Generated values remain available for comparison. A nonempty string approves a caption; a list approves tags, including `[]`; null means unapproved. Validate the whole record and approved output types before applying it. Do not interpret an empty caption as approval.

Persist each successful output immediately. Save with a same-directory temporary file, flush and fsync the contents, atomically replace the target, and synchronize the parent directory where supported. Report persistence failures rather than falling back to in-memory success. Keep one operating-system-backed Fovea lock per catalog's local state; do not use a persistent lock-file's mere existence as proof that its owner is alive.

Run IDs must resolve within the local runs directory. Files are private local data, not shell commands or trusted configuration for arbitrary model loading. Keep private paths out of Git and any public diagnostic contract.

Alternative rejected: a single append-only JSONL stream, which is harder to review and safely update per photo without replay/compaction logic. A separate SQLite database is unnecessary for this serial workflow.

### Approval is independent from generation

`analyze` creates unapproved records. An operator edits the caption and/or tags in `approved`, then runs `apply --run <id>`. An unapproved output stays local; it is not implicitly rejected or regenerated.

`run` automatically copies newly generated valid outputs into their approved fields, durably saves that approval, and invokes the same application path. It never bypasses a saved review decision. For an interrupted run, operator-edited approvals remain authoritative; an old null approval must not be filled automatically.

Keep generation success, approval, and application separate rather than assigning one success flag to a photo. A photo can have an applied caption, a failed tagging task, and no tagging marker.

### Short catalog transactions with explicit preconditions

Reuse native `ImageComments`, `Tags`, `ImageTags`, and the hierarchy trigger; add no schema objects. Validate native write schema before setup for an automatic run, and before writes for apply. Create a unique consistent backup for each application session that will actually mutate the catalog; never overwrite the run's earlier backups.

Record before-state only for the output's affected metadata, plus necessary preservation guards. Caption missing includes the check for a newly added caption in any language. Tag replacement snapshots the photo's Florence-owned assignments. Unrelated titles or other-provider tags do not create false conflicts.

Before applying, re-resolve and hash the source, and verify catalog/photo/album identity. Under `BEGIN IMMEDIATE`, re-read the relevant metadata and compare it with the saved before-state. A mismatch is a conflict, not permission to overwrite. Persist each output and its marker in the same short transaction; outputs can be applied independently so one conflict does not erase another output's success.

Caption writes target type 1 and `x-default`. Tag missing unions approved labels with existing assignments; tag replacement removes only that photo's `florence/` and legacy `florence-2/` assignments before adding approved `florence/` labels. Do not delete shared tag definitions.

Markers are `fovea/florence/caption_applied` and `fovea/florence/tags_applied`, separate from semantic labels. They record successful application, not full provenance or freshness. Local records retain source/model details. Retain existing markers during a failed replacement because the older output was still applied.

### Recover the gap between a file write and a catalog commit

The local filesystem and digiKam transaction cannot be committed atomically together. Before writing the catalog, durably prepare the approved value, relevant before-state, and normalized intended after-state, including its marker.

On application or replay:

1. If current targeted metadata and marker equal the prepared after-state, record the output as applied without rewriting it.
2. Otherwise, if the before-state still matches, apply and commit the output and marker.
3. Otherwise, retain a conflict without changing the catalog.

Normalize database-assigned IDs and unrelated fields out of after-state comparison; freeze any values Fovea itself will write before preparing the record. Generic markers alone cannot identify which replacement committed. Record the approval revision in the prepared state so an operator edit between attempts cannot be confused with the previous intended write.

If a pending prepared application is ambiguous and approval changes, reconcile the old prepared attempt first; do not overwrite its evidence. A changed target that is not exactly the old intended result requires review rather than silent rebasing of preconditions.

Use bounded backoff only for transient busy/locked errors. Keep other errors explicit. Persistent catalog-wide failures stop `run` before another inference request; `analyze` is unaffected because it never writes the catalog. Return a nonzero result for unresolved execution failures or conflicts, but not for normal awaiting-review work.

Alternative rejected: deleting the JSON immediately after a write and trusting a processed tag on restart. That loses audit/review data and cannot distinguish a previous application from the pending replacement.

### Keep setup and progress simple

Reuse the fixed `uv` installation plan and isolated `.fovea/florence-runtime`, but invoke setup synchronously from the CLI when pending inference first needs it. Launch the supervised worker with the prepared runtime; do not assume installing into another environment changes the current interpreter. Remove the HTTP background controller, polling state, and redundant orchestration rather than removing crash isolation.

Keep per-photo status and per-output counters distinct. Show a terminal progress bar with "X of Y photos analyzed" and generated/applied output counts, awaiting-review and pending-application counts, skipped photos, and separate inference/application errors. Use readable line-based progress when output is redirected. Always identify the run directory. No model work, writes, or backup is needed for an empty eligible selection.

## Risks / Trade-offs

- [Catalog markers can be edited or become stale] -> Treat them as lightweight application history. Retain precise local provenance; require explicit replacement for deliberate model/source reanalysis.
- [The catalog or source can change after discovery] -> Recheck source fingerprints and targeted metadata; stop on conflicts. In-place source edits concurrent with the final commit cannot be made atomic with SQLite, so keep originals stable and digiKam closed during apply.
- [Private review files can be lost] -> Never automatically delete unapplied work. Explain that `.fovea/` now contains durable review data despite being Git-ignored.
- [Manual edits can corrupt JSON or application history] -> Validate schemas/types and preserve prepared-attempt evidence; do not silently repair or reinterpret records.
- [Two local stores or copied catalogs can confuse identity] -> Bind each run to its resolved catalog and file identity, not an image ID or filename alone. A replacement/reimport requires a new analysis, not automatic remapping.
- [Provider installation has large downloads and native dependencies] -> Preserve the locked allowlist, lazy setup, and explicit failures; no application command imports the optional runtime.
- [Pending files accumulate] -> Scan supported records once per invocation into memory; retain data rather than adding a database or automatic destructive retention policy.

## Migration Plan

1. Commit this design, its specs/tasks, updated guides, and historical supersession notices before code.
2. Implement the remaining numbered steps in separate commits, keeping their dependencies and task checkboxes current.
3. Replace the entry point only when the three commands are connected; remove web code and obsolete tests after CLI parity is established.
4. Track `settings.example.yaml`, ignore the real YAML, and stop consuming the old JSON provider toggles. Do not delete those files, old runs, backups, or the model cache.
5. Legacy per-photo records remain inspectable but are not replayable because they lack approvals and prepared write preconditions. Do not invent approvals or completion markers for them.
6. Preserve existing captions and tags through missing-mode rules; introduce markers only on new successful applications.
7. Remove documentation's planned-status notice when the CLI is actually available. Record checks honestly; prior real-model smoke evidence does not validate the new workflow.

Rollback means selecting a prior implementation commit and preserving local result files for later use. Catalog mutations are not undone by changing Git revisions; use the verified application-session backup if restoration is necessary, with digiKam closed and an explicit operator decision.
