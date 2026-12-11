# Tasks

This change implements Florence-2 captions first. MobileCLIP image/text embeddings are the next model integration in a separate change, followed by semantic search across photos and sampled video frames; do not add those implementations to this checklist.

## 1. Provider contract and provenance

- [ ] 1.1 Define a Fovea-owned provider contract and configuration keyed by capability, provider, and model revision. Document the configuration and test that caption and embedding assignments route independently and unsupported assignments are rejected before affected jobs start.
- [ ] 1.2 Define analysis results with capability, provider, model revision, source fingerprint, and analysis time. Test that the result preserves those fields across serialization and that a changed source fingerprint or model revision makes a prior result stale. Do not write to the catalog.

## 2. Supervised Python worker

- [ ] 2.1 Implement bounded, supervised inference in a separate Python process using a model-neutral request/response contract. Document how to run it and test with a fake provider that a successful request returns its result, while a crash or timeout is reported without stopping the calling process or blocking a later request.

## 3. Florence-2 caption trial

- [ ] 3.1 Add a Florence-2 caption adapter with an explicitly configured model ID and revision. Document the reproducible local runtime setup and single-photo command. Test adapter request and result mapping without a model download, then verify the command returns a nonempty caption and provenance for an isolated test photo without requiring the catalog or UI.
- [ ] 3.2 Measure caption quality, latency, and peak memory on the target Mac with representative isolated photos. Record the runtime, model revision, inputs, and results before setting worker defaults; this trial does not select a final production model.
