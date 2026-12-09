# Proposal

## Why

Fovea needs to integrate with local vision models whose strongest runtimes are Python/PyTorch or native Apple frameworks. Keeping the service and model integrations in one language avoids a second application stack while preserving the ability to replace models as requirements evolve.

## What Changes

- Define Fovea as a Python service, including its web/API, scheduling, persistence, and indexing components.
- Require model selection to be configuration-driven and provider implementations to conform to a stable Fovea-owned contract.
- Isolate model inference from the service process so model failures and memory pressure do not take down service controls.
- Start with Florence-2 as the initial provider candidate without making it the only supported or permanent model.

## Capabilities

### New Capabilities

- `model-providers`: Configure interchangeable model providers behind a stable analysis and embedding contract.

### Modified Capabilities

## Impact

- Affects the planned service runtime, provider interface, configuration, job scheduling, and deployment.
- Introduces Python as the application language and Python model-runtime dependencies; exact framework and packaging choices remain design decisions.
- Requires process supervision and a local communication boundary between the service and inference runtime.
