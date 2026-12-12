# Spec Delta

> Historical contract: [add-cli-analysis-workflow](../../../add-cli-analysis-workflow/proposal.md)
> supersedes settings-page setup, JSON provider state, and multi-capability
> operator configuration for the initial photo workflow. This delta remains
> the record of the earlier scope, not a requirement to retain the web UI.

## Purpose

Lets operators select and replace local vision-model providers by capability while keeping Fovea's analysis results traceable to the model and source that produced them.

The integration sequence is Florence-2 captions first, then MobileCLIP image/text embeddings in a follow-on change. Captioning and embedding are separate capabilities; the generic contract below does not require this change to implement MobileCLIP or the later photo/video semantic-search workflow.

The local settings workflow MUST prepare an implemented provider's pinned runtime and model assets before enabling it for analysis.

## ADDED Requirements

### Requirement: Configure providers by analysis capability
Fovea MUST allow the configured provider and model revision to be selected independently for each supported analysis capability.

#### Scenario: Configure caption and embedding providers
- **WHEN** an operator selects a caption provider and a separate embedding provider
- **THEN** Fovea uses each configured provider only for its assigned capability

### Requirement: Reject unsupported provider capabilities
Fovea MUST reject a provider configuration when a selected provider does not support the capability assigned to it.

#### Scenario: Provider lacks the configured capability
- **WHEN** a provider is configured for a capability it does not support
- **THEN** Fovea reports the configuration error and does not start affected analysis jobs

### Requirement: Record analysis provenance
Fovea MUST associate each persisted analysis result with its capability, provider, model revision, source fingerprint, and analysis time.

#### Scenario: Identify which model analyzed a media item
- **WHEN** an analysis result is persisted
- **THEN** the result records the provider and model revision, the analyzed source fingerprint, and when analysis occurred

### Requirement: Detect stale analysis
Fovea MUST be able to identify analysis results that do not match the current source fingerprint or configured model revision for their capability.

#### Scenario: Source or model revision changes
- **WHEN** the current source fingerprint or configured model revision differs from the values recorded with an existing result
- **THEN** Fovea identifies that result as stale and does not treat it as current analysis

### Requirement: Manage model availability from local settings
Fovea MUST show registered model providers in the local settings page, including their capability, model revision, setup state, and available action.

#### Scenario: Install Florence-2 from settings
- **WHEN** an operator opens settings for an installed Florence-2-capable build
- **THEN** Fovea shows Florence-2 for captions and offers an action to install and enable it

#### Scenario: Provider is not implemented
- **WHEN** no registered provider supports a planned capability such as MobileCLIP embeddings
- **THEN** Fovea reports that the provider is unavailable and does not offer an enable action

### Requirement: Install a provider before enabling it
Fovea MUST complete an implemented provider's pinned runtime and model-asset setup before that provider can serve configured analysis jobs.

#### Scenario: Successful setup
- **WHEN** an operator starts installation for Florence-2
- **THEN** Fovea installs the locked Python runtime and pinned model assets in a separate process, then enables Florence-2 for caption analysis

#### Scenario: Settings remain responsive during setup
- **WHEN** a provider installation is running
- **THEN** the settings page remains available and reports that setup is in progress

### Requirement: Keep failed installations disabled
Fovea MUST not enable a provider whose required runtime or model assets failed to install.

#### Scenario: Installation fails
- **WHEN** provider setup exits with an error
- **THEN** Fovea records an actionable, path-redacted error, leaves the provider disabled, and permits a later retry

### Requirement: Persist model provider setup state
Fovea MUST persist enabled provider selections and setup status in a versioned, crash-safe local JSON file written by the service.

#### Scenario: Restart after successful setup
- **WHEN** Fovea restarts after a provider was successfully enabled
- **THEN** the settings page restores the provider selection and reports its verified ready state

#### Scenario: Restart during setup
- **WHEN** Fovea restarts while a provider installation was in progress
- **THEN** Fovea marks the interrupted setup as retryable and does not enable the provider without verification

### Requirement: Restrict installation actions
Fovea MUST allow provider installation only through same-origin requests to the loopback settings service and MUST execute only provider-owned, allowlisted installation plans.

#### Scenario: Reject cross-origin installation
- **WHEN** a provider installation request does not come from the local settings origin
- **THEN** Fovea rejects the request without starting setup

#### Scenario: Reject custom installation commands
- **WHEN** a request attempts to supply a command, executable path, model download URL, or unrelated provider identifier
- **THEN** Fovea rejects the request and executes no installer
