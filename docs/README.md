# Fovea documentation

Fovea is a Python CLI for local Florence-2 captions and object
tags on cataloged photos. Configure it with YAML or CLI flags. Generated
suggestions can be reviewed before applying them to digiKam.

The [README](../README.md) describes the configuration and commands.

## Boundaries

- The catalog adapter selects photos and safely applies approved metadata.
- The analyzer knows only source files, requested outputs, and model provenance.
- Local JSON records preserve generated suggestions, approvals, and recoverable
  application state without a second database.
- Original media is read-only. The native catalog schema is never extended.
- Captions and Florence tags have independent off, missing, and replace policies.
- The three run-once operations are analyze, apply, and the complete automatic run.

No web UI, REST service, continuous watcher, video processing, embeddings, or
search is part of this change. MobileCLIP and photo/video semantic search remain
later work, not dependencies of the photo-caption workflow.

## Guides

- [Architecture](ARCHITECTURE.md): ownership and data flow.
- [Catalog](CATALOG.md): selection, source safety, and permitted writes.
- [Models](MODEL_PROVIDERS.md): Florence tasks, setup, and model comparisons.
- [Storage](STORAGE.md): review files, markers, application, and recovery.
- [Validation](VALIDATION.md): planned checks and historical evidence.
- [Roadmap](ROADMAP.md): current implementation steps and future work.
