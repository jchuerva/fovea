# Fovea roadmap

**Current priority:** validate the YAML-configured CLI.
Analyze photos, optionally review generated captions/tags, then safely
apply approved output; `run` combines those stages.

**Model integration order:** Florence-2 for captions first, then MobileCLIP for compatible image/text embeddings. Semantic search will cover photos and videos using photo and sampled-video-frame embeddings with matching text-query embeddings; MobileCLIP is not a native video-understanding model.

The milestones below are ordered by dependency, not by date. When a milestone meets its acceptance criteria, mark it **Done** with the completion date and a link to the change or validation evidence.

| Milestone | Status | Depends on | Done when |
|---|---|---|---|
| 1. Read-only catalog discovery | Done (2026-12-11, [#4](https://github.com/jchuerva/fovea/pull/4)) | An isolated digiKam catalog and test media | Fovea can locate photos already in the catalog, filter them to selected catalog folders, and resolve their files without scanning unrelated directories or modifying the catalog or originals. |
| 2. Florence captions and object tags | Prototype implemented; validation incomplete | Representative photos and the target Mac | The pinned model returns captions, labels, and provenance through a supervised worker. Quality, latency, and peak-memory acceptance remain explicit validation work. |
| 3. CLI photo workflow | Implemented; validation incomplete | 1 and 2 | YAML/CLI settings, exact/all-album selection, independent output policies, and analyze/apply/run work without a web server. |
| 4. Review and safe application | Implemented; validation incomplete | 3 and catalog-write safety checks | JSON results survive failed writes, edited approvals apply independently, and conflicts/crash replay preserve newer metadata without repeating inference. |
| 5. MobileCLIP embedding provider | Not started | Stable photo workflow and representative isolated inputs | A provider returns compatible image/text embeddings with model provenance; retrieval quality and runtime limits are measured against candidates from the [MobileCLIP comparison](MOBILECLIP_COMPARISON.md). |
| 6. Cataloged video processing | Not started | 1 and 5 | Bounded frame sampling retains timestamps and parent-video references, preserves originals, and recovers safely. |
| 7. Semantic photo and video search | Not started | 5 and 6; separate storage/index design | Matching text-query embeddings return cataloged photos/videos, and a derived index can be rebuilt from durable compatible embeddings without re-inference. |

See the [validation plan](VALIDATION.md#cli-validation-gates) for acceptance
evidence. Failed safety checks block catalog application, not preservation of
generated suggestions for review.

## CLI implementation commits

Follow the [new checklist](../openspec/changes/add-cli-analysis-workflow/tasks.md),
with one commit per numbered step:

1. Documentation and OpenSpec artifacts.
2. YAML configuration and CLI argument definitions.
3. Independent catalog-agnostic inference outputs.
4. Durable reviewable JSON result storage.
5. Catalog selection and safe independent application.
6. Shared analyze/apply/run coordination and progress.
7. Removal of superseded web configuration and orchestration.
8. Cross-step integration coverage and manual validation handoff.

## How to use OpenSpec

- Use this roadmap to decide **what to plan next**. Use an OpenSpec change for a bounded deliverable you can implement and verify; a milestone can take more than one change. Record prerequisites in the proposal, expected behavior in the spec, and implementation decisions in the design.
- `add-cli-analysis-workflow` is the active direction. Earlier discovery and provider changes retain historical tasks and evidence, but their web-specific requirements are superseded.
- Keep video, embeddings/search, additional models, continuous watching, and review UI work separate. Do not add another application database to implement the photo CLI.
