# Tasks

## 1. Direct-Input Generation

- [x] 1.1 Add positional file/folder selection with recursive traversal,
  canonicalization, deduplication, clear failures, and no catalog access.
- [x] 1.2 Save reviewable catalog-free v2 records with source SHA-256,
  independent output status, provenance, approvals, and durable writes.
- [x] 1.3 Require direct paths for analyze and run; simplify caption/tag
  generation settings to booleans.
- [x] 1.4 Retain configuration
  precedence, output policies, and safe compatible-result handling.
- [x] 1.5 Make path-based `run` compose analysis and application, persisting
  the catalog binding for safe retries.
- [x] 1.6 Change caption/tag YAML and CLI switches from string tokens to
  boolean `true`/`false`.

## 2. Application and Recovery

- [x] 2.1 Require an explicit absolute database for direct-input apply and
  resolve exactly one native target by canonical source path.
- [x] 2.2 Verify source fingerprint and native identity; durably bind and
  prepare application preconditions before mutation, including safe retries.
- [x] 2.3 Apply generated direct-input outputs with missing-only safety and preserve manual
  approval, native metadata, backups, transactions, markers, and recovery.
- [x] 2.4 Preserve existing catalog-scope record and apply compatibility.

## 3. Verification

- [x] 3.1 Add isolated synthetic tests for recursive selection, no database
  reads, v2 records, source changes, review, and compatibility.
- [x] 3.2 Add disposable fixture tests for exact/ambiguous/missing matches,
  identity changes, existing-metadata skips, conflicts, backup, and crash recovery.
- [x] 3.3 Run automated checks and strict OpenSpec validation for this change.
- [x] 3.4 Test that `run` requires file/folder inputs and rejects album
  selection options; document the path-only workflow.
