# Spec Delta

## Purpose

Lets operators select and replace local vision-model providers by capability while keeping Fovea's analysis results traceable to the model and source that produced them.

The integration sequence is Florence-2 captions first, then MobileCLIP image/text embeddings in a follow-on change. Captioning and embedding are separate capabilities; the generic contract below does not require this change to implement MobileCLIP or the later photo/video semantic-search workflow.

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
