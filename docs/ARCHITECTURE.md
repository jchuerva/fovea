# Fovea architecture

This is the architecture for the
[CLI change](../openspec/changes/add-cli-analysis-workflow/design.md).
The [direct-input change](../openspec/changes/add-direct-input-analysis/design.md)
uses the same boundaries and durable v2 JSON results without requiring catalog
selection for direct inputs.

```mermaid
flowchart LR
  CFG[YAML and CLI overrides] --> CLI[Run-once coordinator]
  P[Direct files and folders] --> CLI
  CLI --> B
  CLI --> A[Catalog adapter: selection]
  DB[(digiKam)] --> A
  A --> B[Catalog-independent analyzer]
  M[Read-only photos] --> B
  B --> R[Durable generated results]
  R --> V[Manual or automatic approval]
  V --> W[Catalog adapter: safe application]
  W --> DB
  W --> R
```

## Ownership

**Catalog adapter (A)** owns native IDs/schema, albums, collection resolution,
output eligibility, preservation policies, snapshots, backups, tag namespaces,
and database writes.

**Analyzer (B)** receives an opaque reference, a readable source, and requested
outputs. It returns plain captions or labels, provenance, and independent errors.
It never accesses digiKam or decides which metadata may be replaced.

**CLI coordinator** validates configuration and connects selection, inference,
file storage, approval, and application. It reports progress and stops on
persistent storage/write failures. It is not another service.

## Shared command stages

| Command | Stages |
|---|---|
| `analyze PATH...` | Require image paths or folders; recursively select direct inputs, generate enabled outputs, and save unapproved v2 results without reading a catalog. |
| `apply` | Read one run, bind direct inputs to an explicitly supplied catalog, validate approvals/preconditions, apply, save receipts. |
| `run PATH...` | Analyze direct image inputs, automatically approve generated outputs, and apply them to the configured catalog. |
| `run` without paths | Select catalog photos, generate missing work, automatically approve new outputs, and apply. |

The commands share functions rather than invoking independent copies of the
pipeline. Apply requires no model dependencies. Run never auto-approves old
records awaiting review, and automatic replay stays within its current scope
and policies.

For `run`, eligibility is queried in batches before resolving sources. A transient
in-memory lookup of saved JSON records avoids repeating compatible inference.
There is no persistent queue database or derived search index in this workflow.
Direct-input analysis instead records canonical source paths and SHA-256
fingerprints; for path-based `run`, catalog metadata and native identity are
resolved only during application.
`true` generates a suggestion for every selected source; safe apply may skip
existing metadata without changing what was generated.

## Runtime

Reuse the fixed, locked Florence setup and the isolated runtime under `.fovea/`.
Prepare it only when eligible inference requires it. A single serial supervised
worker keeps the model loaded and recovers from timeouts/crashes. Request one
output at a time so successful work can be saved before another task fails.

HEIC/HEIF and RAW decoding remain part of the analyzer. Provider communication
uses Fovea-owned plain data, not model-library objects.

## Persistence and safety

- Configuration comes from YAML and explicit CLI overrides, never implicit
  rewrites or a second JSON toggle file.
- Generated outputs are durably saved before catalog writes, with independent
  approvals and receipts.
- Application verifies source identity and relevant metadata, uses a consistent
  backup, and commits each output with its marker in a short transaction.
- Recovery compares the recorded before/after state; a marker alone cannot
  establish which replacement committed.
- Keep one Fovea writer per catalog's local state. Close digiKam during apply.
- Preserve originals, the native schema, and unrelated metadata.

See [Storage and recovery](STORAGE.md) for the file and replay contract.

## Later work

MobileCLIP embeddings and photo/video semantic search require separate provider,
sampling, identity, and indexing designs. They do not justify a web/API layer,
multi-model configuration, or additional persistence in the initial photo CLI.
Use the [MobileCLIP comparison](MOBILECLIP_COMPARISON.md) as the provisional
candidate list for validation on the 16 GB Mac mini M4 target.
