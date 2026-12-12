# Model providers

Fovea currently uses the pinned Florence-2 model for photo captions and object
tags. MobileCLIP is planned but is not available in Fovea yet.

## Use Florence

1. Select and test the digiKam catalog, then enable **Florence analysis**.
2. Select the albums to analyze. Subalbums must be selected separately.
3. Close digiKam and click **Run analysis**. Fovea installs the required runtime
   and downloads the pinned model automatically. Photos remain on your machine.

The optional **Replace existing default captions and Florence tags** setting
reanalyzes photos that already have a caption. It replaces only the `x-default`
caption and Florence tags; other-language captions, titles, manual tags, and
other providers' tags are preserved. Without this option, photos with any
existing caption are skipped, including for tagging.

## Catalog changes and run records

- Captions are saved in digiKam's `ImageComments` table as the default comment.
- Florence's object-detection task supplies labels for tags such as
  `florence/car`. Fovea saves the labels, not bounding boxes.
- Before writing, Fovea backs up the catalog. Original photos are never changed.
- `.fovea/provider-settings.json` stores the enabled-provider choices.
  Existing choices from `~/.local/share/fovea/provider-settings.json` are
  copied on first use; older run records are left in place.
- `.fovea/runs/` stores each run's backup and per-photo JSON record. Records
  identify the photo, album, collection, source path, status, and failure
  details. They can contain private paths, so keep them local.

The repository's `.gitignore` excludes `.fovea/`.

## Pinned model

- Model: `microsoft/Florence-2-base-ft`
- Revision: `f6c1a25888ffc1d945ee8a1a77ac833c7303d46e`

Before changing the default, compare it with
[Florence-2-large-ft](https://huggingface.co/microsoft/Florence-2-large-ft) and
[Florence-2-base-PromptGen-v2.0](https://huggingface.co/MiaoshouAI/Florence-2-base-PromptGen-v2.0)
on the same photos. Compare caption and tag quality, latency, and peak memory.

The settings workflow is the normal way to run Florence. For an optional
single-photo diagnostic, install [uv](https://docs.astral.sh/uv/getting-started/installation/)
and run:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/test-photo.jpg
```

Florence uses `trust_remote_code=True`, so Fovea pins its model revision.
Model files are downloaded to the local Hugging Face cache; photos are not
uploaded.
