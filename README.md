# Fovea

Fovea is a Python service for read-only media-catalog discovery, with planned AI analysis and semantic search.

The planned model sequence is Florence-2 for captions, then MobileCLIP for image/text embeddings and semantic search across photos and sampled video frames.

## Check a digiKam catalog

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run:

```bash
uv run --locked --no-dev fovea
```

Open `http://127.0.0.1:8000/settings`. On macOS, click **Choose and test catalog** and select `digikam4.db`. You can also enter its local path manually and click **Test catalog connection**. The page reports whether Fovea can open the catalog read-only, validate its schema, and run a sample catalog query. Connection-check results are also written as redacted JSON lines in the terminal running the service.

Run the development tests with:

```bash
uv run --locked pytest -q
```

The check does not save the database path, modify the catalog, or modify original media.

## Try Florence-2 captions

Model selection is not part of `/settings` yet. That page only checks the
digiKam catalog. Install the optional Python runtime with:

```bash
uv sync --locked --extra florence
```

Then caption one local photo:

```bash
uv run --locked --extra florence fovea-caption --photo /path/to/photo.jpg
```

The first run downloads the pinned Florence-2 model into the local Hugging
Face cache. The photo stays on your computer and is not uploaded or modified.
MobileCLIP is planned but is not implemented or installable through Fovea yet.

## Documentation

- [Roadmap](docs/ROADMAP.md)
- [Project overview](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Storage and index contract](docs/STORAGE.md)
- [Catalog discovery contract](docs/CATALOG.md)
- [Model provider contract](docs/MODEL_PROVIDERS.md)
- [REST contract](docs/API.md)
- [Validation plan](docs/VALIDATION.md)

## OpenSpec

Use `/openspec-propose` to plan a change, then `/openspec-apply-change` to implement it and `/openspec-archive-change` to archive it.
