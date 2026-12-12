# Tasks

> Historical checklist: continue new implementation in
> [add-cli-analysis-workflow](../add-cli-analysis-workflow/tasks.md).
> Unchecked web/setup tasks below are superseded, not completed. Existing
> checkboxes and model-performance validation gaps are preserved as history.

This change implements Florence-2 captions first. MobileCLIP image/text embeddings are the next model integration in a separate change, followed by semantic search across photos and sampled video frames; do not add those implementations to this checklist.

## 1. Provider contract and provenance

- [x] 1.1 Define a Fovea-owned provider contract and configuration keyed by capability, provider, and model revision. Document the configuration and test that caption and embedding assignments route independently and unsupported assignments are rejected before affected jobs start.
- [x] 1.2 Define analysis results with capability, provider, model revision, source fingerprint, and analysis time. Test that the result preserves those fields across serialization and that a changed source fingerprint or model revision makes a prior result stale. Do not write to the catalog.

## 2. Supervised Python worker

- [x] 2.1 Implement bounded, supervised inference in a separate Python process using a model-neutral request/response contract. Document how to run it and test with a fake provider that a successful request returns its result, while a crash or timeout is reported without stopping the calling process or blocking a later request.

## 3. Florence-2 caption trial

- [x] 3.1 Add a Florence-2 caption adapter with an explicitly configured model ID and revision. Document the reproducible local runtime setup and single-photo command. Test adapter request and result mapping without a model download, then verify the command returns a nonempty caption and provenance for an isolated test photo without requiring the catalog or UI.
- [ ] 3.2 Measure caption quality, latency, and peak memory on the target Mac with representative isolated photos. Record the runtime, model revision, inputs, and results before setting worker defaults; this trial does not select a final production model.

## 4. Settings-based provider setup

- [ ] 4.1 Add versioned, crash-safe provider setup state and a Fovea-owned registry of fixed installation plans, then verify atomic persistence, restart recovery, enabled capability selection, and that an unsupported provider has no install action.
- [ ] 4.2 Add a single-flight background installer that can install Florence-2's locked Python runtime and exact model revision, then verify success, interruption, failure, retry, and process-isolated execution with a fake installer without downloading a model.
- [ ] 4.3 Add a local `/settings` provider panel with status, install/enable, disable, and retry controls, then verify same-origin enforcement, allowlisted provider identifiers, responsive background setup, and path-redacted errors through HTTP tests.
- [ ] 4.4 Document settings as the primary Florence-2 installation path while retaining the CLI as a diagnostic fallback, then verify the documented flow and run the full test, lint, and strict OpenSpec validation commands.
