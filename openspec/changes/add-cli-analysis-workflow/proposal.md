# Proposal

## Why

The web settings workflow couples catalog selection, Florence inference, and catalog writes, making independent caption/tag policies and recovery difficult. A YAML-configured CLI with durable, reviewable results is simpler to operate and lets expensive inference survive failed writes or a decision to review suggestions first.

## What Changes

- **BREAKING**: Replace the web UI and JSON provider toggles with `settings.yaml` and explicit command-line overrides that never rewrite the file.
- Add `fovea analyze`, `fovea apply --run <run-id>`, and `fovea run` for generation, reviewed application, and the complete automatic flow.
- Select the whole catalog or exact album IDs and configure one allowlisted, pinned Florence model, disabled by default.
- Give captions and tags independent `off`, `missing`, and `replace` policies. Filter completed or already-staged work before opening sources or starting inference.
- Separate the digiKam adapter from catalog-independent generation. Preserve successful outputs when another requested output fails.
- Persist original suggestions, independent approvals, provenance, catalog preconditions, and application receipts in versioned JSON under Git-ignored `.fovea/runs/`. No additional database is introduced.
- Apply approved metadata with backups, source and metadata conflict checks, atomic output/marker writes, bounded retries, and crash-safe replay.
- Show terminal progress that distinguishes generation, review, application, skips, and failures.
- Keep automatic runtime setup, HEIC/RAW decoding, one supervised model worker, and the standalone caption diagnostic. Exclude video, embeddings, search, continuous watching, and additional models.

## Capabilities

### New Capabilities

- `cli-analysis`: YAML/CLI configuration, scoped photo selection, independent output policies, and three run-once commands.
- `reviewable-results`: Durable generated and approved outputs, safe catalog application, recovery, and visible application markers.

### Modified Capabilities

None in `openspec/specs/`, which has no published capabilities yet. The earlier `add-python-model-provider-support` and `add-read-only-catalog-discovery` changes remain historical records. This change supersedes their web controls, JSON toggle configuration, subtree-based operator selection, and requirement for catalog-only provenance in the initial photo workflow; their read-only discovery, source protection, and inference isolation constraints remain applicable.

## Impact

- Replaces the `fovea.web:main` entry point and the web-specific controller in `src/fovea/analysis.py`.
- Extends the existing provider request/result types and Florence runtime rather than introducing another provider framework.
- Reworks `catalog/discovery.py` and `catalog/captions.py` for independent eligibility and transactional application.
- Adds a small YAML dependency, a result-file store, and terminal CLI coordination; retains the locked optional Florence environment.
- Updates the README, architecture, model, storage, catalog, roadmap, and validation guides before implementation. Existing private runs and backups are preserved; legacy result files are not automatically approved or replayed.
- Implements each remaining checklist step in a separate commit after the documentation/specification commit.
