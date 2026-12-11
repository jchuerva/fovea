# Model providers

Fovea owns the provider contract, configuration validation, request format, and
analysis provenance. A provider adapter only maps a request to model-library
calls and returns a model-neutral result.

## Configuration

Configuration selects a provider and an explicit model revision independently
for each capability:

```json
{
  "schema": "fovea-model-providers-v1",
  "providers": {
    "caption": {
      "provider": "florence-2",
      "model_id": "microsoft/Florence-2-base-ft",
      "revision": "explicit-revision"
    },
    "image_embedding": {
      "provider": "registered-embedding-provider",
      "model_id": "embedding-model",
      "revision": "explicit-revision"
    }
  }
}
```

The `image_embedding` entry is illustrative and is rejected until a provider
with that capability is registered. This change integrates Florence-2 captions
only; MobileCLIP and semantic search are follow-on work.

The registry validates every assignment before a provider or worker starts. A
missing provider, missing revision, or unsupported capability fails
configuration instead of silently falling back to another model. Caption,
image-embedding, and text-embedding assignments are independent.

Provider requests contain an opaque source reference, source fingerprint,
capability, optional local source path, text, frame context, and JSON-compatible
options. Absolute paths are privileged worker input and must not be serialized
into public results or logs.

Analysis results are versioned, JSON-compatible records containing the
capability, provider, model ID and revision, source reference and fingerprint,
analysis time, output, and diagnostics. A result is stale when either its source
fingerprint or configured model revision differs from the current value.

No provider configuration or analysis command in this change writes to the
catalog or original media.

## Supervised inference

`SupervisedInferenceWorker` starts the selected provider in a separate Python
process. It permits one in-flight request so concurrency cannot silently load
multiple copies of a model. The worker communicates through `ProviderRequest`
and `AnalysisResult` JSON-compatible values; model-library objects never cross
the process boundary.

Create a provider through a validated `ProviderRouter`, then pass that provider
and its selection to the worker with an explicit request timeout:

```python
provider = router.provider_for(AnalysisCapability.CAPTION)
selection = router.selection_for(AnalysisCapability.CAPTION)
with SupervisedInferenceWorker(
    provider,
    selection,
    timeout_seconds=300,
) as worker:
    result = worker.analyze(request)
```

A provider crash or timeout raises a typed `ModelProviderError` in the calling
process. The failed child is stopped and discarded; the next request starts a
fresh process, while the caller and operator controls remain available.

## Florence-2 caption trial

The included caption adapter uses:

- Provider: `florence-2`
- Model: `microsoft/Florence-2-base-ft`
- Revision:
  `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e`
- Runtime: PyTorch with Transformers, pinned in the `florence` optional
  dependency set and in `uv.lock`

On macOS, install [uv](https://docs.astral.sh/uv/getting-started/installation/),
then prepare the locked optional runtime:

```bash
uv sync --locked --extra florence
```

Run one isolated photo without a catalog or web server:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/test-photo.jpg
```

The command prints a JSON result with the caption, capability, provider, model
ID and revision, source fingerprint, analysis time, latency, and worker peak
resident memory. The absolute photo path is not included in the result. The
command reads the original and does not modify it or the catalog.

The command's 15-minute timeout is an isolated smoke-trial limit, not a
production worker or concurrency default. This integration pins the
Transformers revision because Florence-2 uses `trust_remote_code=True`.
Hugging Face downloads pinned model code and weights to the local cache; Fovea
does not upload the selected photo.
