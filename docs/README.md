# Fovea documentation

Fovea is the analysis and semantic-search service for a cataloged media library. It runs in the background, preserves the catalog as the source of truth, and exposes its capabilities through a REST API.

## What Fovea owns

- Discovering already-cataloged photos and videos.
- Generating controlled tags and contextual descriptions.
- Generating visual and text embeddings.
- Sampling and analyzing video frames, then aggregating video-level results.
- Persisting versioned Fovea records in the existing catalog database after external writes are validated.
- Building and maintaining a derived vector index.
- Serving structured, semantic, hybrid, and similar-media search.
- Reporting processing and index status.

## What Fovea does not own

- Managing or replacing the media catalog.
- Editing original pixels or publishing edited media.
- Becoming a second authoritative media catalog.
- Exposing database access or arbitrary filesystem paths over the network.

## External contracts

| Dependency | Fovea's contract |
|---|---|
| Catalog database | Read native catalog records. Use only native schema and namespaced Fovea properties for persistence. External writes remain a validation gate. |
| Original media | Read-only input for approved analysis jobs. Media must never be modified during enrichment. |
| Model providers | Pluggable local or remote inference. Record provider, model identity, revision, and source fingerprint with every reusable result. |
| REST clients | Access catalog data, analysis, search, and job status without database or filesystem access. |

See [Architecture](ARCHITECTURE.md), [Storage and index contract](STORAGE.md), [REST contract](API.md), and [Validation plan](VALIDATION.md).

## Current status

The constraints below are design intent, not evidence that the integration works:

- Fovea is an independent Go background service.
- Active SQLite files remain on local SSD storage.
- The native catalog schema is not modified.
- Persisted embeddings are authoritative inputs to a disposable derived index.
- REST is the initial interface.
- Exact models, model providers, scheduler, queue, taxonomy, frame sampling, index engine, API payloads, and authentication are still open.
- Validation against an isolated catalog has **not run**.
