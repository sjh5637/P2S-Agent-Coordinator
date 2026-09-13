# JetBrains Codex Standalone Skills Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `subagent-driven-development` or `executing-plans` to implement this plan task-by-task. Steps use checkbox syntax for tracking.

**Goal:** Install, validate, diagnose, update, recover, and uninstall P2S Codex skills as standalone JetBrains-compatible skills without modifying unrelated user skills.

**Architecture:** The five directories under `skills/` become a fourth manifest component set named `codexSkills`. The installer stages and swaps every target separately below `CodexSkillsRoot`; the uninstaller validates the full manifest before deleting only owned target directories. Doctor reports plugin and standalone availability independently.

**Tech Stack:** PowerShell 7 installer/module, Python CLI, pytest, Markdown.

---

## File structure

- `scripts/install.ps1`: accept, validate, inventory-check, and stage `CodexSkillsRoot`.
- `scripts/P2S.Install.psm1`: extend manifest schema, state classification, staging, and markers.
- `scripts/uninstall.ps1`: validate and remove manifest-owned Codex standalone targets.
- `src/p2s_coord/doctor.py` and `src/p2s_coord/cli.py`: report standalone availability.
- `tests/test_install_module.py`, `tests/test_install_scripts.py`, `tests/test_cli.py`: test each safety and diagnostic path.
- `pyproject.toml`, `.codex-plugin/plugin.json`, README and Korean guides: release 1.0.2 and explain JetBrains behaviour.

### Task 1: Define standalone skill inventory through failing installer tests

**Files:** Modify `tests/test_install_scripts.py:37-105,1260-1280`.

- [ ] Add `codex_skills: Path` to `InstallRoots`, then make `arguments()` add `-CodexSkillsRoot`, and make `roots()` return `tmp_path / "codex-standalone-skills"`.
- [ ] Add `test_fresh_install_writes_codex_standalone_skill_inventory`. It must install, load `install-manifest.json`, assert six `claudeSkills`, five `codexSkills`, a `SKILL.md`, and `.p2s-owner.json` in every listed standalone target.
- [ ] Run `python -m pytest tests/test_install_scripts.py::test_fresh_install_writes_codex_standalone_skill_inventory -q`; verify it fails because fixture/manifest support is absent.
- [ ] Commit only the red test: `git add tests/test_install_scripts.py; git commit -m "test: define Codex standalone skill install contract"`.

### Task 2: Implement manifest-owned standalone installation

**Files:** Modify `scripts/install.ps1:1-105`, `scripts/P2S.Install.psm1:99-190,192-440`, `tests/test_install_module.py`, `tests/test_install_scripts.py`.

- [ ] Add failing module tests whose valid manifest requires exactly `launcher`, `runtime`, `codexPlugin`, `claudeSkills`, and `codexSkills`; reject absent, empty, non-array, malformed, and unexpected `codexSkills` values.
- [ ] Run `python -m pytest tests/test_install_module.py -q`; confirm red state.
- [ ] In `install.ps1`, add `CodexSkillsRoot = "$env:USERPROFILE\\.agents\\skills"`; include it in root overlap checks. Read exactly five directory entries from `$SourceRoot\\skills`, create each target with `Assert-P2SChildPath`, and pass `CodexSkills`/`CodexSkillTargets` to state and staging calls. In complete update, compare prior paths and verify hashes/markers for all old entries.
- [ ] In `P2S.Install.psm1`, add `[string[]]$CodexSkillTargets` to `Get-P2SInstallationState`; include only those five paths in existing-target classification. Expand `Read-P2SManifest` to require a nonempty `codexSkills` array and validate every entry. Add `$CodexSkills`/`$CodexSkillTargets` to `New-P2SInstallationStage`; copy each to `codex-skill-$Index`, require `SKILL.md`, call `New-P2SStagedComponent`, and call `Add-P2SSwap` for each target.
- [ ] Run `python -m pytest tests/test_install_module.py tests/test_install_scripts.py::test_fresh_install_writes_codex_standalone_skill_inventory -q`; verify pass.
- [ ] Commit: `git add scripts/install.ps1 scripts/P2S.Install.psm1 tests/test_install_module.py tests/test_install_scripts.py; git commit -m "feat: install standalone Codex skills"`.

### Task 3: Prove shared-root safety, update, recover, and rollback

**Files:** Modify `tests/test_install_scripts.py`, `scripts/install.ps1`, `scripts/P2S.Install.psm1`.

