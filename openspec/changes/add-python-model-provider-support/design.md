# Design

## Context

See `proposal.md` for motivation. The current repository contains design documents, not an implementation. The design assumes an existing SQLite-based media catalog, a local Mac mini M4 with 16 GB RAM as the initial target, and isolated catalog testing before external writes.

## Goals / Non-Goals

**Goals:**

- Use Python for the service, operator UI/API, scheduling, persistence, indexing, and model integrations.
- Allow provider and model revision selection by analysis capability.
- Keep inference isolated from the service's API and operator controls.
- Make analysis status traceable to the source and model that produced it.

**Non-Goals:**

- Selecting a final production Florence-2 variant; this change includes a caption trial and measurements, not a production-model commitment.
- Implementing MobileCLIP embeddings, video processing, semantic search, or Apple Vision integration in this change.
- Selecting a production web framework, vector engine, authentication mechanism, or database-write strategy.
- Implementing the full operator service or changing the native catalog schema.

## Decisions

### Use Python throughout the application

The service and inference workers use Python. Integrate Florence-2 captions first, followed by MobileCLIP image/text embeddings in a separate change; using Go for service orchestration would add a second language, toolchain, and cross-language contract without removing the need for an inference process.

Alternative considered: Go service with Python model workers. It retains Go's concurrency and binary-distribution characteristics, but adds duplicated configuration and result types and a second deployment toolchain. The target workload is expected to be inference- and memory-bound, so this is not the preferred initial design.

### Run inference in supervised Python processes

The API, operator controls, and job coordination must remain available if a model runtime crashes or exceeds its memory budget. The service therefore supervises a local inference process and communicates through a model-neutral request/response contract. Model-library objects and Python internals do not cross this boundary.

Keep the model loaded in a bounded number of worker processes and limit concurrent jobs based on measured memory use. Do not equate the UI's worker setting with an unbounded number of model copies.

Alternative considered: run inference inside the service process. This is simpler to start, but a model crash or memory exhaustion would also take down configuration and job controls.

### Configure providers by capability

Configuration selects a provider and model revision for each capability, such as image description, image embedding, or text embedding. The service validates that the selected provider supports the requested capability.

Florence-2 is the first integration for descriptions. MobileCLIP follows as the image/text embedding provider for semantic search across photos and videos. Embed photos and sampled video frames with its image encoder and queries with its matching text encoder; do not assume native video-model support. Frame sampling, timestamps, parent-video references, aggregation, and ranking belong to later video/search changes. MobileCLIP runtime and variant selection require quality and memory validation. Apple Vision is a possible later macOS-specific provider. These providers are not interchangeable; the provider contract is stable while model-specific capabilities and outputs remain explicit.

Alternative considered: one global model setting. It would incorrectly imply that every model supplies the same capabilities and could allow incompatible embeddings to be mixed.

### Keep processing records distinct from derived search data

The catalog remains the source of truth for analysis results, subject to write-safety validation. The vector index remains derived and rebuildable. Analysis records include provider, model revision, source fingerprint, capability, and analysis time so the service can detect results that may be stale.

A visible processed tag may help operators identify completed media, but it must not be the only provenance record. Whether to write a native catalog tag, a namespaced catalog property, or both depends on isolated catalog lifecycle tests.

### Make operator controls explicit

The web UI configures the catalog database location, catalog folders in scope, worker concurrency, and discovery interval. It exposes start, pause, resume, stop, and per-item skip controls, plus errors and summaries. Discovery is limited to media already represented by the configured catalog; folder selection narrows that scope and does not authorize arbitrary filesystem scanning.

Pause, stop, and skip must have distinct documented behavior and preserve enough job state for safe recovery. The durable location and retention policy for operational job state and logs remain to be selected.

The initial UI is local-only on the Mac running Fovea. Remote access is out of scope until authentication, authorization, and transport security are designed.

For the initial local version, store configuration and resumable operational job state in JSON files rather than adding a service-owned database. The service is the sole writer; updates must be crash-safe and versioned. On restart, reconcile job state with catalog provenance before retrying work. Analysis results and model provenance remain in the catalog, and the derived vector index remains rebuildable.

## Risks / Trade-offs

- [Python inference can exhaust the target machine's memory] → Bound concurrency and model-process count; measure peak memory on the 16 GB target before setting defaults.
- [A model process can crash or hang] → Supervise it separately, apply timeouts, retain job state, and report failures without taking down the service controls.
- [Model revisions can make stored results or vectors incompatible] → Persist model revision and capability with every result; detect stale results and require reanalysis or index rebuilding when necessary.
- [Catalog metadata can be lost or altered by external writes] → Keep writes blocked until isolated safety, lifecycle, concurrency, and restore validation passes.
- [A visible tag can be manually changed or removed] → Treat it as an operator-facing marker only; keep machine-verifiable source and model provenance in the authoritative record.
- [Local paths are sensitive and may grant broad filesystem access] → Keep path configuration privileged, limit analysis to cataloged media, and avoid returning raw paths in ordinary API responses or logs.
- [JSON state can be truncated, corrupted, or grow as job history accumulates] → Use versioned crash-safe updates, keep one writer, validate state on startup, and define recovery and log-retention behavior before production use.

## Migration Plan

There is no implementation to migrate. Update the service design and project documentation first. Before enabling catalog writes, validate the native catalog integration on an isolated copy and keep the original catalog unchanged. A future implementation may be rolled back by stopping the service and discarding the derived index; catalog-side Fovea records require a separately tested cleanup and restore procedure.

## Open Questions

- Which Python packaging and environment-management approach should support local setup and reproducible model dependencies?
- Which web framework and local worker communication protocol best fit the selected runtime?
- Should processed status be represented by a visible native tag, a namespaced catalog property, or both?
- What JSON schema, atomic update procedure, and operational log-retention policy should the initial release use?
- What exact pause, stop, retry, and skip semantics should the operator UI expose?
- Which Florence-2 and, in the follow-on integration, MobileCLIP variants and runtime settings meet quality and memory targets on the Mac mini?
- Which catalog folders can be selected, and how should the UI safely accept their local paths?
