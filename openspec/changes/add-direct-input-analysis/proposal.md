# Proposal

## Why

Catalog selection currently couples inference to a digiKam database. Operators
need to review suggestions for selected files or folders before choosing a
catalog, including when those files are not yet indexed.

## What Changes

- Add `fovea analyze [options] PATH [PATH ...]` for direct files and recursive
  folders, without a database read or catalog-dependent eligibility checks.
- Save reviewable v2 records with absolute canonical source paths and SHA-256,
  but no catalog identity, native IDs, or catalog metadata at generation time.
- Bind direct-input runs using `fovea apply --run ID --database /absolute/path/to/digikam4.db`.
  Match exact canonical source paths and verify identity and fingerprints before
  applying approved outputs. Evaluate missing-mode eligibility at apply time.
- Retain catalog-scope `analyze` without positional paths and automatic `run`,
  including their existing target binding and safety behavior.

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
