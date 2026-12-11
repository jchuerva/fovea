# Storage and index contract

Fovea uses the catalog database as the intended durable source of analysis and embedding data. `fovea-index.db` is a disposable search index, not a second authoritative catalog. For the initial local version, configuration and operational job state are stored in JSON files owned by the Fovea service, rather than a separate service database.

## Store roles

| Store | Role | Fovea policy |
|---|---|---|
| Catalog database (`digikam4.db`) | Authoritative catalog and proposed durable Fovea records | Read native records. External writes are allowed only after catalog safety and lifecycle tests pass. |
| `fovea-index.db` | Derived vector and search data owned by Fovea | Rebuild from a consistent catalog snapshot without original media or model inference. |
| Original media | Immutable analysis input | Read only. Never modify originals during enrichment. |

## Native catalog boundary

The exact schema and lifecycle behavior must be verified for the installed catalog version. Candidate tables to inspect are `Images`, `Albums`, `ImageMetadata`, `VideoMetadata`, `Tags`, `ImageTags`, `ImageComments`, `ImageRelations`, `ImageHistory`, and `ImageProperties`.

Fovea must not add tables, triggers, or indexes to the catalog database. Native tags and comments are candidates for discoverable metadata. Namespaced application records belong in the native `ImageProperties` store, if validation proves that its persistence and lifecycle behavior are safe.

## Proposed Fovea properties

These property names are proposals, not a stable API:

| Purpose | Proposed keys |
|---|---|
| Source and processing | `fovea.source`, `fovea.processing` |
| Media analysis | `fovea.analysis.photo`, `fovea.analysis.video` |
| Embeddings | `fovea.embedding.visual`, `fovea.embedding.text` |
| Frame results | `fovea.frame.0001.analysis`, `fovea.frame.0001.embedding.visual` |

The product should identify already-analyzed photos and videos, including which model processed them and when. A visible Fovea catalog tag is one proposed marker. It must not be the only authoritative record: tags may be edited or removed, and a simple “processed” flag cannot distinguish model revisions or changed source files.

The authoritative Fovea record should be a versioned envelope containing the capability, provider and model identity, model revision, analysis time, source fingerprint, processing-contract version, and result status. Exact field names and status values remain open. Whether a visible native tag is written, and its naming and update behavior, remains subject to catalog lifecycle validation.

The proposed embedding representation is a Float32 little-endian Base64 vector with dimensions, normalization, model identity, and source fingerprint. It must not become an implementation assumption until payload and compatibility tests pass.

Model selection is configuration-driven and can vary by capability. A record produced by one captioning or embedding model must not be treated as interchangeable with another model's result. When a relevant source fingerprint, model revision, or processing contract changes, Fovea must be able to identify the result as stale and determine whether reanalysis is required.

Florence-2 caption integration comes first; MobileCLIP image/text embeddings follow. Photo and sampled-video-frame embeddings must identify the compatible MobileCLIP model and revision used for text queries. Frame records must retain their timestamp and parent video reference so search can return cataloged videos. Sampling and aggregation contracts remain to be designed and versioned.

The operator-configured catalog location and folder selection determine discovery scope. Folder selection filters cataloged media; it does not authorize scanning arbitrary unindexed paths.

## Logical media identity

Native numeric IDs may change after reimport. Fovea must support identity reconciliation without assuming that equal hashes alone mean the same logical asset.

- Distinguish RAW and camera JPEG captures that belong together from arbitrary groups.
- Track paired Live Photo components separately while treating them as one logical capture where verified.
- Treat published derivatives as separate representations unless duplicate analysis is explicitly desired.
- Preserve a stable Fovea reference across moves, rescans, copies, and reimports when possible.
- Associate analysis with the actual analyzed source, not merely a current path.

The exact identity algorithm and native-relation mapping remain open.

## Index lifecycle

```mermaid
flowchart LR
  C[(Persisted catalog embeddings)] --> B[Index builder]
  B --> I[(fovea-index.db)]
  Q[Query embedding] --> S[Search engine]
  I --> S
  C --> S
  S --> R[Hydrated results]
```

An index rebuild requires:

- A consistent catalog snapshot.
- Stored embeddings with compatible schemas and dimensions.
- No access to original media.
- No inference calls.

Query embedding generation still requires a compatible model. Replacing an embedding model requires reanalysis and an index migration or rebuild.

Incremental deletion, reindexing after model changes, corrupt-index recovery, and interrupted rebuild recovery are required behavior to design and test.

## Concurrency and durability

- Keep catalog transactions short.
- Never hold a write transaction during analysis or model inference.
- Persist enough job state to report pending, running, completed, skipped, and failed work and to recover safely after a service restart.
- Keep the service as the sole writer of its JSON configuration and operational-state files. Use versioned, crash-safe updates and reconcile job state against catalog provenance after restart.
- Use bounded lock retries and fail visibly when writes cannot complete.
- Check source identity before committing a result.
- Prefer atomic, repeatable record updates.
- Use a consistent SQLite backup mechanism; do not copy a live main database file alone.
- Test restore, reimport, upgrade, and index rebuild behavior before relying on catalog-only recovery.
- Preserve manual tags, comments, ratings, and captions during all Fovea writes.
- Do not infer successful processing from a visible tag alone; reconcile it with the versioned model and source record.

The catalog write path remains blocked until these invariants are demonstrated on an isolated catalog.
