# Proposal

> Historical scope: [add-cli-analysis-workflow](../add-cli-analysis-workflow/proposal.md)
> supersedes this change's web setup, JSON provider toggles, and initial
> capability-specific operator configuration. The original proposal is retained
> below; model integration and isolation remain reusable.

## Why

Fovea needs to integrate with local vision models whose strongest runtimes are Python/PyTorch or native Apple frameworks. Keeping the service and model integrations in one language avoids a second application stack while preserving the ability to replace models as requirements evolve.

Operators also need to enable and prepare supported models from the local settings UI without manually running package-manager or model-download commands.

## What Changes

- Define Fovea as a Python service, including its web/API, scheduling, persistence, and indexing components.
- Require model selection to be configuration-driven and provider implementations to conform to a stable Fovea-owned contract.
- Isolate model inference from the service process so model failures and memory pressure do not take down service controls.
- Let the local settings page install and enable registered model providers in the background, with persisted state and visible progress or failure.
- Integrate Florence-2 first for captions, with MobileCLIP image/text embeddings as the next model integration in a separate change. The later semantic-search workflow will cover photos and videos using photo and sampled-video-frame embeddings; providers remain replaceable.

## Capabilities

### New Capabilities

- `model-providers`: Configure interchangeable model providers behind a stable analysis and embedding contract.

### Modified Capabilities

## Impact

- Affects the planned service runtime, provider interface, configuration, local settings UI, job scheduling, and deployment.
- Introduces Python as the application language and pinned optional model-runtime dependencies managed by `uv`.
- Requires process supervision and a local communication boundary between the service and inference runtime.
- Adds versioned local provider state and a privileged, allowlisted model-install workflow backed by the local model cache.
