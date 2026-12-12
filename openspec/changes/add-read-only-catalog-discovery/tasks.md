# Tasks

> Completed historical checklist. The
> [CLI follow-on](../add-cli-analysis-workflow/tasks.md) replaces the web-facing
> work and operator subtree selection; it does not invalidate the completion
> evidence recorded by these unchanged checkboxes.

## 1. Python project scaffolding

- [x] 1.1 Add a conventional `pyproject.toml` and the `fovea.catalog` package skeleton, then verify the package imports and `python -m pytest` starts successfully
- [x] 1.2 Add typed domain records, public redacted records, configuration types, and catalog discovery errors, then verify unit tests cover construction and serialization without native IDs or absolute paths

## 2. Disposable digiKam fixture

- [x] 2.1 Add a synthetic SQLite catalog fixture with album roots, nested albums, cataloged photos, a video, an unrelated unindexed photo, and missing/escaping sources, then verify fixture creation is isolated to `tmp_path`
- [x] 2.2 Add a small real-file fixture and hashing helper, then verify tests can record SHA-256 values for catalog database files and original media before and after discovery
- [x] 2.3 Record the supported fixture schema and catalog version assumptions in developer documentation, then verify each required table and column maps to a named compatibility check

## 3. Read-only catalog reader

- [x] 3.1 Implement read-only SQLite opening with `mode=ro`, disabled extension loading, a bounded timeout, and `query_only=ON`, then verify a write attempted through the reader connection fails
- [x] 3.2 Implement metadata-based compatibility validation for the minimum digiKam schema and identity fields, then verify supported fixtures pass and fixtures missing each required field fail atomically with a typed error
- [x] 3.3 Implement catalog-album scope validation and subtree querying with parameterized SQL, then verify selected descendants are included while unselected and unindexed media are excluded
- [x] 3.4 Implement versioned opaque media references from catalog source identity, then verify repeated discovery is deterministic and outputs contain neither native IDs nor reversible source paths

## 4. Safe source resolution

- [x] 4.1 Resolve catalog candidates to existing readable regular files within resolved album roots, then verify successful JPEG and RAW-representative fixture records return privileged internal sources
- [x] 4.2 Reject missing files, directory targets, `..` traversal, and symlink escapes, then verify typed issues identify only Fovea references and valid photos remain available
- [x] 4.3 Exclude catalog records classified as non-photo media, then verify videos do not appear in public or privileged photo results

## 5. Discovery service contract

- [x] 5.1 Implement a discovery service that completes catalog and folder-scope validation before returning a result, then verify invalid configuration returns no partial batch
- [x] 5.2 Separate privileged resolved sources from redacted public discovery records, then verify ordinary serialization and logged errors contain no database or filesystem paths
- [x] 5.3 Verify end-to-end discovery leaves catalog database files and original media hashes unchanged and only returns cataloged photos from the selected folders

## 6. Documentation and integration verification

- [x] 6.1 Add concise setup and discovery usage to the project README, then verify the documented Python command runs against the disposable fixture
- [x] 6.2 Add the read-only catalog-discovery validation command and expected evidence to `docs/VALIDATION.md`, then verify every safety assertion maps to an executable test
- [x] 6.3 Add a loopback-only `/settings` route and server-rendered form, then verify rendering on the default host and a rejected non-loopback host configuration
- [x] 6.4 Wire the connection-test action to read-only schema and sample-query checks, then verify the UI reports supported catalogs as readable and errors are categorized without echoing submitted paths
- [x] 6.5 Emit one redacted structured log event per connection attempt, then verify success and failure logs contain status, category, counts, and duration but no database or media path
- [x] 6.6 Add browser-level or HTTP integration tests for `/settings`, then verify a disposable catalog shows success and catalog files remain unchanged
- [x] 6.7 Add concise instructions for starting the service, opening `/settings`, and locating connection-check logs to the README, then verify the documented steps run as written
- [x] 6.8 Run `python -m pytest`, the configured lint command, and `openspec validate add-read-only-catalog-discovery --strict`, then verify all complete with no failures

## Workflow follow-up

- Apply this change only in a new explicitly requested implementation turn.
- Verify the implemented change, sync or archive the OpenSpec specs when the implementation is accepted, and record the validation evidence.
