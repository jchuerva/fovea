# Design

## Context

Earlier CLI workflows used catalog selection and captured target metadata
before generation. New `analyze` and `run` invocations use direct inputs without
weakening application safeguards; existing saved catalog-scope runs remain
supported for compatibility.

## Goals / Non-Goals

- Allow files and recursively traversed folders to produce reviewable results
  without reading a database.
- Defer catalog binding, identity verification, and metadata eligibility to
  explicit application.
- Retain saved-run compatibility, native writes, approvals, backups,
  transactions, and crash recovery.
- Do not infer identity from a filename or hash alone, add a database or modify
  originals.

## Decisions

### Separate command paths

`analyze` and `run` both require one or more positional paths; neither has a
catalog-selection mode. `run` uses the direct-input pipeline, then approves
generated results and applies them to its required catalog. Resolve readable
regular photo files to absolute canonical paths, traverse folders recursively,
and deduplicate overlapping inputs by canonical path. Report inaccessible or
unsupported inputs rather than inventing sources. Preserve independent output
failures and existing model settings. The catalog database belongs to `run` for
safe application; `analyze` never accesses it.

Direct input cannot check catalog metadata or markers. Boolean `false`
suppresses an output; `true` generates it for each selected source, even if the
eventual catalog already contains metadata.
Unapproved work stays unapproved. Compute SHA-256 around generation so changed
sources do not yield accepted results with misleading provenance.

### Catalog-free v2 handoff

Persist a catalog-free run manifest and v2 per-source records with the absolute
canonical source path, SHA-256, model provenance, requested outputs, saved
application safety policy, suggestions,
independent approvals, and per-output status/errors. Do not populate catalog
identity, native IDs, album data, catalog metadata, or catalog preconditions
during generation, even if a database is configured. A run ID is still needed
to locate review files. Save successes durably and keep originals read-only.
The existing record reader and catalog-aware run/apply behavior remain compatible.

### Bind and prepare before writing

Applying a run created by `analyze` requires an explicit absolute `--database`
path. Path-based automatic `run` saves its configured catalog identity before
application so retries can reuse that binding without another database
argument; any explicit override must match. Resolve
eligible native catalog entries through the catalog adapter and match the saved
canonical source path exactly. A missing or ambiguous match is not a target.
Verify the actual source SHA-256 and establish the native catalog/photo/album
identity; do not guess by filename, hash, or numeric ID. Verify that identity
and fingerprint again before mutation, including on retries. Source changes,
unavailable collections, catalog replacement, or changed target identity fail
visibly without a write.

At first application, use conservative missing-only semantics: preserve any
existing nonempty caption and preserve tag completion already indicated by the
tagging marker; otherwise add approved labels without deleting existing
assignments. Skips are reported separately from conflicts. Capture relevant
metadata preconditions at apply time. Persist the catalog binding and prepared
before/after state before any catalog mutation. Once bound, retries must verify
the same catalog and native target; they must not silently rebind. Subsequent
targeted metadata changes are conflicts unless exact prepared after-state proves
completion.

Legacy direct-input results requesting caption replacement still refuse an
existing nonempty `x-default` caption: its ownership is unknown and it may be
manual. New analysis exposes only boolean generation controls and uses
missing-only application safety.

Only approved outputs are considered. Continue to create a consistent backup
before the first mutation, use native IDs and short transactions for each
output and marker, preserve unrelated metadata, and recover using the durable
prepared state rather than a marker alone. Never run inference during apply.

## Risks / Trade-offs

- Work can be generated for uncataloged photos or metadata already present;
  unmatched sources fail safely and application may skip existing metadata.
- Canonical paths disclose local locations in private result files; preserve
  Git-ignored local storage and do not publish those records.
- Filesystem and database state can change between checks; revalidate before
  mutation, compare relevant metadata in the transaction, keep sources stable,
  and close digiKam during application.
