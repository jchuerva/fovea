# Spec Delta

## ADDED Requirements

### Requirement: Select direct-input photos without catalog access
Fovea MUST accept `analyze [options] PATH [PATH ...]` with files and/or folders, recursively enumerate folder inputs, and select readable supported photo files by absolute canonical path. It MUST deduplicate overlapping paths and report invalid, inaccessible, or unsupported inputs without fabricating a source. Direct-input analysis MUST NOT read a catalog database, even when one is configured.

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

### Requirement: Preserve catalog-scope compatibility
Fovea MUST retain catalog-scope `analyze` when no positional paths are supplied and retain the existing automatic catalog-scope `run`. YAML album selection MUST NOT restrict direct-input analysis, and explicit CLI album selection with direct inputs MUST be rejected.

#### Scenario: No positional paths
- **WHEN** an operator invokes analyze without positional inputs
- **THEN** Fovea uses the existing catalog selection and eligibility workflow

#### Scenario: Direct inputs with an explicit album selection
- **WHEN** an operator supplies paths and an explicit CLI album selection
- **THEN** Fovea reports a configuration error rather than silently changing the requested scope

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

### Requirement: Defer catalog eligibility for direct inputs
Fovea MUST honor independent `off`, `missing`, and `replace` policies without consulting catalog metadata during direct-input analysis. It MAY reuse compatible local work only when source, fingerprint, model revision, output contract, and policy are compatible; it MUST NOT automatically approve unapproved work. Missing-mode eligibility MUST be checked at application.

#### Scenario: Metadata already exists in a later target
- **WHEN** direct-input analysis generates a missing-mode suggestion for a source with existing target metadata
- **THEN** generation does not rely on or modify that metadata
- **AND** application may skip the suggestion after checking the target
