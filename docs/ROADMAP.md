# Fovea roadmap

**First milestone users can try:** select a cataloged photo in Fovea's local web UI and see a Florence-2 caption with its model revision and analysis time, without modifying the catalog or original media.

**Model integration order:** Florence-2 for captions first, then MobileCLIP for compatible image/text embeddings. Semantic search will cover photos and videos using photo and sampled-video-frame embeddings with matching text-query embeddings; MobileCLIP is not a native video-understanding model.

The milestones below are ordered by dependency, not by date. When a milestone meets its acceptance criteria, mark it **Done** with the completion date and a link to the change or validation evidence.

| Milestone | Status | Depends on | Done when |
|---|---|---|---|
| 1. Read-only catalog discovery | Done (2026-12-11, [#4](https://github.com/jchuerva/fovea/pull/4)) | An isolated digiKam catalog and test media | Fovea can locate photos already in the catalog, filter them to selected catalog folders, and resolve their files without scanning unrelated directories or modifying the catalog or originals. |
| 2. Python model provider support | Ready to implement (next) | Representative test photos and the target Mac; no catalog dependency | A supervised Python worker can return a Florence-2 caption and model provenance. Configuration selects providers by capability and rejects unsupported assignments. Measure caption quality, latency, and peak memory on the target Mac before choosing worker defaults. |
| 3. MobileCLIP embedding provider | Not started | 2 and representative isolated inputs | A supervised provider returns compatible image and text embeddings with explicit model revision, dimensions, and normalization. Test matching photo/text retrieval and reject incompatible embedding spaces. Measure quality, latency, and peak memory before choosing runtime, variant, or concurrency defaults; start from the candidates in the [MobileCLIP comparison](MOBILECLIP_COMPARISON.md). |
| 4. First local photo workflow | Not started | 1 and 2; 3 is not required for captions | The local-only UI can set the catalog path and folder scope, run one photo, and show its caption, job status, and model provenance. Configuration and resumable job state are stored in service-owned JSON; analysis results are not written to the catalog. |
| 5. Repeatable background processing | Not started | 4 | The operator can set a scan interval and safe worker limit, start, pause, resume, stop, or skip work, and see counts and redacted errors. An interrupted run recovers pending jobs safely; a worker failure leaves the UI available. |
| 6. Durable analysis results | Not started | 4 and the catalog-write safety gates; 3 for embeddings | On an isolated catalog, verify safe namespaced writes, stable media identity, persistence and concurrent access, and backup and restore before enabling writes for real catalogs. Fovea can tell which source was processed, when, and by which model, and detect stale results without relying on a visible tag. |
| 7. Cataloged video processing | Not started | 1, 3, and 5 | Extend read-only discovery to cataloged videos, define bounded frame sampling, and generate MobileCLIP frame embeddings with source/model provenance, timestamps, and parent-video references. Verify original videos remain unchanged and interrupted processing recovers safely; define video-level aggregation without treating MobileCLIP as a native video model. |
| 8. Semantic photo and video search | Not started | 3, 6, and 7 | A text query returns cataloged photos and videos using compatible MobileCLIP embeddings, with matched-frame timestamps for videos. Validate retrieval quality and video ranking. The derived index can be rebuilt from stored embeddings without originals or inference, and tests cover deletion and interrupted rebuilds. |

See the [validation plan](VALIDATION.md#validation-gates) for acceptance evidence and blocking conditions. If external writes fail validation, keep Fovea read-only and revisit the storage design before enabling durable catalog results.

## How to use OpenSpec

- Use this roadmap to decide **what to plan next**. Use an OpenSpec change for a bounded deliverable you can implement and verify; a milestone can take more than one change. Record prerequisites in the proposal, expected behavior in the spec, and implementation decisions in the design.
- Milestone 2 is next: follow the [`add-python-model-provider-support` task checklist](../openspec/changes/add-python-model-provider-support/tasks.md) for Florence-2. Plan MobileCLIP as the next model integration in milestone 3. Milestones 3-8 are planning placeholders, not active changes.
- Use Python, a local-only UI, and JSON operational state as inputs to the changes that need them, not as separate changes. Keep video analysis, embedding/search UI, additional providers beyond the planned Florence-2 and MobileCLIP integrations, and remote UI access out of the first photo workflow.
