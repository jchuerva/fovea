# Fovea validation plan

This is a proof plan for the design contracts. Automated fixtures and isolated smoke evidence do not prove production acceptance; record reproducible evidence for each gate.

## Safety rules

- Use an isolated, disposable catalog and test media.
- Do not attach production catalogs or private originals.
- Keep private media, database copies, credentials, and tokens out of Git.
- Record the catalog application version, operating system, architecture, dependency versions, and commits used.
- Restore a baseline between destructive tests.
- Close the catalog application before file-level backups; use the SQLite backup API for live backups.
- Mark every unexecuted check as `NOT RUN`.

## Validation gates

| Gate | Acceptance evidence |
|---|---|
| Native schema | Record the exact catalog version, table/trigger/index definitions, and a passing baseline `integrity_check`. No schema change is observed. |
| Catalog reads | Resolve paths, types, tags, ratings, comments, relations, and groups with real isolated fixtures. |
| External writes | Add namespaced Fovea records without losing manual tags, comments, ratings, captions, or unrelated properties. |
| Property persistence | Values survive service restart, catalog rescan, maintenance, and upgrade behavior selected for the POC. |
| Identity lifecycle | Rename, move, copy, delete/reimport, paired-source handling, and native ID changes have documented reconciliation behavior. |
| Concurrent access | A catalog application and external Fovea writes do not corrupt data, lose updates, or cause unbounded locks. |
| Payload size | Measure representative 10 KB, 100 KB, 1 MB, and 10 MB property payloads for storage and latency behavior. |
| Derived index | Deterministic vectors can be stored, indexed, searched, deleted, and rebuilt to equivalent results without original media or inference. |
| Incremental index updates | Changes, deletions, and an interrupted rebuild recover without stale results or a corrupt final index. |
| Model provider | Validate Florence-2 captions first, then MobileCLIP image/text embeddings. Record quality, latency, peak RAM, failure modes, cost, privacy behavior, and model/version provenance using representative isolated inputs. |
| Provider configuration | Select providers independently by capability; reject unsupported capabilities and record the selected model revision with each result. |
| Semantic photo/video search | Verify MobileCLIP text queries match compatible photo and sampled-video-frame embeddings, reject incompatible embedding spaces, and return cataloged media references with matched-frame timestamps for videos. Record retrieval quality and validate sampling, video ranking, and index recovery on isolated photos and videos. |
| Python runtime and isolation | Verify supported Python/runtime versions, reproducible environment setup, and that an inference-worker failure does not take down the API or operator controls. |
| Worker limits | Measure peak memory and throughput at configured concurrency; increasing workers must not unintentionally load multiple model copies beyond the verified memory budget. |
| Discovery and controls | Verify configured catalog folders and scan intervals, and exercise pause, resume, skip, and stop without losing or duplicating job state. |
| Operator UI | Verify database/folder configuration, worker controls, error redaction, and accurate summaries across restart and recovery. |
| Processed marker | Verify the marker identifies media type, provider/model revision, and analysis time; changed sources or model revisions are detected as stale. Confirm that user tags and other manual metadata are preserved. |
| Backup and restore | A consistent backup restores catalog records and permits a complete index rebuild. Original file hashes remain unchanged. |
| REST contract | Bounded requests, typed filters, stable media references, authorization, errors, job status, and sensitive-data logging are tested. |

Test storage and index behavior at representative scales of 1,000, 10,000, and 100,000 items, with 500,000 optional. Synthetic results are performance evidence only, not proof of production behavior.

## Read-only catalog discovery

Run the implemented discovery and settings checks with:

```bash
uv run --locked pytest -q tests/test_reader.py tests/test_discovery.py tests/test_web.py
```

Expected evidence:

- The catalog connection opens with SQLite `mode=ro` and rejects an attempted write.
- Unsupported schema fields fail with a typed error before discovery returns results.
- Only cataloged photos from the selected album subtree are returned; unindexed and non-photo media are excluded.
- Missing, traversal, directory, and symlink-escape sources are reported without raw paths.
- Catalog database and original-media hashes are unchanged after discovery and `/settings` checks.
- `/settings` is reachable only through a loopback host and reports success or a stable error category.
- Each connection check emits one JSON log record without the submitted database or media paths.

These fixture tests prove the read-only contract against the documented synthetic digiKam schema. They do not prove compatibility with a real catalog. For that final check, start `uv run --locked --no-dev fovea`, select the real local database at `/settings`, and record the visible result and redacted terminal event without committing the private path or database.

## Florence-2 caption trial

### Settings workflow

Run the provider configuration, Settings, and write-safety fixture checks:

```bash
uv run --locked pytest -q tests/test_provider_settings.py tests/test_web.py tests/test_catalog_analysis.py
```

On an isolated disposable digiKam catalog, test its connection, enable
Florence, select one album without its subalbums, close digiKam, confirm catalog
writes, and click Run. Verify only the selected album is processed, the progress
bar reaches the total, and the OK, failed, and skipped counts agree. Check the
pre-write backup, filled empty captions and `florence/…` object tags after
reopening digiKam, unchanged manual descriptions/tags, and unchanged
original-media hashes. Verify unresolved selected collections require a local
folder and provider choices survive a service restart. Verify the optional
replacement mode updates only `x-default` captions and Florence tags, and that
private records under Git-ignored `.fovea/runs/` identify each photo and album.

A synthetic one-photo catalog completed the Settings Run workflow using the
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

- Routine property loss or unsafe external writes block the proposed catalog-write model.
- An index that requires original media or inference to rebuild blocks the derived-index design.
- A visible processed tag without reliable model and source provenance must not be accepted as the sole evidence that analysis is current.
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
