# Design

> Historical design: [add-cli-analysis-workflow](../add-cli-analysis-workflow/design.md)
> supersedes the web interface and subtree-based operator selection below.
> Its CLI retains the reader, catalog-only discovery, and source-safety
> boundaries established here.

## Context

See `proposal.md` for the motivation and `specs/catalog-discovery/spec.md` for the behavior contract. The repository currently has documentation but no Python package, application entry point, dependency manifest, or catalog fixture. digiKam catalog access must use its native SQLite schema without adding tables, triggers, indexes, or Fovea records.

The first implementation exposes a small Python discovery service and a minimal local `/settings` page for testing a real digiKam database connection. Catalog database paths, album-root paths, and resolved source paths are privileged request-time inputs and internal outputs; ordinary responses and logs must omit them. This UI is a connection diagnostic, not the broader operator console or a persistent configuration system.

## Goals / Non-Goals

**Goals:**

- Open and query a local digiKam SQLite catalog safely in read-only mode.
- Validate a deliberately small, versioned compatibility contract before returning results.
- Discover photos only from catalog records in configured album subtrees.
- Resolve files within allowed album roots and reject path traversal or escaping symlinks.
- Produce deterministic Fovea media references and redacted public records.
- Confirm real-catalog readability through a loopback-only `/settings` page and redacted server log event.
- Test behavior with a disposable catalog fixture and no private media.

**Non-Goals:**

- Implementing the broader operator UI, REST API, jobs, scanning schedules, analysis controls, or persistent service configuration.
- Discovering videos or recursively scanning arbitrary folders.
- Reading or writing native tags, ratings, comments, groups, or Fovea properties.
- Persisting analysis, embeddings, service configuration, or operational state.
- Supporting every digiKam schema version or defining the final cross-reimport identity algorithm.

## Decisions

### Isolate digiKam schema knowledge behind a reader boundary

Introduce a catalog reader interface that accepts a catalog configuration and returns typed album, photo, and issue data. Its SQLite implementation owns all joins and schema-specific table or column names. Application code consumes the Fovea domain records rather than raw rows.

The minimum adapter queries album roots, album membership, image identity, image name, media category, and the catalog-provided source fingerprint. The implementation will record the tested digiKam schema version in compatibility metadata and reject missing required fields before discovery.

Alternative considered: query the database directly from future services. That would spread native schema assumptions through the application and make migration to another catalog version or backend much more expensive.

### Use SQLite read-only connections with defensive per-connection settings

Open the catalog through a URI with `mode=ro`, disable extension loading, and set `PRAGMA query_only=ON` on the connection. Use only parameterized `SELECT` statements. Do not use `immutable=1`, because that can ignore live WAL content and return stale catalog state.

Validate table and column compatibility through SQLite metadata after opening. Discovery closes the connection before returning, so later consumers receive plain records rather than connection-backed objects.

Alternative considered: copy the database before every read. A snapshot copy is useful for backup validation but would not provide a clean live read path and would need special handling for WAL and shared files.

### Represent folder scope as catalog records, not arbitrary paths

Configuration identifies selected catalog albums or album-relative identifiers. The reader resolves those identifiers through `AlbumRoots` and `Albums`, then includes the selected album and descendants. A public caller cannot request an arbitrary filesystem subtree.

Album roots and resolved source files are kept in an internal record. A redacted discovery record contains the Fovea reference, album-relative location, display name, media kind, source fingerprint, and resolution status, but not database paths, absolute source paths, or native numeric identifiers.

Alternative considered: accept glob or absolute-path filters. That would expand the authorized filesystem boundary and couple selection to local path layout rather than catalog ownership.

### Resolve paths once and enforce root containment

For each catalog record, join the configured allowed album-root path with the album-relative path and image name. Resolve the result with filesystem semantics and require the resolved file to be a readable regular file whose resolved path is contained by one of the resolved allowed roots.

If the path is absent, unreadable, or escapes the root, report a typed unresolved issue for that media reference instead of scanning for a replacement. This prevents a stale record, `..` segment, or symlink from authorizing unrelated filesystem access.

Alternative considered: trust catalog paths without canonicalization. That would permit stale or malicious path data to address files outside configured roots.

### Derive opaque references from catalog identity

Create a versioned Fovea reference from a SHA-256 digest of a namespace plus the catalog-provided source identity. Do not include a native numeric image ID, absolute path, or reversible encoded path. The same unchanged catalog identity yields the same reference.

