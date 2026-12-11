# Fovea architecture

Fovea is an all-Python service split into catalog discovery, analysis, persistence, indexing, and REST access. A web UI lets an operator configure and monitor the service. Inference can run in a separately supervised Python process so model failures and memory pressure do not take down the API or controls.

```mermaid
flowchart LR
  UI[Operator web UI] --> API[REST API]
  API --> CFG[Configuration and controls]
  CFG --> D[Catalog discovery]
  M[Read-only media files] --> P[Photo analyzer]
  M --> V[Video analyzer]
  D --> Q[Processing queue]
  Q --> P
  Q --> V
  V --> F[Frame extraction]
  P --> W[Python model worker]
  F --> W
  W --> A[Configured provider adapter]
  A --> R[Tags, descriptions, embeddings]
  R --> C[(Catalog database)]
  Q --> J[Job state and errors]
  J --> UI
  C --> UI
  C --> B[Derived index builder]
  B --> I[(fovea-index.db)]
  API --> S[Search engine]
  S --> C
  S --> I
```

## Processing flow

1. Configure the catalog database, catalog folders to include, worker concurrency, and discovery interval.
2. Discover eligible cataloged photos and videos; do not recursively analyze arbitrary filesystem paths.
3. Schedule eligible work through a bounded queue.
4. Analyze photos and sampled video frames through the configured provider for each capability.
5. Produce controlled tags, contextual descriptions, visual embeddings, and text embeddings.
6. Persist source and model provenance with each result and update the derived search index.
7. Report job state, errors, and processing summaries to the web UI.
8. Hydrate search results with current catalog metadata.

The operator UI is expected to start, pause, resume, and stop processing, and skip selected jobs. The initial local version stores configuration and operational job state in JSON files owned by the service. The exact meanings of stop and pause, retry policy, job-state schema and recovery details, scan interval behavior, sampling, and video-level aggregation remain open. FFmpeg is a candidate frame extractor, not a selected dependency.

## Model providers and configuration

A provider adapter receives a logical media reference, a source fingerprint, optional frame context, and model configuration. Its logical outputs may include:

- Hierarchical tags.
- A description.
- A visual or text embedding.
- Provider identity, model identity, and model revision.
- Embedding dimensions and normalization.
- Processing diagnostics and failure information.

Fovea owns the provider contract, validation, storage, and retry policy so provider implementations do not define the persistence contract. Provider selection is configuration, not a hard-coded application choice. Configure providers by capability because a captioning model and an embedding model do different jobs.

Integrate Florence-2 first for image descriptions, then MobileCLIP for compatible image and text embeddings. MobileCLIP will embed photos and sampled video frames; its matching text encoder will embed search queries for semantic search across photos and videos. It is not a native video-understanding model: frame sampling and video-level ranking remain separate Fovea responsibilities. Apple Vision is a possible later macOS-specific provider. These are not equivalent models: the configured provider must support the requested capability. Keep model identifiers and revisions explicit. Validate runtime, variant, quality, memory use, latency, and privacy before selecting production defaults; see the [MobileCLIP comparison](MOBILECLIP_COMPARISON.md) for the provisional variant recommendation. Changing an embedding model or revision may require reanalysis and index rebuilding.

The service and inference workers are both Python. Keeping inference separately supervised is a process-isolation decision, not a second-language architecture. The worker communication contract should remain independent of model-specific libraries and types.

## Web UI and operations

The operator UI is expected to provide:

- Configuration of the catalog database location and catalog folders to analyze.
- Worker concurrency and the interval for checking the catalog for new eligible media.
- Start, pause, resume, stop, and per-item skip controls.
- Current, pending, completed, skipped, and failed work, plus error logs and processing summaries.

The worker setting controls concurrent analysis work. The relationship between concurrency and the number of loaded model processes must be measured against available memory; increasing concurrency must not silently load multiple model copies. JSON files hold local configuration and resumable operational state; log retention and exact state format remain to be specified.

The initial UI is for local use on the Mac that runs Fovea. Remote access is out of scope until authentication, authorization, and transport security are designed.

The web app is Python-only, with server-rendered pages and no JavaScript framework or Node build step. The current settings page uses Python's standard-library HTTP server. Before adding another operator UI page, switch to FastAPI with Jinja2 templates so the UI can grow without hand-rolled routing and templating.

## Search

- Structured search filters catalog metadata.
- Semantic search uses MobileCLIP's matching text encoder to search compatible photo and sampled-video-frame embeddings in the derived vector index.
- Hybrid search combines vector results with structured filters.
- Similar-media search starts from a stored or provided reference.
- Final results are hydrated from current catalog records.

The vector engine, quantization, ranking, and pagination behavior are open.

Video matches must retain frame timestamps and resolve to their cataloged video. Frame sampling, aggregation, and ranking must be designed and validated before enabling video search.

## Runtime and security boundaries

- Fovea performs inference and persistence outside catalog write transactions.
- Active SQLite files stay on local SSD storage; database files are not exposed over a network.
- Original media is read-only.
- The service uses bounded workers, backoff for unavailable storage, and graceful shutdown. Stop and pause semantics must preserve recoverable job state.
- The initial UI is local-only. Remote access requires a separate design for private connectivity, authenticated HTTPS, and authorization.
- Catalog reads, analysis administration, and index administration need appropriately separate permissions.
- Logs must not contain private images, tokens, or personal metadata.
- A local Mac mini M4 with 16 GB RAM is the current target; actual resources and memory limits must be verified.

## Open questions

- Which Florence-2 and MobileCLIP variants and runtimes meet quality, privacy, and memory limits on the target machine?
- Which capability-specific provider configuration should be the default, and how should model changes trigger reanalysis?
- What taxonomy, language, and confidence policy should control generated tags?
- Where should durable job state and operational logs live, and how should pause, stop, skip, and recovery behave?
- How should discovery intervals, retries, priorities, and concurrency be configured and scheduled?
- How should frames and independently paired logical assets be sampled without duplicate analysis?
- Which vector engine and quantization are suitable?
- What is the stable Fovea media reference when native numeric catalog IDs change?
- Should processed media receive a native catalog tag, a namespaced Fovea property, or both?
- How should the local web UI securely accept database and folder locations without exposing arbitrary filesystem paths?
