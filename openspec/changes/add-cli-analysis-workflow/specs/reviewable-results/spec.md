# Spec Delta

## Purpose

Preserves generated captions and tags in local reviewable files so operators can edit suggestions and retry safe catalog application without repeating successful inference or adding another database.

## ADDED Requirements

### Requirement: Persist results before attempting catalog writes
Fovea MUST durably save every successful generated output before attempting to apply it. Versioned JSON records under repository-local `.fovea/runs/` MUST contain target identity, source and model provenance, original suggestions, independent approvals, write preconditions, and per-output application outcomes.

#### Scenario: Catalog write fails after successful inference
- **WHEN** Florence returns an output but its later catalog write fails
- **THEN** the generated output remains recoverable locally with its application error
- **AND** retrying application does not require model inference

#### Scenario: Local persistence fails
- **WHEN** a generated result cannot be durably saved
- **THEN** Fovea stops before applying that unsaved output or starting additional inference
- **AND** it reports that the output was not safely stored

#### Scenario: Identify an individual failure
- **WHEN** an operator inspects a per-photo record
- **THEN** it identifies the filename, source path, album, target catalog/photo, failure stage, and actionable error without requiring inference again

### Requirement: Review caption and tags independently
Fovea MUST preserve generated suggestions separately from approved values. An unapproved output MUST NOT be applied. Operators MUST be able to edit and approve captions and tags independently, including approving an empty tag list.

#### Scenario: Edit tags while withholding the caption
- **WHEN** a record has generated caption and tags, approved caption null, and edited approved tags
- **THEN** apply considers only the approved tags and preserves the generated originals

#### Scenario: Approve no labels
- **WHEN** approved tags are an empty list rather than null
- **THEN** apply treats tagging as an approved successful zero-label result
- **AND** it adds the tagging application marker after successful application

#### Scenario: Reject invalid review content
- **WHEN** a record contains a blank approved caption, invalid label segments, an approval for an ungenerated output, or invalid field types
- **THEN** Fovea identifies the invalid record and does not apply its invalid output

### Requirement: Keep application bound to its saved intent
Applying a saved run MUST use that run's catalog identity, source identity, requested outputs, and write policies. Current YAML settings MUST NOT silently retarget, broaden, or change the saved application's replacement policy.

#### Scenario: Settings changed after generation
- **WHEN** the current YAML points to another catalog or changes replacement policy
- **THEN** apply remains bound to the selected saved run rather than using the new target or policy

#### Scenario: Saved catalog is missing or replaced
- **WHEN** the saved target no longer matches the catalog identity recorded by the run
- **THEN** Fovea preserves the results and reports a target conflict instead of guessing another catalog

### Requirement: Preserve independent generation and application state
Each output MUST retain its own generation, approval, application, and error state. A failure in one output MUST NOT remove another output's successful result or receipt. Retrying an output MUST NOT reopen unrelated completed work.

#### Scenario: Caption applied while tags remain pending
- **WHEN** a caption is approved and applied while tags remain unapproved or failed
- **THEN** the caption remains applied and later tagging work does not replace it

#### Scenario: Resume an interrupted automatic run
- **WHEN** compatible approved outputs remain unapplied after interruption
- **THEN** they can be applied without regeneration
- **AND** incompatible or unapproved records remain untouched and are reported

### Requirement: Write only the permitted native metadata
Fovea MUST write captions only to type-1, x-default comments, generated labels only beneath `florence/`, and completion markers beneath `fovea/florence/`. It MUST preserve unrelated comments, tags, other photos, and original files, and MUST NOT change the native catalog schema.

#### Scenario: Replace only the default caption
- **WHEN** caption replacement is approved
- **THEN** Fovea replaces the default caption and leaves other-language captions, titles, and tags unchanged

#### Scenario: Replace only Florence tag assignments
- **WHEN** tag replacement is approved
- **THEN** Fovea replaces that photo's `florence/` and legacy `florence-2/` assignments
- **AND** it preserves tag definitions, unrelated assignments, other photos, and caption markers

#### Scenario: Add missing tags without deleting existing ones
- **WHEN** tag policy is missing and an untracked photo already has Florence or manual tags
- **THEN** approved generated labels are added without deleting the existing assignments

### Requirement: Mark application only after successful persistence
Fovea MUST add `fovea/florence/caption_applied` and `fovea/florence/tags_applied` only for their corresponding successfully applied outputs. Each output and its marker MUST commit atomically. Markers MUST NOT be interpreted as proof of current source/model provenance.