This is a bounded discovery identity, not yet the final move/reimport reconciliation scheme. That lifecycle behavior remains a later catalog-identity validation gate.

Alternative considered: use the native image ID as the public reference. Those IDs are unstable across reimports and expose catalog internals.

### Return a complete batch plus per-item resolution issues

Discovery performs configuration, schema, and folder-scope validation before iterating. Invalid catalog configuration or folder selection fails the whole operation with a typed error and no result batch. Per-photo source problems are represented as explicit issues alongside valid photos so one missing original does not hide all other cataloged work.

The first consumer API is an in-process Python call, not HTTP. Public records are redacted DTOs; internal resolved sources are available only through a distinct privileged method used by trusted analysis code.

Alternative considered: fail on the first missing file. That is simpler but makes large real catalogs unusable because one stale record blocks all discovery.

### Add a thin local connection-check UI

Run a loopback-only Python web service with a server-rendered `/settings` page. The page accepts one catalog database path, submits a connection-test request to the same service, and renders a pass/fail status. The route delegates all database behavior to a connection-check method on the catalog service; browser code never queries SQLite and receives no raw database or media paths.

A successful check confirms that the file exists, opens in `mode=ro`, passes compatibility validation, and executes a bounded sample query. The response may include the supported schema identifier, photo count, and album-root count. Failures map to stable categories such as `not_found`, `not_readable`, `not_sqlite`, `unsupported_schema`, and `catalog_locked`, with a short operator action.

Emit one structured log event per attempt containing status, error category, schema compatibility, safe counts, and a duration. Do not log the submitted path or any exception string until path-bearing content has been removed. The path remains request-scoped and is not persisted.

Alternative considered: a CLI-only checker. It would meet the technical validation but would not answer the requested operational question through the service UI. The initial page is intentionally small instead of starting the full REST and operator-control API.

### Keep the first implementation dependency-light

Use Python's standard library `sqlite3`, `pathlib`, `dataclasses`, and hashing for discovery. Add a conventional `pyproject.toml` and `pytest` for development tests. No database ORM or web framework is needed for this boundary.

Alternative considered: introduce SQLAlchemy now. Its abstractions would not remove the need to understand digiKam's native schema and would add a dependency before an application stack is selected.

## Risks / Trade-offs

- [The installed digiKam schema differs from the fixture] → Record the exact catalog version and schema; fail with a compatibility error instead of silently issuing partial queries.
- [A read-only SQLite connection sees active catalog concurrency] → Use bounded timeouts and `mode=ro`; validate behavior with digiKam closed and, later, in the separate concurrent-access gate.
- [Symlinks or stale album roots point outside authorized media] → Canonicalize paths and require resolved containment before returning an internal source.
- [A catalog-provided fingerprint is absent or weak] → Treat supported identity fields as compatibility requirements and reject otherwise; defer cross-reimport identity guarantees.
- [Photo classification differs across digiKam versions] → Use catalog metadata for classification and test supported representative formats rather than relying only on filename extensions.
- [Detailed errors could reveal local paths] → Keep raw paths in structured internal exception details when needed for local diagnostics, and serialize only redacted error codes and Fovea references.
- [A very large catalog makes discovery memory-heavy] → Query only selected album subtrees and define bounded iteration/pagination before connecting discovery to a service API.
- [A settings page could expose privileged local paths or accept remote submissions] → Bind to loopback by default, redact responses and logs, and keep requests out of persistent configuration.
- [A UI health indicator could imply full discovery works when only connection validation passed] → Label the result as catalog read compatibility and separately report schema/query checks; do not claim source-file resolution succeeded.

## Migration Plan

1. Add packaging and test scaffolding without changing existing documentation behavior.
2. Add a synthetic disposable catalog fixture and filesystem tree that represent only the minimum supported native schema.
3. Implement schema validation, scoped discovery, reference generation, and path resolution behind the catalog reader boundary.
4. Run unit and fixture integration tests, including hash checks proving that catalog database files and media remain unchanged.
5. Run the local service and exercise `/settings` with an isolated catalog, then verify the visible status and redacted log output.
6. Record any tested real-catalog evidence separately; do not commit private databases, submitted paths, or originals.

Rollback consists of stopping the local service and removing the new Python discovery package and tests. This change writes nothing to the catalog and persists no settings, so no catalog-side migration or data cleanup is required.

## Open Questions

None for this planning increment. Exact fixture schema details and the catalog version supported by the first adapter will be captured as test evidence during implementation; they do not change the public contract above.
