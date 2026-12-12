# Design

> Historical design: [add-cli-analysis-workflow](../add-cli-analysis-workflow/design.md)
> replaces the web controls and JSON toggle state with a single-model YAML CLI,
> reviewable local results, and safe application. Its photo-workflow persistence
> rules supersede the catalog-only provenance proposal below.

## Context

See `proposal.md` for motivation. The repository now contains read-only catalog settings, the provider contract, a supervised inference worker, and the Florence-2 caption trial. The design assumes an existing SQLite-based media catalog, a local Mac mini M4 with 16 GB RAM as the initial target, and isolated catalog testing before external writes.

## Goals / Non-Goals

**Goals:**

- Use Python for the service, operator UI/API, scheduling, persistence, indexing, and model integrations.
- Allow provider and model revision selection by analysis capability.
- Let an operator install and enable implemented providers from local settings without running setup commands manually.
- Keep inference isolated from the service's API and operator controls.
- Make analysis status traceable to the source and model that produced it.

**Non-Goals:**

- Selecting a final production Florence-2 variant; this change includes a caption trial and measurements, not a production-model commitment.
- Providing an arbitrary package or plugin installer; provider setup is limited to provider-owned, allowlisted plans.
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

### Install and enable providers from local settings

The local settings page presents every registered provider with its capability, model ID and revision, setup status, and supported actions. Florence-2 can be installed and enabled in this change. MobileCLIP remains listed as unavailable or omitted until its provider adapter is implemented and registered in a follow-on change.

An enable request supplies only a registered provider identifier. The server resolves that identifier to a fixed provider-owned installation plan; the browser cannot supply shell commands, executable paths, package specifications, model URLs, or revisions. Installation accepts same-origin requests only and remains restricted to the loopback service.

Run setup in one supervised process at a time so long package and model downloads do not block the HTTP server. For Florence-2, setup first runs the locked `uv` optional dependency set and then downloads the exact pinned model revision into the local Hugging Face cache. Enable the provider for its configured capability only after both steps succeed and the local files can be verified. Disabling a provider changes configuration but does not delete cached model files.

The service owns a versioned JSON provider-state file in its local application-data directory. State uses `not_installed`, `installing`, `ready`, `error`, and `unavailable` statuses plus enabled capability assignments, explicit model identity, update time, and redacted actionable errors. Write updates through a temporary file and atomic replacement. On startup, an interrupted `installing` state becomes retryable and is never treated as ready without verification.

Alternative considered: install synchronously in the request. It is simpler but would freeze settings for large downloads and make server availability depend on package installation. Another alternative, downloading on the first analysis job, would hide setup failures and delay the operator's first result. Accepting browser-supplied commands was rejected because it would create an arbitrary local execution boundary.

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
- [The active environment changes while the service runs] → Install in a separate process, load model libraries only in newly spawned workers, verify local assets, and surface failures without restarting the service; require a Fovea restart only if the runtime reports an inconsistent environment.
- [Model downloads are large, interrupted, or run out of disk] → Serialize installation, retain retryable state, use the pinned cache location, report redacted failure categories, and never enable a partial setup.
- [A settings action could execute arbitrary local code] → Accept only a registered provider ID, resolve a hard-coded provider plan, verify loopback same-origin requests, and avoid a shell command boundary.

## Migration Plan

There is no catalog data to migrate. Roll out the provider-state file and settings controls without enabling a model by default. An operator explicitly starts Florence-2 setup from settings; a failed or interrupted setup remains disabled and retryable. Model setup can be rolled back by stopping Fovea, disabling the provider, and deleting only the local model cache if a clean reinstall is required. Before enabling catalog writes, validate the native catalog integration on an isolated copy and keep the original catalog unchanged. A future implementation may be rolled back by stopping the service and discarding the derived index; catalog-side Fovea records require a separately tested cleanup and restore procedure.

## Open Questions

- Which web framework and local worker communication protocol best fit the selected runtime?
- Should processed status be represented by a visible native tag, a namespaced catalog property, or both?
- What JSON schema and operational log-retention policy should resumable job state use, beyond the provider-state schema defined here?
- What exact pause, stop, retry, and skip semantics should the operator UI expose?
- Which Florence-2 and, in the follow-on integration, MobileCLIP variants and runtime settings meet quality and memory targets on the Mac mini?
- Which catalog folders can be selected, and how should the UI safely accept their local paths?