- [ ] Add a test that writes `codex_skills / "my-personal-skill" / "SKILL.md"` before install, then confirms its exact bytes survive install, update, recovery, and uninstall.
- [ ] Add a test that deletes one owned standalone target and `InstallRoot`; plain install must fail with `use -Recover`, then `-Recover` restores the five targets while preserving `my-personal-skill`.
- [ ] Add a test that precreates `codex_skills / "p2s-coordination-start" / "SKILL.md"` with foreign bytes; fresh install must fail and retain those bytes.
- [ ] Run `python -m pytest tests/test_install_scripts.py -k "standalone or recover or rollback or foreign" -q`; confirm red cases before implementation and pass after.
- [ ] Ensure neither state collection nor checks enumerate arbitrary children of `CodexSkillsRoot`; only exact P2S target paths may be read or swapped.
- [ ] Commit: `git add scripts/install.ps1 scripts/P2S.Install.psm1 tests/test_install_scripts.py; git commit -m "test: protect unrelated Codex standalone skills"`.

### Task 4: Extend fail-closed uninstall inventory validation

**Files:** Modify `scripts/uninstall.ps1:1-225`, `tests/test_install_scripts.py`.

- [ ] Add failing tests: normal uninstall removes every P2S `codexSkills` target but leaves `my-personal-skill`; modifying an owned target causes uninstall to fail and leaves a byte-identical complete P2S snapshot.
- [ ] Run `python -m pytest tests/test_install_scripts.py -k "uninstall and standalone" -q`; confirm red state.
- [ ] Add `CodexSkillsRoot` to parameters and overlap validation. Convert each manifest `codexSkills` entry to a safe direct child of that root, add it to `ValidatedEntries` with label `Codex standalone skill`, then rely on existing duplicate, overlap, and `Assert-P2SOwnedDirectory` loops before phase-2 removal.
- [ ] Run `python -m pytest tests/test_install_scripts.py -k uninstall -q`; verify pass.
- [ ] Commit: `git add scripts/uninstall.ps1 tests/test_install_scripts.py; git commit -m "feat: uninstall owned Codex standalone skills"`.

### Task 5: Add independent doctor reporting

**Files:** Modify `src/p2s_coord/doctor.py:151-250`, `src/p2s_coord/cli.py:312-326`, `tests/test_cli.py:610-690`.

- [ ] Add a failing doctor fixture that creates all five `SKILL.md` files under a temporary root and sets `P2S_CODEX_SKILLS_ROOT`; assert `payload["codexSkills"] == {"compatible": True, "missing": []}`. Delete one skill and assert exit 2, the expected missing name, and a `CODEX_SKILLS_MISSING` issue.
- [ ] Run `python -m pytest tests/test_cli.py -k setup_diagnostics -q`; confirm failure.
- [ ] Define one fixed five-name tuple in `doctor.py`, resolve `P2S_CODEX_SKILLS_ROOT` with default `.agents/skills`, inspect only `name / "SKILL.md"`, and add `codexSkills` to JSON. Add one human-readable CLI status line; no diagnostic path may write files.
- [ ] Run `python -m pytest tests/test_cli.py -k "setup_diagnostics or doctor" -q`; verify pass.
- [ ] Commit: `git add src/p2s_coord/doctor.py src/p2s_coord/cli.py tests/test_cli.py; git commit -m "feat: diagnose Codex standalone skills"`.

### Task 6: Release 1.0.2 and explain the actual IDE path

**Files:** Modify `pyproject.toml`, `.codex-plugin/plugin.json`, version tests, `README.md`, `README.ko.md`, `docs/guides/first-use-after-install.ko.md`, `docs/guides/jetbrains-ide-install-prompts.ko.md`.

- [ ] Update version tests to expect `1.0.2`; add a guide test or explicit text assertion for `%USERPROFILE%\\.agents\\skills` and plugin-only insufficiency in JetBrains.
- [ ] Run `python -m pytest tests/test_version.py tests/test_plugin_skills.py -q`; confirm red state.
- [ ] Set package and plugin versions to `1.0.2`. Document: fresh install installs both plugin and standalone skills; a complete 1.0.1 installation uses `-Update`; restart JetBrains then use `$p2s-coordination-start` or `/skills`; all CLI examples retain the absolute `$P2S` launcher contract.
- [ ] Run `python -m pytest tests/test_version.py tests/test_plugin_skills.py -q`; verify pass.
- [ ] Commit: `git add pyproject.toml .codex-plugin/plugin.json README.md README.ko.md docs/guides tests; git commit -m "docs: explain JetBrains Codex skill installation"`.

### Task 7: Verify the complete release without touching user installations

**Files:** No production changes expected.

- [ ] Run `python -m pytest tests/test_install_scripts.py -q`; expected PASS.
- [ ] Run `python -m pytest tests/test_cli.py tests/test_install_module.py tests/test_plugin_skills.py tests/test_version.py -q`; expected PASS.
- [ ] Run `git diff main...HEAD --check`, `git status --short`, and `git log --oneline main..HEAD`; expected no whitespace errors, clean worktree, and only plan-aligned commits.
- [ ] If verification reveals a defect, add a focused red test, make the minimal correction, rerun the exact test and affected full suite, then commit `test: finalize standalone skill installation coverage`.
