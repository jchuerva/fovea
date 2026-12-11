# Fovea documentation

Fovea is a Python service for analyzing cataloged photos and videos and providing semantic search. It preserves the existing media catalog as the source of truth and includes a web UI for configuring and monitoring background analysis.

## What Fovea owns

- Discovering already-cataloged photos and videos.
- Letting an operator configure the catalog database, catalog folders to include, worker concurrency, and discovery interval.
- Starting, pausing, resuming, stopping, and skipping analysis work.
- Reporting processing summaries and errors through the web UI.
- Generating controlled tags and contextual descriptions.
- Generating compatible image and text embeddings with MobileCLIP after the initial Florence-2 caption integration.
- Sampling and analyzing video frames, then aggregating video-level results.
- Recording which model and revision analyzed each source, and when.
- Persisting versioned Fovea records in the existing catalog database after external writes are validated.
- Building and maintaining a derived vector index.
- Serving structured, semantic, hybrid, and similar-media search.
- Configuring model providers independently for capabilities such as captions and embeddings.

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
| Model providers | Configurable local inference providers. Record provider, model identity, revision, and source fingerprint with every reusable result. |
| REST clients | Access catalog data, analysis, search, and job status without direct database access or arbitrary filesystem access. |

See [Architecture](ARCHITECTURE.md), [Storage and index contract](STORAGE.md), [REST contract](API.md), and [Validation plan](VALIDATION.md).

## Current status

The constraints below are design intent, not evidence that the integration works:

- Fovea is an all-Python service. Inference may run in a separately supervised Python process for failure and memory isolation; this does not introduce another application language.
- Local configuration and resumable operational job state use JSON files for the initial version; the service is the single writer.
- Active SQLite files remain on local SSD storage.
- The native catalog schema is not modified.
- Persisted embeddings are authoritative inputs to a disposable derived index.
- A web UI and REST API provide configuration and operations.
- Integrate Florence-2 first for captions, then MobileCLIP for image/text embeddings and semantic search across photos and sampled video frames. Provider and model selection remain configurable; runtime, variant, quality, and memory use need validation. See the [MobileCLIP comparison](MOBILECLIP_COMPARISON.md).
- The worker limit, discovery interval, exact job recovery behavior, processed marker, taxonomy, frame sampling, index engine, API payloads, and authentication still need design and validation.
- Validation against an isolated catalog has **not run**.
