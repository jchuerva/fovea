# Proposal

> Historical scope: [add-cli-analysis-workflow](../add-cli-analysis-workflow/proposal.md)
> replaces the connection-check UI and operator subtree selection with CLI
> validation and exact/all-album selection. Read-only discovery and source
> containment remain required.

## Why

Fovea needs a verified way to discover photos already represented in a digiKam catalog without modifying the catalog, original media, or unrelated files. Establishing this read-only boundary first gives later model workflows a safe, stable source of media and prevents catalog assumptions from becoming implementation bugs.

## What Changes

- Open a configured digiKam SQLite catalog in read-only mode and validate the minimum schema Fovea needs.
- Discover cataloged photos and resolve their absolute source files through catalog records only.
- Filter discovery to explicitly selected catalog folders without scanning arbitrary filesystem paths.
- Return a stable logical media reference and source identity information without exposing sensitive paths in ordinary responses.
- Fail clearly on unsupported schemas, missing catalog roots, inaccessible databases, or unresolved media files while leaving the catalog and originals unchanged.
- Provide a minimal local `/settings` page where an operator can submit a digiKam database path, test its connection, and see a clear read success or categorized failure.
- Emit a redacted connection-test log event for server-side diagnosis without recording database or media paths.
- Add isolated fixtures and verification that discovery performs no writes to the catalog database.

## Capabilities

### New Capabilities

- `catalog-discovery`: Read cataloged photos safely, scope them to selected catalog folders, and resolve their media sources without modifying the catalog or originals.

### Modified Capabilities

None.

## Impact

- Introduces the first Python package structure, SQLite catalog reader, discovery domain types, configuration validation, and tests.
- Adds a small local-only Python web adapter and a server-rendered `/settings` form for connection checks.
- Reads the native digiKam database and original media paths but does not create a service-owned database or index.
- Requires an isolated digiKam fixture and representative photos for implementation validation.
- Establishes catalog access and path-resolution contracts used by future job scheduling, analysis, and UI work.
