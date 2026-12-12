# Model providers

Fovea currently uses the pinned Florence-2 model for photo captions and object
tags. MobileCLIP is planned but is not available in Fovea yet; its provisional
candidates are documented in the
[MobileCLIP comparison](MOBILECLIP_COMPARISON.md).

## Use Florence

In the [CLI workflow](../README.md), use `settings.yaml` to
select a readable catalog, enable Florence, and choose independent caption/tag
policies. Use `analyze` for reviewable suggestions, `apply` for approved results,
or `run` for the complete automatic flow. Close digiKam before applying.

Fovea prepares the locked runtime and downloads the pinned model only when
inference is needed. Apply does not need Florence installed. Photos remain on
your machine.

## Independent outputs

- `<MORE_DETAILED_CAPTION>` generates a caption.
- `<OD>` generates normalized, deduplicated object labels. Bounding boxes are
  not stored. A successful empty label list is valid.
- The new analyzer runs only requested tasks and retains each successful output
  independently if another task fails.
- HEIC/HEIF decoding uses Pillow with `pillow-heif`; supported RAW formats use
  `rawpy` before RGB conversion.

The analyzer returns plain labels such as `car`. The catalog adapter owns
`florence/car`, preservation rules, approvals, and completion markers. See
[Storage and recovery](STORAGE.md) for private per-photo records and write retry.

## Pinned model

- Model: `microsoft/Florence-2-base-ft`
- Revision: `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e`

Before changing the default, compare it with
[Florence-2-large-ft](https://huggingface.co/microsoft/Florence-2-large-ft) and
[Florence-2-base-PromptGen-v2.0](https://huggingface.co/MiaoshouAI/Florence-2-base-PromptGen-v2.0)
on the same photos. Compare caption and tag quality, latency, and peak memory.

The existing single-photo diagnostic remains available:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/test-photo.jpg
```

Florence uses `trust_remote_code=True`, so Fovea pins its model revision.
Model files are downloaded to the local Hugging Face cache; photos are not
uploaded.
