# Model providers

Fovea currently provides the pinned Florence-2 base-ft model for photo captions
and object tags. MobileCLIP is planned but is not available in Fovea yet.

## Use Florence

Run the isolated single-photo diagnostic with the locked Florence runtime:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/test-photo.jpg
```

The command prints a JSON result with the caption and model provenance. Florence
model files are downloaded to the local Hugging Face cache only when inference
is needed; photos remain on your machine.

## Independent outputs

- `<MORE_DETAILED_CAPTION>` generates a caption. The `fovea-caption` diagnostic
  uses this task.
- `<OD>` independently generates normalized, deduplicated object labels.
  Bounding boxes are not stored, and a successful empty label list is valid.
- HEIC/HEIF decoding uses Pillow with `pillow-heif`; supported RAW formats use
  `rawpy` before RGB conversion.

Provider requests return model outputs and provenance without writing to the
catalog.

## Pinned model

- Model: `microsoft/Florence-2-base-ft`
- Revision: `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e`

Before changing the default, compare it with
[Florence-2-large-ft](https://huggingface.co/microsoft/Florence-2-large-ft) and
[Florence-2-base-PromptGen-v2.0](https://huggingface.co/MiaoshouAI/Florence-2-base-PromptGen-v2.0)
on the same photos. Compare caption and tag quality, latency, and peak memory.

Florence uses `trust_remote_code=True`, so Fovea pins its model revision.
Model files are downloaded to the local Hugging Face cache; photos are not
uploaded.
