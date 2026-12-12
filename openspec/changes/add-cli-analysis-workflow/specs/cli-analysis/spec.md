# Spec Delta

## Purpose

Lets operators analyze cataloged photos through a run-once CLI with YAML settings, independent caption and tag policies, and optional review before catalog writes.

## ADDED Requirements

### Requirement: Configure the photo workflow with YAML and CLI arguments
Fovea MUST accept an absolute catalog database path, an optional album-ID selection, one supported Florence model, a generation enable flag, and independent output policies. Explicit CLI arguments MUST override YAML values, which override defaults, without rewriting YAML.

#### Scenario: Override selected settings for one invocation
- **WHEN** a command supplies an album selection or output policy also present in YAML
- **THEN** the explicitly supplied values replace those YAML values for that invocation
- **AND** omitted CLI options retain the YAML values and the file remains unchanged

#### Scenario: Run with only CLI settings
- **WHEN** the default settings file is absent and CLI arguments supply the required configuration
- **THEN** Fovea runs with those arguments and documented defaults
- **AND** an explicitly requested missing configuration file produces an error

#### Scenario: Reject invalid configuration before setup
- **WHEN** settings contain a relative database path, an unsupported model, an invalid policy, unknown keys, or incorrect value types
- **THEN** Fovea reports the configuration error before runtime installation, inference, or catalog writes

### Requirement: Keep generation disabled by default
Fovea MUST default to disabled Florence generation, the allowlisted pinned base model, and `missing` for both outputs. An invocation with generation disabled MUST NOT install or run Florence.

#### Scenario: Generation is disabled
- **WHEN** an operator invokes analyze or run without enabling Florence
- **THEN** Fovea clearly reports that generation is disabled and performs no inference or automatic application

#### Scenario: Apply previously approved results with generation disabled
- **WHEN** the operator explicitly invokes apply for an existing run
- **THEN** Fovea can apply that run's approved results without enabling or installing Florence

### Requirement: Provide separate and combined run-once commands
Fovea MUST provide `analyze` for generation without catalog writes, `apply --run <run-id>` for approved application without inference, and `run` for the complete automatic flow. Commands MUST exit after their selected work, without a web server or continuous watcher.

#### Scenario: Generate suggestions for review
- **WHEN** the operator invokes analyze
- **THEN** Fovea saves generated suggestions locally with no automatic approvals
- **AND** the catalog and original media remain unchanged

#### Scenario: Apply one saved run
- **WHEN** the operator invokes apply with a valid run ID
- **THEN** only approved, unapplied outputs belonging to that run are considered
- **AND** Fovea does not install dependencies, load a model, or generate new output

#### Scenario: Run the complete workflow
- **WHEN** the operator invokes run with enabled generation
- **THEN** Fovea durably saves its generated outputs, approves them automatically, and applies them through the same application behavior as apply
- **AND** existing unapproved review records are never automatically approved

#### Scenario: Apply cannot be redirected
- **WHEN** a saved run targets a different catalog than a supplied override
- **THEN** Fovea rejects the mismatch instead of reusing photo IDs in another catalog

### Requirement: Select whole catalogs or exact albums
Fovea MUST use all catalog albums when album selection is omitted, and exact album IDs when supplied. Repeated CLI album arguments MUST replace the YAML selection, and an explicit all-albums option MUST clear it. Invalid IDs, an explicit empty list, and conflicting selection options MUST fail rather than broaden scope.

#### Scenario: Whole-catalog default
- **WHEN** album selection is omitted
- **THEN** all eligible cataloged photos are candidates, including photos in subalbums

#### Scenario: Exact selected albums
- **WHEN** album 12 is selected and album 13 is its child
- **THEN** only album 12 is included unless album 13 is explicitly selected too

#### Scenario: Invalid or conflicting selection
- **WHEN** album IDs are missing from the catalog, the explicit list is empty, or all-albums and explicit IDs are supplied together
- **THEN** Fovea reports an error before inference and writes

### Requirement: Preserve read-only discovery and source boundaries
Fovea MUST validate catalog readability and compatibility before setup, discover active photos only from catalog records, and resolve pending sources within their catalog collection roots. Discovery MUST NOT modify the catalog or originals, scan for unindexed files, or fabricate unresolved paths.

#### Scenario: Incompatible or unreadable catalog
- **WHEN** the configured catalog cannot be opened or lacks required native schema
- **THEN** Fovea reports an actionable error before installing or invoking Florence

#### Scenario: Pending source cannot be resolved safely
- **WHEN** a pending photo is unreadable, its collection is unavailable, or resolution escapes its collection root
- **THEN** Fovea records an identifying source failure and does not send that photo to the analyzer

#### Scenario: Catalog contains video and unindexed neighbors
- **WHEN** an album contains video records or files absent from the catalog
- **THEN** neither is analyzed by this photo workflow

