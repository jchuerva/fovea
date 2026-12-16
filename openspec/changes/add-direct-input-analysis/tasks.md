# Tasks

## 1. Direct-Input Generation

- [x] 1.1 Add positional file/folder selection with recursive traversal,
  canonicalization, deduplication, clear failures, and no catalog access.
- [x] 1.2 Save reviewable catalog-free v2 records with source SHA-256,
  independent output status, provenance, approvals, and durable writes.
- [x] 1.3 Require direct paths for analyze; retain catalog-aware automatic run
  and simplify caption/tag generation settings to booleans.
- [x] 1.4 Retain configuration
  precedence, output policies, and safe compatible-result handling.
- [x] 1.5 Extend `run` to accept direct paths/folders and automatically apply
  generated outputs through safe direct-input catalog binding.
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
- [x] 3.4 Test path-based `run`, catalog-mode compatibility, boolean settings,
  and document `--all-albums` behavior.
