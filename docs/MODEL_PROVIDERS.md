# Model providers

Fovea owns the provider contract, configuration validation, request format, and
analysis provenance. A provider adapter only maps a request to model-library
calls and returns a model-neutral result.

## Configuration

Supported model definitions and pinned revisions are fixed in Python.
Every provider starts disabled. Enable/disable actions on `/settings` save only
toggle choices atomically in `~/.local/share/fovea/provider-settings.json`;
the choices survive service restart. Invalid toggle files fail explicitly
instead of reverting to defaults.

```json
{
  "schema": "fovea-provider-settings-v1",
  "enabled": {
    "florence-2": false
  }
}
```

The internal provider contract selects a provider and an explicit model revision
independently for each capability (not an operator-editable model file):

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

Connection checks and the isolated caption command remain read-only. The
Settings Run action requires explicit catalog-write confirmation and writes
only empty native digiKam captions. Existing descriptions in any language,
titles, and manual tags are preserved. A consistent SQLite backup precedes
writes; no schema changes or original-media writes are performed.

## Settings workflow

Select and test the catalog, enable a provider, and choose albums from the
catalog list. Only explicitly selected albums are included; selecting a
parent does not include subalbums. Fovea derives local paths from `AlbumRoots`,
`Albums`, and `Images`, including mounted volume UUIDs on macOS. Only selected
collections Fovea cannot locate need a local folder. Close digiKam, confirm
catalog writes, and click Run. Only active cataloged photos are eligible.
Missing sources and symlink escapes fail without analyzing arbitrary files.
One reusable supervised worker processes the photos serially.

Run prepares a separate locked Florence environment under
`~/.local/share/fovea/florence-runtime`, leaving the web service's environment
untouched. The page refreshes in place below Run, showing a progress bar once
the total is known and separate OK, failed, and skipped counts. Progress counts
all processed photos, including failures and skipped existing captions.
Per-photo provenance, errors, runtime diagnostics,
and `digikam4.backup.db` are retained in a private run directory under
`~/.local/share/fovea/runs/`. A failed or interrupted run can be started again;
already filled captions are preserved rather than overwritten.

Optional provider `data.tags` outputs must be lists of tag-name segments. New
tags use digiKam's native parent/child hierarchy, such as `florence-2/car` or
`MobileCLIP/car`, never bare shared tags. Existing tag assignments stay intact;
repeated assignments do not duplicate tags. Caption and optional tag writes
share one transaction. Florence currently returns captions only; this does
not add tag generation or implement MobileCLIP.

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
