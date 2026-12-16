# Proposal

## Why

Catalog selection currently couples inference to a digiKam database. Operators
need to review suggestions for selected files or folders before choosing a
catalog, including when those files are not yet indexed.

## What Changes

- Make `fovea analyze [options] PATH [PATH ...]` require direct files and recursive
  folders, without a database read or catalog-dependent eligibility checks.
- Configure independent caption/tag generation controls as YAML booleans (`true`
  or `false`), with matching CLI literals.
- Save reviewable v2 records with absolute canonical source paths and SHA-256,
  but no catalog identity, native IDs, or catalog metadata at generation time.
- Bind direct-input runs using `fovea apply --run ID --database /absolute/path/to/digikam4.db`.
  Match exact canonical source paths and verify identity and fingerprints before
  applying approved outputs. Conservatively skip existing metadata at apply time.
- Require `run` to accept image paths/folders, composing direct-input analysis
  with automatic approval and application. Do not expose album selection.
- Persist the configured catalog identity for path-based automatic runs so
  `apply --run ID` can safely resume a failed write without repeating inference.

## Capabilities

### New Capabilities

- `direct-input-analysis`: Catalog-independent file and folder selection,
  generation, and reviewable v2 records.
- `direct-input-application`: Explicit catalog binding and safe application
  of approved direct-input results.

### Modified Capabilities

None published in `openspec/specs/`. This change refines the active
`add-cli-analysis-workflow` specifications: newly invoked `analyze` and `run`
require explicit image paths or folders. Existing catalog-scope manifests and
apply compatibility remain supported, but no public run option selects albums.
Existing write, approval, backup, and recovery protections remain in force.

## Impact

CLI parsing, selection, configuration, result storage, catalog matching and
application support the direct-input workflow. Existing catalog-scope runs
remain usable; legacy unsupported records must not become replayable by accident.
