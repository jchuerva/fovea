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
- Let `run` accept either image paths/folders or its existing catalog selection.
  Path-based `run` composes direct-input analysis with automatic approval and
  application; catalog selection remains available when no paths are supplied.

## Capabilities

### New Capabilities

- `direct-input-analysis`: Catalog-independent file and folder selection,
  generation, and reviewable v2 records.
- `direct-input-application`: Explicit catalog binding and safe application
  of approved direct-input results.

### Modified Capabilities

None published in `openspec/specs/`. This change refines the active
`add-cli-analysis-workflow` specifications: catalog-only selection, eligibility,
recorded catalog identity and metadata preconditions apply to catalog-scope
runs, not direct-input generation. Direct-input binding is an explicit exception
to the existing prohibition on retargeting a saved catalog-scope run. Existing
write, approval, backup, and recovery protections remain in force.

## Impact

CLI parsing, selection, configuration, result storage, catalog matching and
application support the direct-input workflow. Existing catalog-scope runs
remain usable; legacy unsupported records must not become replayable by accident.
