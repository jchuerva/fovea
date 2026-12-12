# Tasks

Implement the numbered steps in order, with **one commit per step**. Each code step includes its focused regression tests and any necessary documentation corrections; step 8 covers cross-step integration only. Preserve existing private settings, runs, and backups. Do not write to a real catalog during implementation.

Validation commands below describe intended checks, not evidence that they ran. Respect the user's testing instructions and record unexecuted checks as **NOT RUN** rather than claiming a passing result.

## 1. Documentation and specifications

- [x] 1.1 Commit the proposal, design, both capability specs, this checklist, and updated README/guides before implementation. Add supersession notices to the earlier web-oriented OpenSpec artifacts without changing historical completion checkboxes. Verify the new change with `openspec validate add-cli-analysis-workflow --strict`, check documentation links and the staged diff, and clearly label the CLI as planned until its entry point exists.

## 2. YAML configuration and CLI argument definitions

- [x] 2.1 Add typed configuration and argument parsing with defaults < YAML < explicit CLI precedence, the absolute catalog path, exact/all-album selection, a single allowlisted model, enable/disable flags, and independent output policies. Add the safe YAML dependency and lock update, track `settings.example.yaml`, and ignore `settings.yaml`. Keep the existing entry point until step 6. Add focused tests for CLI-only invocation, precedence, unchanged YAML, quoted off values, disabled defaults, invalid types/models/paths/album choices, and unknown fields; verify through those tests when execution is authorized.

## 3. Independent catalog-agnostic inference outputs

- [x] 3.1 Extend the existing request/result contract and Florence adapter to request caption or tags independently, using one output per supervised request so a later failure cannot discard an earlier result. Preserve the pinned runtime, image decoding, reusable loaded model, provenance, and standalone caption diagnostic. Add focused fake-runtime tests for caption-only/tag-only requests, empty detection results, normalization, independent errors, serialization, and worker recovery; verify no catalog dependencies or namespace prefixes cross into the analyzer.

## 4. Durable reviewable result storage

- [x] 4.1 Add a small versioned JSON run store containing target/source/model identity, original suggestions, independent approved values, write preconditions, prepared attempts, receipts, and errors. Implement atomic durable updates, bounded run-path validation, a single-writer lock, compatible pending-result lookup, and explicit legacy/malformed-record handling with no automatic cleanup. Add focused tests for interrupted saves, invalid approval types, null versus empty tags, pending-result reuse, competing writers, changed approvals, and preservation of legacy files; verify files remain readable and no unsaved output is reported as durable.

## 5. Catalog selection and safe independent application

- [ ] 5.1 Replace per-photo caption checks and eager source discovery with batched output eligibility and pending-only source resolution. Implement whole-catalog/exact-album selection, source and relevant-metadata preconditions, independent native writes, separate applied markers, verified per-application backups, bounded lock retry, and before/after-state crash recovery. Add focused disposable-catalog tests for all output policies, manual/translated caption protection, additive missing tags, legacy Florence replacement, zero-label markers, rollback, stale sources, concurrent metadata edits, ambiguous commits, and preservation of unrelated metadata and original-file hashes; verify no schema additions or inference inside transactions.

## 6. Shared analyze, apply, and run coordination

- [ ] 6.1 Wire the three run-once commands through the same selection, generation, file-storage, approval, and application functions. Bind apply to saved intent; protect existing review decisions; resume only compatible in-scope work; install/load Florence only when needed in its prepared runtime. Replace the entry point, add a terminal progress bar/readable redirected output and stage-specific errors, and stop automatic generation on persistent write failures. Add fake-worker CLI tests for all commands, lazy setup, disabled generation, no-op selections, partial failures, in-flight source edits, saved-policy enforcement, progress/exit status, and applying without model dependencies; remove planned-command notices only when these commands are available.

## 7. Remove superseded web configuration and orchestration

- [ ] 7.1 Remove `web.py`, the web-only `AnalysisController` machinery, obsolete JSON toggle configuration and migration code, and their exclusively web-specific tests/documentation. Retain or move relevant catalog/runtime assertions into their owning test modules, preserve `fovea-caption`, and leave private historical files untouched. Verify no active entry points/imports reference removed modules, no supported usage requires an HTTP server, and all documentation links and CLI help remain coherent.

## 8. Integration verification and manual handoff

- [ ] 8.1 Add cross-step disposable-catalog coverage for analyze -> edited approval -> apply, automatic run, retry without inference, and a crash between catalog commit and file receipt. Deliver a concise manual checklist for JPEG/HEIC/RAW input, exact versus whole-catalog scope, independent policies, recovery, and digiKam backup/restore. Run only authorized verification, record unexecuted automated or real-model checks as NOT RUN, and verify the final diff, packaging/entry points, OpenSpec validation, and separate step commits without claiming historical smoke evidence validates the new CLI.

## Workflow follow-up

- Apply this change in a subsequent explicit implementation turn after the planning artifacts are presented.
- Do not archive this change or mark implementation steps complete merely because planning files exist.
- Keep new model comparisons, video, embeddings, search, continuous watching, and a review UI in separate changes.
