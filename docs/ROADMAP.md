# Fovea roadmap

**First milestone users can try:** select a cataloged photo in Fovea's local web UI and see a Florence-2 caption with its model revision and analysis time, without modifying the catalog or original media.

Fovea is still at the design stage. The steps below are ordered by dependency, not by date. Catalog discovery and model integration can start in parallel.

| Milestone | Depends on | Done when |
|---|---|---|
| 1. Read-only catalog discovery | An isolated digiKam catalog and test media | Fovea can locate photos already in the catalog, filter them to selected catalog folders, and resolve their files without scanning unrelated directories or modifying the catalog or originals. |
| 2. Python model provider support | Representative test photos and the target Mac; no catalog dependency | A supervised Python worker can return a Florence-2 caption and model provenance. Configuration selects providers by capability and rejects unsupported assignments. Measure caption quality, latency, and peak memory on the target Mac before choosing worker defaults. |
| 3. First local photo workflow | 1 and 2 | The local-only UI can set the catalog path and folder scope, run one photo, and show its caption, job status, and model provenance. Configuration and resumable job state are stored in service-owned JSON; analysis results are not written to the catalog. |
| 4. Repeatable background processing | 3 | The operator can set a scan interval and safe worker limit, start, pause, resume, stop, or skip work, and see counts and redacted errors. An interrupted run recovers pending jobs safely; a worker failure leaves the UI available. |
| 5. Durable analysis results | 3 and the catalog-write safety gates | On an isolated catalog, verify safe namespaced writes, stable media identity, persistence and concurrent access, and backup and restore before enabling writes for real catalogs. Fovea can tell which source was processed, when, and by which model, and detect stale results without relying on a visible tag. |
| 6. Semantic photo search | 5 and a compatible image/text embedding provider | A text query returns cataloged photos using compatible embeddings. The derived index can be rebuilt from stored embeddings without originals or inference, and tests cover deletion and interrupted rebuilds. |

See the [validation plan](VALIDATION.md#validation-gates) for acceptance evidence and blocking conditions. If external writes fail validation, keep Fovea read-only and revisit the storage design before enabling durable catalog results.

## How to use OpenSpec

- Use this roadmap to decide **what to plan next**. Use an OpenSpec change for a bounded deliverable you can implement and verify; a milestone can take more than one change. Record prerequisites in the proposal, expected behavior in the spec, and implementation decisions in the design.
- Milestone 2 has an existing change: [`add-python-model-provider-support`](../openspec/changes/add-python-model-provider-support/proposal.md). Its proposal, design, and spec delta exist; the task checklist is still pending. Milestone 1 is the other starting point. Later entries are planning placeholders, not active changes.
- Use Python, a local-only UI, and JSON operational state as inputs to the changes that need them, not as separate changes. Keep video analysis, additional providers, broader search modes, and remote UI access out of the first photo workflow.
