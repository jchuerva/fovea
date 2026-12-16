# Fovea validation plan

For the [CLI workflow](../openspec/changes/add-cli-analysis-workflow/proposal.md),
source checks, offline package/entry-point checks, and strict OpenSpec
validation passed. Synthetic, fake-provider pytest coverage now exists for
the gates marked below; all manual catalog and real-model checks are **NOT RUN**. Historical smoke evidence does not validate
the new selection, review, or recovery behavior.

## Safety rules

- Use an isolated, disposable catalog and test media.
- Do not attach production catalogs or private originals.
- Keep private media, database copies, credentials, and tokens out of Git.
- Record the catalog application version, operating system, architecture, dependency versions, and commits used.
- Restore a baseline between destructive tests.
- Close the catalog application before file-level backups; use the SQLite backup API for live backups.
- Mark every unexecuted check as `NOT RUN`.

## CLI validation gates

Automated synthetic coverage (`tests/test_cli.py`, `tests/test_catalog_application.py`):
backup integrity and restore of a disposable copy, failed backup and failed JSON
writes, malformed review records, stop-after-preparation replay, and catalog
identity replacement. Real digiKam, real-media, and real-model checks remain **NOT RUN**.

| Gate | Acceptance evidence |
|---|---|
| Configuration | `true`/`false` defaults, YAML booleans, and explicit CLI precedence; unchanged YAML; invalid fields/types, models, paths, and run-only album selections fail before setup. |
| Selection and reads | `analyze` requires image paths or folders, recursively selects supported images, deduplicates overlaps, and does not read a catalog; `run` accepts direct paths or whole-catalog/exact-album selection. |
| Independent generation | Caption-only and tag-only requests, zero labels, partial failure, HEIC/RAW decoding, model reuse, and worker crash/timeout recovery. |
| Review files | Durable writes, null versus empty approvals, original suggestions retained, malformed records reported, compatible pending reuse, and no automatic approval of older review work. |
| Native writes | Default-caption and Florence-tag boundaries, legacy namespace handling, atomic markers, preserved unrelated metadata, and no schema changes. |
| Conflict detection | Changed source, catalog identity, manual caption, or targeted tags block stale application; unrelated metadata changes are preserved. |
| Crash recovery | Stop after preparation, after catalog commit, and before local receipt; replay does not overwrite newer metadata or repeat successful inference. |
| Locks and storage failures | Single Fovea writer, bounded SQLite lock retry, failed backups/JSON writes, and persistent write failure stopping automatic generation. |
| Command integration | Analyze never writes the catalog; apply never imports/loads the model; run uses the shared stages; progress and exit status distinguish failure stages. |
| Backup and restore | Unique consistent application-session backups pass integrity checks and restore the disposable catalog; original media remains unchanged. |

Each implementation step adds its focused tests. When test execution is
authorized, use the smallest relevant selectors first; after integration:

```bash
uv run --locked pytest -q
python3 scripts/lint.py
openspec validate add-cli-analysis-workflow --strict
```

Future MobileCLIP validation starts from the
[MobileCLIP comparison](MOBILECLIP_COMPARISON.md), including compatible
photo/text embeddings, representative retrieval quality, latency, and peak
memory on the target Mac.

Fixture results do not prove compatibility with every digiKam version.
Use fake providers for automated workflow tests; model downloads and private
catalogs are not test prerequisites.

## Manual CLI checklist

Use a disposable catalog with JPEG, HEIC, and RAW samples. Close digiKam before
any `run` or `apply`. Use `uv run --locked --no-dev fovea` to invoke the commands.

1. Enable Florence and both outputs. Run `analyze` with an image file and a
   folder containing nested images. Confirm the direct results are reviewable
   and catalog-free; compare catalog and original-file hashes. Run `analyze`
   without a path and with unsupported explicit files to verify they are rejected.
2. Edit only `approved.tags` in one record. Run `apply --run RUN_ID` and confirm
   the edited tags land in digiKam without changing the unapproved caption or
   the generated suggestions in JSON. Also try `[]` on another photo: its
   applied marker should prevent repeated missing-tag inference.
3. Run `run --all-albums` on the copy to override a configured `catalog.album_ids`
   subset. Also run `run` with direct files/folders; exercise caption/tag
   `true` and `false` independently, including a manual or translated caption
   and unrelated tags. Confirm an unknown album or empty YAML selection is rejected.
4. Hold a SQLite write lock against the disposable catalog, apply an approved
   result, release the lock, and retry the same run without inference. Separately,
   change a targeted caption or source after analysis and confirm a conflict.
5. Run `PRAGMA integrity_check` on a pre-write `*.backup.db` from the run
   directory. Restore a copy to a separate disposable catalog location, open it
   in digiKam, and verify the original catalog metadata and media hashes.

Interrupted-commit cases require controlled fault injection in fixture tests;
do not kill a process against a real working catalog to simulate them.

## Historical Florence-2 evidence

### Earlier Settings workflow

Before the CLI redesign, a synthetic one-photo catalog completed the Settings Run workflow using the
pinned Florence model. Its caption was saved, the pre-write backup passed
`integrity_check`, and the original image still matched the analyzed SHA-256.
Reopening/rescanning a real digiKam catalog remains **NOT RUN**.

### Isolated CLI smoke evidence

**Status: NOT RUN for production quality, latency, and peak-memory acceptance**

- Runtime: macOS 27.2, ARM64, Python 3.9.6, PyTorch 2.7.1, Transformers 4.49.0,
  Pillow 11.1.0, and the MPS backend.
- Host memory: 17,179,869,184 bytes.
- Provider/model: `florence-2`, `microsoft/Florence-2-base-ft`, revision
  `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e`.
- Input: isolated 640x480 JPEG with SHA-256
  `8cd28b372908bcaa704a438965f8de47238c9514d5efefa89c510b82032f9d18`.
- Command:
  `uv run --locked --extra florence fovea-caption --photo <isolated-photo>`
- The first run observed 21,794.34 ms end-to-end provider latency and
  1,899,511,808 bytes peak worker RSS while downloading and loading the model.
- The next run observed 4,630.05 ms end-to-end provider latency and 1,772,388,352
  bytes peak worker RSS with the model files cached.
- Caption: "A light green car is parked in front of a yellow building. There is
  a brown door on the building behind the car."

This verifies the isolated command and MPS smoke path, but it is not caption
quality, latency, or peak-memory acceptance. Run the command
on the target Mac with several representative isolated photos, score caption
quality, and record cold and steady-state latency plus peak RSS before selecting
any production worker count. The implementation is bounded to one in-flight
request; that safety limit is not a measured production concurrency default.

## Blocking conditions

- Lost review results, unsafe writes, or overwritten newer metadata block application.
- A visible application marker is not proof that a result is current for a source/model.
- JSON or backup failures must not be hidden behind a successful application report.
- Worker concurrency that exceeds the verified memory limits blocks production use.
- Lost manual metadata, corrupt catalogs, unbounded locks, or inability to restore from a consistent backup block production use.
- A model that does not meet the verified memory, privacy, cost, or quality requirements must not be selected for production.

## Required evidence

Record each gate as:

```text
PASS | FAIL | BLOCKED | NOT RUN
Versions and commits:
Command:
Expected:
Observed:
Logs or artifacts:
Limitations:
```

Compilation alone is not validation. Keep exact commands, inputs, and observed output so another person can reproduce the result.