#### Scenario: Generation without application
- **WHEN** an output has been generated or approved but not applied
- **THEN** no new application marker is assigned in digiKam

#### Scenario: Transaction fails
- **WHEN** writing an output or its marker fails
- **THEN** neither partial output changes nor a new marker remain from that transaction

#### Scenario: Tagging succeeds with zero labels
- **WHEN** a valid approved empty tag list is applied successfully
- **THEN** tagging is marked applied even though no new semantic label is assigned

#### Scenario: Model selection changes
- **WHEN** a completion marker exists and another model or revision is selected
- **THEN** the marker is not presented as evidence that the new model processed the photo
- **AND** deliberate catalog reanalysis requires replace rather than automatic freshness inference from that marker

### Requirement: Detect conflicts before applying results
Fovea MUST verify the saved target and current source fingerprint, then compare relevant catalog metadata with the recorded preconditions inside the write transaction. Incompatible source or metadata changes MUST retain the result as a conflict instead of overwriting newer work.

#### Scenario: Source file changed
- **WHEN** the photo contents no longer match the analyzed fingerprint
- **THEN** Fovea does not apply the stale result

#### Scenario: Manual caption added after analysis
- **WHEN** a caption appeared after a missing-caption result was generated
- **THEN** Fovea preserves that caption and reports the pending output as conflicting

#### Scenario: Florence tags edited before replacement
- **WHEN** targeted Florence assignments differ from the replacement preconditions
- **THEN** Fovea preserves the newer assignments and does not silently replace them

#### Scenario: Unrelated metadata changes
- **WHEN** unrelated tags or titles change while the targeted output's preconditions still match
- **THEN** applying the approved output preserves those unrelated changes

### Requirement: Recover safely between catalog and file commits
Fovea MUST persist the intended application state before the catalog write and make replay safe across the separate catalog and file commits. Recovery MUST distinguish already-applied output, unchanged preconditions, and conflicts using the recorded state, not a generic marker alone.

#### Scenario: Crash after catalog commit before local receipt
- **WHEN** the catalog already contains the exact intended output and corresponding marker but the local receipt is pending
- **THEN** replay records completion without blindly writing the result again

#### Scenario: Older marker predates the pending replacement
- **WHEN** a generic application marker exists but the catalog does not match the pending result's intended state
- **THEN** replay checks the recorded preconditions and does not assume the replacement succeeded

#### Scenario: Metadata changed after an ambiguous commit
- **WHEN** current targeted metadata matches neither the recorded before-state nor the intended after-state
- **THEN** replay reports a conflict and leaves current metadata untouched

### Requirement: Back up and bound catalog writes
Fovea MUST create a verified consistent backup before an application's first catalog mutation, keep write transactions short and outside inference, and use bounded retries for temporary locks. Persistent catalog-wide write failures MUST stop automatic generation while preserving pending work.

#### Scenario: Backup cannot be created
- **WHEN** the pre-write backup fails
- **THEN** no catalog mutation occurs and approved results remain available for a later apply

#### Scenario: Catalog remains locked
- **WHEN** bounded lock retries are exhausted
- **THEN** Fovea exits unsuccessfully with pending results and an actionable lock error
- **AND** run does not continue generating the rest of the catalog

#### Scenario: Nothing needs writing
- **WHEN** all results are unapproved, already applied, or otherwise ineligible
- **THEN** Fovea does not create a backup or open a write transaction

### Requirement: Keep result files recoverable and private
Fovea MUST use atomic durable file updates, enforce a single Fovea writer for a catalog's local state, and keep settings, runs, and backups Git-ignored. It MUST NOT automatically delete unapplied results or accept malformed records as success.

#### Scenario: Interrupt a result-file update
- **WHEN** the process stops while replacing a record
- **THEN** a previously committed complete record remains readable or the complete replacement is available
- **AND** temporary fragments are not treated as successful results

#### Scenario: Another Fovea writer is active
- **WHEN** a second invocation tries to modify the same catalog's run state
- **THEN** it fails clearly rather than racing the active writer

#### Scenario: Pending results survive later invocations
- **WHEN** another run starts or completes
- **THEN** unapproved, conflicting, or failed-to-apply records from earlier runs remain available

#### Scenario: Legacy run records are encountered
- **WHEN** existing pre-CLI result files lack the review schema or application preconditions
- **THEN** they remain available for inspection but are not silently approved or replayed