### Requirement: Apply independent output policies
Fovea MUST support `off`, `missing`, and `replace` independently for captions and tags. Off outputs MUST remain untouched. Missing captions MUST respect every existing nonempty type-1 caption; missing tags MUST use application markers and compatible saved results rather than the presence of object labels.

#### Scenario: Preserve a caption while generating tags
- **WHEN** a photo already has a caption but lacks tagging completion and compatible staged tags
- **THEN** caption missing skips caption generation while tags missing requests only tags

#### Scenario: Preserve tags while generating a caption
- **WHEN** caption is missing and tag policy is off
- **THEN** only a caption is requested and no tag assignments are changed

#### Scenario: Preserve another-language caption
- **WHEN** caption policy is missing and a nonempty type-1 caption exists in any language
- **THEN** Fovea does not generate or write a default caption

#### Scenario: Zero-label tagging already completed
- **WHEN** the tagging application marker is present but no Florence object labels are assigned
- **THEN** missing mode considers tagging completed rather than repeatedly requesting inference

#### Scenario: Reanalyze explicitly
- **WHEN** replace is selected for an output with a previously applied result
- **THEN** that output requires new generation rather than reuse of an old applied result
- **AND** compatible, unapplied work can still be resumed without duplicate inference

### Requirement: Avoid redundant inference
Fovea MUST determine required outputs using catalog metadata and compatible local records before opening unnecessary sources or loading a model. Compatibility MUST include the target, source identity, model revision, output contract, and requested policy. Unapproved compatible results MUST remain awaiting review instead of being regenerated.

#### Scenario: No work needs inference
- **WHEN** every selected output is off, already completed, or compatibly staged
- **THEN** Fovea performs no model setup or inference
- **AND** it reports skipped, awaiting-review, or pending-application work accurately

#### Scenario: Source changed after staging
- **WHEN** a pending source no longer matches its recorded fingerprint
- **THEN** the saved result is reported as stale and cannot be applied as current output

#### Scenario: Source changes during inference
- **WHEN** the source fingerprint differs before and after a requested output is generated
- **THEN** Fovea reports that output as invalid for the captured source instead of accepting misleading provenance
- **AND** previously persisted results are retained rather than silently replaced

#### Scenario: Approved work is outside the current run scope
- **WHEN** an automatic run encounters an older approved result outside its selected albums or output policies
- **THEN** that result is not automatically applied

### Requirement: Keep generation catalog independent and failure isolated
The analyzer MUST accept an opaque reference, a readable source, and requested outputs, and return plain captions or labels with provenance and per-output outcomes. It MUST NOT depend on catalog schema, IDs, namespaces, or write policy. A failed output MUST NOT discard another successful output.

#### Scenario: Request tags only
- **WHEN** only tags are requested
- **THEN** the analyzer runs object detection without caption generation and returns unprefixed labels

#### Scenario: One task fails
- **WHEN** caption generation succeeds and tagging fails
- **THEN** the caption is durably retained and the tagging failure is recorded independently
- **AND** a compatible retry requests only the unfinished output

#### Scenario: Model worker crashes or times out
- **WHEN** inference exceeds its timeout or its worker crashes
- **THEN** Fovea reports the affected output failure and can process later work without losing previously persisted outputs

### Requirement: Prepare only the supported runtime when needed
Fovea MUST automatically prepare its locked Florence dependencies and pinned model assets only when enabled, eligible inference requires them. Setup MUST use an allowlisted installation plan, report failures explicitly, and keep one serial supervised model worker loaded across requests.

#### Scenario: First inference requires setup
- **WHEN** a selected eligible output requires an unavailable Florence runtime or model
- **THEN** Fovea prepares the fixed dependencies and model before processing
- **AND** a setup failure is reported without catalog writes or a false ready state

#### Scenario: Runtime and model are already available
- **WHEN** another photo needs inference during the same invocation
- **THEN** Fovea reuses the prepared runtime and loaded model instead of reinstalling or loading another model copy

### Requirement: Report generation and application separately
Fovea MUST show a terminal progress bar with "X of Y photos analyzed" and final counts distinguishing generated/applied outputs, review, pending application, skips, and failures. Redirected output MUST remain readable without terminal control sequences. Failures MUST identify the photo and local result record, and unresolved errors MUST produce an unsuccessful exit.

#### Scenario: Analysis succeeds but application fails
- **WHEN** a result is generated but the catalog write fails
- **THEN** it is reported as pending application, not as failed model inference or successful application

#### Scenario: Manual review is the intended next step
- **WHEN** analyze completes with valid unapproved results and no errors
- **THEN** awaiting review is reported as a normal outcome rather than a failure

### Requirement: Retain the isolated photo diagnostic
Fovea MUST keep the existing `fovea-caption --photo` diagnostic usable through the shared catalog-independent analyzer without introducing a second inference implementation.

#### Scenario: Run the diagnostic without a catalog
- **WHEN** the operator invokes the existing isolated-photo diagnostic with its prepared runtime
- **THEN** it returns a caption and provenance without reading or writing a digiKam catalog
