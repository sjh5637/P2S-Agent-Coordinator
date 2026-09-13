# Guided Onboard Implementation Plan

**Goal:** Add one read-only `onboard` plan that combines safe setup and configuration candidates, with one hash-protected apply approval.

### Task 1: CLI contract tests

- Add failing tests in `tests/test_cli.py` for `onboard --mode adopt` read-only JSON, unsupported `repair`, wrong planId, and a matching apply.
- Run the exact tests; confirm `onboard` is currently an unknown command.
- Add parser arguments and a handler in `src/p2s_coord/cli.py` using existing `_apply_or_print`.
- Re-run exact tests and commit `feat: add onboard CLI contract`.

### Task 2: Combined plan service

- Add failing `tests/test_onboard_service.py` fixtures with a dirty `CLAUDE.md`, docs, and package test script; assert no bytes change during planning, one plan contains setup mutations plus config, and metadata names selected/excluded candidates.
- Implement `src/p2s_coord/onboard_service.py`; reuse setup marker/ledger behaviour, construct the resulting config in memory, and return one `MutationPlan`.
- Use only exact `package.json` `test` script as automatic verification; record build/deploy/emulator candidates without selecting or running them.
- Run service tests and commit `feat: build guided onboard plan`.

### Task 3: Safety and readiness tests

- Add failing tests for stale `CLAUDE.md`/config rejection, no root/doc/test candidates remaining baseline with unresolved reasons, and no subprocess execution during planning.
- Implement minimal observations/metadata needed for drift protection and readiness calculation.
- Run `tests/test_onboard_service.py`, `tests/test_cli.py`, `tests/test_setup_service.py`, and `tests/test_configuration_service.py`; commit `test: cover guided onboard safety`.

### Task 4: Skills and documentation

- Update `skills/p2s-coordination-setup/SKILL.md`, Claude template equivalent, README files, and first-use guide with `onboard` as the recommended initial flow; retain advanced separate setup/configure instructions.
- Add tests that every installer-distributed skill preserves the absolute `$P2S` launcher contract and documents no automatic apply/deploy.
- Bump package/plugin version for update delivery, run version/plugin tests, and commit docs/release metadata.

### Task 5: Full verification

- Run the complete pytest suite, installer integration suite, `git diff --check`, and review `git status`.
- Manually create an `onboard --mode adopt` plan against a dirty fixture, verify zero mutations before apply, then verify only planned files change after matching apply.
