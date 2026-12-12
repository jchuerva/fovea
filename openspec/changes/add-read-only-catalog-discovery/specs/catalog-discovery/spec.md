# Spec Delta

> Historical contract: [add-cli-analysis-workflow](../../../add-cli-analysis-workflow/proposal.md)
> supersedes the settings UI, ephemeral operator configuration, and subtree
> selection requirements below. Read-only catalog access and source protection
> remain applicable to the CLI.

## Purpose

Lets Fovea discover photos from an existing digiKam catalog through a safe, read-only boundary that future analysis workflows can reuse.

## ADDED Requirements

### Requirement: Open catalogs read-only
Fovea MUST open catalog databases in a mode that prevents schema or data changes, and it MUST NOT modify original media during discovery.

#### Scenario: Catalog and originals remain unchanged
- **WHEN** Fovea discovers photos from an isolated catalog
- **THEN** catalog database files and original media retain their original hashes

#### Scenario: A write is attempted by discovery
- **WHEN** a discovery operation attempts to execute a write against the catalog connection
- **THEN** the operation fails without changing the catalog

### Requirement: Validate catalog compatibility
Fovea MUST reject a catalog that does not contain the minimum digiKam schema and identity fields required for photo discovery.

#### Scenario: Supported catalog
- **WHEN** the configured database has the required catalog records, album roots, and photo identity fields
- **THEN** Fovea accepts it for discovery

#### Scenario: Unsupported schema
- **WHEN** a configured database is missing a required table or field
- **THEN** Fovea reports a typed compatibility error and returns no partial discovery results

### Requirement: Discover cataloged photos only
Fovea MUST derive discovery candidates from catalog records and MUST NOT recursively scan filesystem directories for unindexed media.

#### Scenario: Catalog record without a nearby unrelated file
- **WHEN** a cataloged folder contains another media file that has no catalog record
- **THEN** Fovea includes only the cataloged photo in discovery results

#### Scenario: Catalog contains non-photo media
- **WHEN** a catalog record represents media outside the supported photo scope
- **THEN** Fovea excludes that record without treating the catalog as invalid

### Requirement: Limit discovery to selected catalog folders
Fovea MUST restrict results to the explicitly selected catalog folder scope, including descendants of selected folders.

#### Scenario: Selected folder subtree
- **WHEN** the operator selects a catalog folder
- **THEN** Fovea returns cataloged photos in that folder and its descendants

#### Scenario: Cataloged photo outside the selected scope
- **WHEN** another cataloged folder exists outside the selected scope
- **THEN** Fovea does not return photos from that folder

#### Scenario: Selected scope is not part of the catalog
- **WHEN** a requested folder is absent from the configured catalog
- **THEN** Fovea reports a folder-scope error and returns no results

### Requirement: Resolve cataloged source files
Fovea MUST resolve each discovered photo to an existing readable file under an allowed catalog album root before exposing it to a downstream analysis workflow.

#### Scenario: Cataloged photo resolves successfully
- **WHEN** catalog album-root and item fields identify an existing readable file
- **THEN** Fovea returns the resolved source internally for that photo

#### Scenario: Missing source file
- **WHEN** a catalog record points to a file that no longer exists or cannot be read
- **THEN** Fovea reports the photo as unresolved and does not pass a fabricated path downstream

#### Scenario: Resolved path leaves its album root
- **WHEN** path resolution would place a source outside an allowed catalog album root
- **THEN** Fovea rejects that source as outside the authorized scope

### Requirement: Provide stable discovery references
Fovea MUST assign every discovered photo a stable, opaque reference that does not disclose the native database identifier or raw filesystem path.

#### Scenario: Repeated discovery of unchanged input
- **WHEN** Fovea discovers the same unchanged catalog photo more than once
- **THEN** each result uses the same stable reference

#### Scenario: Catalog-native identifier is not public
- **WHEN** Fovea returns a discovery result to a caller
- **THEN** the result identifies the photo through the Fovea reference rather than a native numeric database identifier

### Requirement: Keep sensitive paths internal
Fovea MUST keep database locations and resolved media paths out of ordinary discovery responses, logs, and error messages.

#### Scenario: Ordinary discovery response
- **WHEN** a caller lists discovered photos
- **THEN** the response omits raw database and filesystem paths

#### Scenario: Unresolved source error
- **WHEN** source resolution fails
- **THEN** the reported error identifies the Fovea reference without embedding the raw failing path

### Requirement: Fail discovery atomically
Fovea MUST return no partial result set when catalog validation or the requested folder scope is invalid.

#### Scenario: Invalid discovery configuration
- **WHEN** catalog compatibility or folder-scope validation fails before iteration
- **THEN** Fovea reports the error and returns no discovered photos

### Requirement: Confirm catalog readability in the local settings UI
Fovea MUST provide a local `/settings` page where an operator can test a submitted digiKam database path and see a clear success or failure result.

#### Scenario: Readable catalog
- **WHEN** the operator submits a readable, compatible digiKam database path
- **THEN** `/settings` reports that the catalog is readable, identifies the supported schema, and shows safe diagnostic counts without modifying the catalog

#### Scenario: Unreadable or incompatible catalog
- **WHEN** the submitted path is missing, inaccessible, not a SQLite database, or has an unsupported schema
- **THEN** `/settings` reports a categorized actionable failure and never renders a success state

### Requirement: Redact connection diagnostics
Fovea MUST keep submitted database paths and resolved media paths out of connection-check responses and logs.

#### Scenario: Successful connection check
- **WHEN** a catalog connection check succeeds
- **THEN** the UI and log event expose status, compatibility, and safe counts but not the raw database path

#### Scenario: Failed connection check
- **WHEN** a catalog connection check fails
- **THEN** the UI and log event expose a stable error category and remediation but not the raw failing path

### Requirement: Keep connection checks local and ephemeral
Fovea MUST bind its initial settings UI to local loopback access and MUST NOT persist submitted database paths as part of a connection test.

#### Scenario: Start the settings service
- **WHEN** Fovea starts its local settings service with default networking
- **THEN** the service listens only on a loopback address

#### Scenario: Test a catalog path
- **WHEN** an operator tests a catalog path
- **THEN** Fovea uses it for that request only and stores no copy in service-owned state
