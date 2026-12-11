# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Local operators running Fovea on the Mac that contains or can access their digiKam catalog.

## Product Purpose

Fovea enriches an existing media catalog with AI-generated metadata and semantic search while preserving the catalog and original media as authoritative, read-only inputs.

## Positioning

Fovea keeps model selection, analysis provenance, operational state, and a derived search index separate from the source catalog.

The planned integrations start with Florence-2 for captions, followed by MobileCLIP for image/text embeddings. Semantic search will cover cataloged photos and videos, using sampled frames for video matches.

## Operating Context

The first usable experience is local: an operator checks a digiKam SQLite database from a simple settings page, then later selects cataloged photos for analysis.

## Capabilities and Constraints

- Catalog discovery and connection checks are read-only.
- The initial UI is loopback-only and does not persist submitted paths.
- Database and media paths are privileged and must not appear in ordinary responses or logs.
- Original media and the native catalog schema remain unchanged.
- Analysis, remote access, and broader operator controls are outside this increment.

## Product Principles

- Preserve the catalog and originals.
- Make model and source provenance explicit.
- Fail visibly without leaking private paths.
- Keep the first workflow small and verifiable.

## Accessibility & Inclusion

The local settings page must use semantic labels, keyboard-operable controls, visible focus states, and readable status feedback.
