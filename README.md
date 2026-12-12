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

The connection check does not modify the catalog or original media.

## Run Florence-2 from Settings

After testing `digikam4.db`, enable **Florence analysis** on `/settings`.
All providers start disabled; choices are saved in
`.fovea/provider-settings.json` in the repository. Model definitions and pinned
revisions are fixed in Python; the JSON file stores only enable/disable choices.

Select the albums you want to analyze. Subalbums are selected separately. If a
selected album's collection cannot be located automatically, choose its local
folder or enter its path. Close digiKam, confirm the catalog-write checkbox,
and click **Run analysis**. The progress bar and OK, failed, and skipped counts
appear directly below the button.

Fovea backs up the catalog before filling empty digiKam captions and adding
detected objects as tags such as `florence/car`. Photos with existing captions
are skipped unless you select **Replace existing default captions and Florence
tags**. That option replaces the `x-default` caption and Florence tags only;
other-language captions, titles, manual tags, and original photos stay unchanged.
Backups and per-photo records (including names, paths, and albums) are saved
under `.fovea/runs/`. The entire `.fovea/` directory is ignored by Git.

Existing provider choices are copied from the former
`~/.local/share/fovea/provider-settings.json` on first use. Older runs remain
under `~/.local/share/fovea/runs/`; new runs use the repository directory.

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
