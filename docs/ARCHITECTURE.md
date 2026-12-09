# Fovea architecture

Fovea is a Go background service split into discovery, analysis, persistence, indexing, and REST access. It processes cataloged media incrementally and keeps its index rebuildable from catalog data.

```mermaid
flowchart LR
  M[Read-only media files] --> P[Photo analyzer]
  M --> V[Video analyzer]
  D[Catalog discovery] --> Q[Processing queue]
  Q --> P
  Q --> V
  V --> F[Frame extraction]
  P --> A[Model provider adapter]
  F --> A
  A --> R[Tags, descriptions, embeddings]
  R --> C[(Catalog database)]
  C --> B[Derived index builder]
  B --> I[(fovea-index.db)]
  API[REST API] --> S[Search engine]
  S --> C
  S --> I
```

## Processing flow

1. Discover already-cataloged photos and videos without scanning arbitrary media paths.
2. Schedule work from a bounded queue.
3. Analyze photos and sampled video frames through a provider adapter.
4. Produce controlled tags, contextual descriptions, visual embeddings, and text embeddings.
5. Persist source and model metadata with each result.
6. Update the derived search index.
7. Hydrate search results with current catalog metadata.

Exact scheduling, retry policy, sampling, and video-level aggregation remain open. FFmpeg is a candidate frame extractor, not a selected dependency.

## Proposed model provider contract

A provider adapter may receive a logical media reference, a source fingerprint, optional frame context, and model configuration. Its logical outputs may include:

- Hierarchical tags.
- A description.
- A visual or text embedding.
- Model identity and revision.
- Embedding dimensions and normalization.
- Processing diagnostics and failure information.

The exact request and response schemas are open. Fovea owns validation, storage, and retry policy so provider implementations do not define the persistence contract.

Local Apple Vision, CLIP/SigLIP, Florence-2, and multimodal Azure are candidates only. Select providers through reproducible comparisons of quality, memory use, latency, cost, and privacy. Changing an embedding model requires reanalysis.

## Search

- Structured search filters catalog metadata.
- Semantic search embeds the query and searches the derived vector index.
- Hybrid search combines vector results with structured filters.
- Similar-media search starts from a stored or provided reference.
- Final results are hydrated from current catalog records.

The vector engine, quantization, ranking, and pagination behavior are open.

## Runtime and security boundaries

- Fovea performs inference and persistence outside catalog write transactions.
- Active SQLite files stay on local SSD storage; database files are not exposed over a network.
- Original media is read-only.
- The service uses bounded workers, backoff for unavailable storage, and graceful shutdown.
- Remote access requires private connectivity and authenticated HTTPS; the exact authentication mechanism is open.
- Catalog reads, analysis administration, and index administration need appropriately separate permissions.
- Logs must not contain private images, tokens, or personal metadata.
- A local Mac mini M4 with 8 GB RAM is the current target assumption; actual resources and memory limits must be verified.

## Open questions

- Which model and provider combination meets quality, cost, privacy, and memory limits?
- What taxonomy, language, and confidence policy should control generated tags?
- How should discovery, retries, priorities, and concurrency be scheduled?
- How should frames and independently paired logical assets be sampled without duplicate analysis?
- Which vector engine and quantization are suitable?
- What is the stable Fovea media reference when native numeric catalog IDs change?
