# Fovea

Fovea is a planned Go background service for media analysis and semantic search. It enriches an existing media catalog with AI-generated metadata and maintains a derived vector index.

The repository currently contains project documentation and OpenSpec setup. Implementation behavior and integration safety have not yet been validated.

## Documentation

- [Project overview](docs/README.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Storage and index contract](docs/STORAGE.md)
- [REST contract](docs/API.md)
- [Validation plan](docs/VALIDATION.md)

## OpenSpec

This repository uses [OpenSpec](https://openspec.dev/) for spec-driven development. The project configuration and GitHub Copilot skills are checked in under `openspec/` and `.agents/skills/`.
