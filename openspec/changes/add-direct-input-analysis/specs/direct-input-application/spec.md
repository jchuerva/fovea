# Spec Delta

## ADDED Requirements

### Requirement: Bind direct-input runs to a catalog
Applying an `analyze` run MUST require an explicit absolute database path.
Fovea MUST resolve each saved canonical source path to exactly one eligible
catalog photo and verify native identity and SHA-256 before writing. It MUST NOT
infer targets from filename, hash, or numeric ID alone.

#### Scenario: Exact canonical match
- **WHEN** an approved direct-input result has exactly one canonical path match in the supplied catalog and its source fingerprint matches
- **THEN** Fovea may prepare application to that verified native target

#### Scenario: Missing or ambiguous match
- **WHEN** no eligible catalog photo or multiple eligible catalog photos resolve to the saved canonical path
- **THEN** Fovea reports the failure and does not write that result

#### Scenario: Source changed
- **WHEN** the current source SHA-256 differs from the analyzed fingerprint
- **THEN** Fovea reports a conflict and does not apply the stale result

#### Scenario: Database option is missing or relative
- **WHEN** apply selects an `analyze` run without an explicit absolute database path
- **THEN** Fovea reports an error without applying its outputs

### Requirement: Persist the automatic run catalog binding
A path-based automatic `run` MUST persist its configured catalog identity
before application so it can be safely retried without repeating inference.
Any explicit database override MUST match the saved identity.

#### Scenario: Resume an automatic run
- **WHEN** apply resumes an automatic path-based `run` without a database override
- **THEN** it uses the saved catalog identity and verifies it before application

#### Scenario: Automatic run has no saved binding
- **WHEN** apply selects a path-based `run` that has no saved catalog binding
- **THEN** Fovea requires an explicit absolute database path before application

### Requirement: Preserve binding and application preconditions
Fovea MUST durably record the chosen catalog and native target binding and relevant prepared before/after state before the first catalog mutation. Retries MUST verify the same catalog, target and source fingerprint and MUST NOT silently rebind. Fovea MUST compare relevant metadata in the write transaction and preserve conflicting newer changes. Recovery MUST distinguish the prepared after-state from unchanged preconditions or conflicts, not rely on a marker alone.

#### Scenario: Catalog or native target is replaced
- **WHEN** a bound run is retried against a different catalog or changed native target identity
- **THEN** Fovea reports a conflict and does not redirect the result

#### Scenario: Target changes after preparation
- **WHEN** relevant metadata changes after the application preconditions are captured and does not equal the prepared after-state
- **THEN** Fovea retains a conflict without overwriting the newer metadata

#### Scenario: Interrupted after catalog commit
- **WHEN** the target and marker match the durable prepared after-state but the receipt is missing
- **THEN** replay records completion without blindly repeating the write

### Requirement: Preserve existing metadata during application
Fovea MUST use conservative missing-only semantics for newly generated direct-input results. It MUST skip a caption if any nonempty type-1 caption exists and skip tags if the tagging application marker exists. Otherwise tags MUST add approved labels without deleting existing assignments. Skips MUST be distinguishable from conflicts and successful writes.

#### Scenario: Caption already exists at first apply
- **WHEN** an approved direct-input caption is first matched to a photo with a nonempty caption in any language
- **THEN** Fovea skips that output and preserves the existing caption

#### Scenario: Tagging already completed
- **WHEN** an approved direct-input tag result is first matched to a photo with the tagging application marker
- **THEN** Fovea skips tagging even if no semantic labels are assigned

### Requirement: Preserve existing direct-input default captions
For legacy direct-input results requesting caption replacement, Fovea MUST treat an existing nonempty `x-default` caption as having unknown ownership and MUST refuse to overwrite it.

#### Scenario: Existing default caption
- **WHEN** an approved direct-input replacement caption targets a photo with a nonempty `x-default` caption
- **THEN** Fovea reports a conflict and preserves the existing caption

### Requirement: Retain safe reviewed native application
Fovea MUST apply only approved outputs, without inference, using native IDs and the existing permitted metadata, markers, transaction, consistent backup, and recovery protections. It MUST preserve unrelated metadata and original media, and MUST retain existing catalog-scope target binding and supported record compatibility.

#### Scenario: Unapproved direct-input output
- **WHEN** a generated output has no approval
- **THEN** apply leaves it pending and makes no catalog change for that output

#### Scenario: Backup fails
- **WHEN** a consistent backup cannot be created before the first actual mutation
- **THEN** Fovea makes no catalog mutation and retains approved results for retry

#### Scenario: Catalog-scope run targets another database
- **WHEN** an explicit override does not match the saved catalog identity of a catalog-scope run
- **THEN** Fovea rejects the override instead of redirecting native IDs
