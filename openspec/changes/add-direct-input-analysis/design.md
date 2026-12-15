# Design

## Context

The existing CLI uses catalog selection and captures target metadata before
generation. This change adds a separate direct-input route without changing the
catalog-scope route or weakening application safeguards.

## Goals / Non-Goals

- Allow files and recursively traversed folders to produce reviewable results
  without reading a database.
- Defer catalog binding, identity verification, and metadata eligibility to
  explicit application.
- Retain compatibility, native writes, approvals, backups, transactions, and
  crash recovery.
- Do not infer identity from a filename or hash alone, add a database or modify
  originals.

## Decisions

### Separate selection paths

One or more positional paths select direct-input analysis. Resolve readable
regular photo files to absolute canonical paths, traverse folders recursively,
and deduplicate overlapping inputs by canonical path. Report inaccessible or
unsupported inputs rather than inventing sources. Preserve independent output
failures and existing model and output settings. YAML album selection does not
restrict direct inputs; reject explicit CLI album selection with paths rather
than silently ignoring it. With no paths, retain the catalog-scope behavior;
`run` remains the existing automatic catalog workflow.

Direct input cannot check catalog metadata or markers. `off` still suppresses
an output; `missing` may generate suggestions that application later skips.
Compatible local results may be reused only when source, fingerprint, model,
output contract and policy are compatible; unapproved work stays unapproved.
Compute SHA-256 around generation so changed sources do not yield accepted
results with misleading provenance.

### Catalog-free v2 handoff

Persist a catalog-free run manifest and v2 per-source records with the absolute canonical source path,
SHA-256, model provenance, requested outputs, saved policies, suggestions,
independent approvals, and per-output status/errors. Do not populate catalog
identity, native IDs, album data, catalog metadata, or catalog preconditions
during generation, even if a database is configured. A run ID is still needed
to locate review files. Save successes durably and keep originals read-only.
The existing record reader and catalog-scope apply behavior remain compatible.

### Bind and prepare before writing

Direct-input apply requires an explicit absolute `--database` path. Resolve
eligible native catalog entries through the catalog adapter and match the saved
canonical source path exactly. A missing or ambiguous match is not a target.
Verify the actual source SHA-256 and establish the native catalog/photo/album
identity; do not guess by filename, hash, or numeric ID. Verify that identity
and fingerprint again before mutation, including on retries. Source changes,
unavailable collections, catalog replacement, or changed target identity fail
visibly without a write.

At first application, inspect metadata and apply the saved policies. Missing
caption preserves any existing nonempty type-1 caption; missing tags preserve
completion already indicated by the tagging marker. Missing tags otherwise add
approved labels without deleting existing assignments. Skips are reported
separately from conflicts. For replacement or eligible missing work, capture
relevant metadata preconditions at apply time. Persist the catalog binding and
prepared before/after state before any catalog mutation. Once bound, retries
must verify the same catalog and native target; they must not silently rebind.
Subsequent targeted metadata changes are conflicts unless exact prepared
after-state proves completion.

For direct-input caption replacement, refuse an existing nonempty `x-default`
caption: its ownership is unknown and it may be manual. Preserve it as a
conflict instead of overwriting it.

Only approved outputs are considered. Continue to create a consistent backup
before the first mutation, use native IDs and short transactions for each
output and marker, preserve unrelated metadata, and recover using the durable
prepared state rather than a marker alone. Never run inference during apply.

## Risks / Trade-offs

- Work can be generated for uncataloged photos or metadata already present;
  unmatched sources fail safely and missing-mode outputs can be skipped.
- Canonical paths disclose local locations in private result files; preserve
  Git-ignored local storage and do not publish those records.
- Filesystem and database state can change between checks; revalidate before
  mutation, compare relevant metadata in the transaction, keep sources stable,
  and close digiKam during application.
