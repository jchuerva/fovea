# Proposal

## Why

The CLI supports one pinned Florence model. Operators want to try the larger and PromptGen variants without changing code, while keeping the current model as the default.

## What Changes

- Add a small allowlist of pinned Florence models (`microsoft/Florence-2-base-ft` default, `microsoft/Florence-2-large-ft`, `MiaoshouAI/Florence-2-base-PromptGen-v2.0`) sharing the existing pipeline.
- Add an optional `--model` flag and `florence.model` setting following defaults < YAML < CLI; unknown models are rejected before setup.
- PromptGen is caption-only because `<OD>` is not documented for it.
- Record the selected model and revision in run provenance; results from another model are not compatible.

## Impact

Behavior is unchanged when no model is configured. Affects `cli-analysis` and the model docs.
