# Fovea validation plan

The [CLI workflow](../openspec/changes/add-cli-analysis-workflow/proposal.md)
is specified but not implemented yet. Its checks below are **NOT RUN**.
Historical model smoke evidence is retained separately and does not validate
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

| Gate | Acceptance evidence |
|---|---|
| Configuration | Defaults, YAML, and explicit CLI precedence; unchanged YAML; invalid fields/types, models, paths, and album selections fail before setup. |
| Selection and reads | Whole-catalog and exact-album selection; non-photo/unindexed exclusions; no unnecessary source resolution or inference; unchanged catalog/original hashes for analyze. |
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

Fixture results do not prove compatibility with every digiKam version.
Use fake providers for automated workflow tests; model downloads and private
catalogs are not test prerequisites.

## Manual CLI checklist

After implementation, use a disposable catalog with JPEG, HEIC, and RAW samples:

1. Configure one exact album, enable Florence, and analyze. Check progress,
   per-photo identification, independent outputs, and unchanged catalog/media.
2. Edit only approved tags in one record. Apply its run and confirm that the
   unapproved caption stays unchanged.
3. Approve a caption and an empty tag list. Verify independent markers and
   no repeated missing-tag inference.
4. Exercise missing, off, and replace independently. Preserve translated
   captions, titles, manual tags, and other photos.
5. Omit albums for a whole-catalog run; reject empty/invalid selections.
6. Hold a write lock, attempt application, release it, and retry. Confirm saved
   outputs survive and Florence is not rerun.
7. Change a targeted caption or source after analysis. Confirm a visible
   conflict rather than an overwrite.
8. Check the consistent backup and restore it to a separate disposable path.
   Record integrity results and unchanged original-file hashes.

Interrupted-commit cases require controlled fault injection in fixture tests;
do not kill a process against a real working catalog to simulate them.

## Historical Florence-2 evidence

### Earlier Settings workflow

Before the CLI redesign, a synthetic one-photo catalog completed the Settings Run workflow using the
pinned Florence model. Its caption was saved, the pre-write backup passed
`integrity_check`, and the original image still matched the analyzed SHA-256.
Reopening/rescanning a real digiKam catalog remains **NOT RUN**.

### Isolated CLI smoke evidence

**Status: BLOCKED for production-memory acceptance**

- Runtime: macOS 27.2, ARM64, Python 3.9.6, PyTorch 2.7.1, Transformers 4.49.0,
  Pillow 11.1.0, and the MPS backend.
- Host memory: 17,179,869,184 bytes (16 GB). The target memory budget is 8 GB,
  so this smoke host cannot provide the required target-Mac evidence.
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
quality, latency, or peak-memory acceptance for the 8 GB target. Run the command
on that target with several representative isolated photos, score caption
quality, and record cold and steady-state latency plus peak RSS before selecting
any production worker count. The implementation is bounded to one in-flight
request; that safety limit is not a measured production concurrency default.

## Blocking conditions

- Lost review results, unsafe writes, or overwritten newer metadata block application.
- A visible application marker is not proof that a result is current for a source/model.
- JSON or backup failures must not be hidden behind a successful application report.
- Worker concurrency that exceeds the verified memory budget blocks production use.
- Lost manual metadata, corrupt catalogs, unbounded locks, or inability to restore from a consistent backup block production use.
- A model that does not meet the verified memory, privacy, cost, or quality target must not be selected for production.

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
