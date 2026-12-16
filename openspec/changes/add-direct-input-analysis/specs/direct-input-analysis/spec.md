# Spec Delta

## ADDED Requirements

### Requirement: Select direct-input photos without catalog access
Fovea MUST require `analyze [options] PATH [PATH ...]` with one or more image files and/or folders, recursively enumerate folder inputs, and select readable supported photo files by absolute canonical path. It MUST deduplicate overlapping paths and report invalid, inaccessible, or unsupported inputs without fabricating a source. `analyze` MUST NOT accept catalog database or album-selection arguments and MUST NOT read a catalog database, even when one is configured.

#### Scenario: Mixed files and recursive folders
- **WHEN** an operator supplies a file and a folder containing nested supported photos
- **THEN** Fovea analyzes the selected supported files recursively
- **AND** overlapping references to the same canonical source are processed once

#### Scenario: Configured database is unavailable
- **WHEN** direct-input analysis is invoked with an unavailable configured database
- **THEN** database availability does not require a catalog read or prevent direct-input analysis

#### Scenario: Source is inaccessible
- **WHEN** an input cannot be read or resolved
- **THEN** Fovea reports the source failure and does not fabricate a result for it

#### Scenario: Analyze has no path or receives catalog selection
- **WHEN** an operator invokes analyze without paths or passes database/album-selection options
- **THEN** argument parsing fails before any catalog access

### Requirement: Support direct inputs and catalog selection in run
Fovea MUST let `run` accept either one or more image files/folders or catalog
selection options. With direct paths, it MUST generate catalog-free results,
automatically approve successful outputs, and apply them to the configured
catalog using the direct-input binding, fingerprint, conflict, backup, and
recovery safeguards. Direct paths MUST NOT be combined with album-selection
options. Without direct paths, `run` MUST retain catalog-aware automatic
selection and application.

#### Scenario: Direct-input automatic run
- **WHEN** an operator invokes `run` with image paths or folders and a catalog
- **THEN** Fovea analyzes those sources and automatically applies successful
  generated outputs to exact matching catalog items

#### Scenario: Catalog run
- **WHEN** an operator invokes `run` without paths and with a catalog/album selection
- **THEN** Fovea uses catalog selection and eligibility checks before inference

#### Scenario: All albums override configured selection
- **WHEN** an operator invokes catalog-mode `run --all-albums`
- **THEN** Fovea selects every catalog album, overriding YAML `catalog.album_ids`

### Requirement: Save catalog-free reviewable v2 results
Fovea MUST persist successful direct-input outputs in reviewable v2 records containing an absolute canonical source path, SHA-256 fingerprint, model provenance, requested outputs, saved policies, original suggestions, independent approvals, and per-output status or errors. At generation time the run and its records MUST NOT contain catalog identity, native IDs, album data, catalog metadata, or catalog preconditions. Successful outputs MUST be durably saved and remain unapproved until reviewed.

#### Scenario: Generate without catalog identity
- **WHEN** a direct-input photo produces a suggestion
- **THEN** its v2 record contains its canonical path and SHA-256 but no catalog identity, native IDs, or catalog metadata
- **AND** its approval is empty and the source remains unchanged

#### Scenario: Source changes during generation
- **WHEN** a source fingerprint differs before and after generation of an output
- **THEN** Fovea reports the output invalid for that captured source and does not accept it as a valid suggestion
- **AND** previously persisted results are retained

#### Scenario: Output fails independently
- **WHEN** one requested output succeeds and another fails
- **THEN** Fovea durably retains the successful output and records the other failure independently

### Requirement: Use boolean output-generation switches
Fovea MUST expose independent boolean generation switches for captions and
tags. YAML MUST use boolean `true` or `false`, and CLI values MUST be the
literal `true` or `false`. `true` MUST request that output for every selected
source without consulting catalog metadata or detecting whether it was
generated previously. Application MUST conservatively skip existing nonempty
captions and already-applied tag outputs.

#### Scenario: Output enabled when metadata exists
- **WHEN** direct-input analysis generates an enabled output for a source with existing target metadata
- **THEN** generation does not rely on or modify that metadata
- **AND** application skips the suggestion when applying it would overwrite existing metadata

#### Scenario: Output disabled
- **WHEN** caption or tag generation is `false`
- **THEN** Fovea does not request or store that output for the selected source
