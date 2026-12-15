# Model providers

Fovea uses a pinned Florence-2 model for photo captions and object tags. The
default is `microsoft/Florence-2-base-ft`; two alternatives are selectable. MobileCLIP is planned but is not available in Fovea yet; its provisional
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

## Selectable models

Choose a model with `florence.model` in `settings.yaml` or `--model` on
`analyze`/`run`; an explicit CLI value overrides YAML, which overrides the
default. Unknown models are rejected before any setup. All models share the same
Florence pipeline and are pinned to a Hugging Face revision.

| Model | Revision | Tasks |
|---|---|---|
| `microsoft/Florence-2-base-ft` (default) | `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e` | caption, tags |
| `microsoft/Florence-2-large-ft` | `4a12a2b54b7016a48a22037fbd62da90cd566f2a` | caption, tags |
| `MiaoshouAI/Florence-2-base-PromptGen-v2.0` | `59b6e4bf75d0f3e8a6b1a14211f6a50fcdd48d63` | caption only |

PromptGen documents `<MORE_DETAILED_CAPTION>` (used for captions) but does not
document `<OD>`, which Fovea uses for object tags. It is therefore allowlisted
for captions only; selecting it with a tag policy other than `off` is rejected.
It also offers `<GENERATE_TAGS>`, `<ANALYZE>`, and `<MIXED_CAPTION>`, which Fovea
does not use.

The selected model's ID and revision are recorded in each run and result.
Pending or reviewable results from a different model or revision are not reused;
analyzing again with another model creates new results.

The existing single-photo diagnostic remains available:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/test-photo.jpg
```

Florence uses `trust_remote_code=True`, so Fovea pins its model revision.
Model files are downloaded to the local Hugging Face cache; photos are not
uploaded.
