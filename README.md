# P2S Agent Coordinator

> **This page describes the old product (kept in `backup/`). Do not install from it.** To install the current skill, `p2s-coordinator`, follow [skill/INSTALL.ko.md](skill/INSTALL.ko.md). What it does: [skill/README.md](skill/README.md).

[한국어 안내서](README.ko.md)

## Overview

P2S provides local coordination for Codex and Claude Code: an installed `p2s-coord` launcher, a Codex plugin, five JetBrains-compatible Codex standalone skills, and six Claude skills. Codex implements and hands off itemized evidence; Claude independently verifies, decides whether durable memory needs updating, and finalizes. These roles are a workflow contract, not an identity check enforced by the CLI.

Project instructions remain project-owned. Under the target's `.agent-coordination/`, `config.json` holds policy and routing, `runtime/` holds local claims and the active index, `handoffs/` holds pending details, and `archive/` plus `ledger.md` preserve finalized history. Runtime is Git-ignored; durable records can be reviewed in Git.

## Safety guarantees

- `setup`, `migrate-legacy`, and `detach` first produce a read-only JSON plan. Apply only a reviewed `planId`; changed targets or observed inputs reject stale plans. Review a fresh plan after drift.
- Installation ownership uses `install-manifest.json`, component `.p2s-owner.json` markers, and SHA-256 payload hashes covering files **and directory entries**, including empty directories. Foreign destinations and modified owned components are refused. Unsafe broad, overlapping, or linked roots are rejected.
- Install/update stage and validate components, then swap them transactionally. Failure triggers automatic rollback. Transaction backups are retained only if rollback itself fails, with their location in the error.
- Uninstall validates the full manifest inventory and ownership before deletion. It deletes only listed owned installation components and installation metadata, pruning empty installation containers. It preserves unrelated paths and every project record. The deletion phase is **not atomic**; a filesystem failure can leave a partial uninstall.
- Detach removes only managed marker blocks in the target project's `AGENTS.md` and `CLAUDE.md`. It preserves surrounding instructions and all `.agent-coordination` records.

Claims are advisory within one checkout. Do not put credentials, secrets, transcripts, or full logs in coordination records.

## Requirements

Use Windows, PowerShell 7 (`pwsh`), Git, and Python **3.11 or newer**. `pyproject.toml` declares no runtime dependencies; its test extra requires `pytest>=8.3,<9`. The current CLI help was checked under Python 3.12. The installer invokes a Python launcher with `-3`, then records the exact resolved interpreter; keep that interpreter available.

Run these in PowerShell 7:

```powershell
$PSVersionTable.PSVersion
git --version
py -3 -c 'import sys; print(sys.executable); print(sys.version); assert sys.version_info >= (3, 11)'
```

Installed-launcher tests cover Unicode, spaces, and shell metacharacters in local drive paths and arguments. TEMP and installed Python metadata currently require **drive-letter paths**. This is not a promise of UNC support. Use local drive paths for these examples and avoid linked installation roots.

## Install

Set these variables once per PowerShell session. Replace the two example repository paths: `$CoordinatorRoot` is this tool's source repository; `$ProjectRoot` is the separate project you want to coordinate. The three installation roots below are the defaults.

```powershell
$CoordinatorRoot = 'C:\Dev\P2S-Agent-Coordinator'
$ProjectRoot = 'C:\Dev\MyProject'
$InstallRoot = Join-Path $env:USERPROFILE '.p2s-agent-coordinator'
$ClaudeSkillsRoot = Join-Path $env:USERPROFILE '.claude\skills'
$CodexPluginRoot = Join-Path $env:USERPROFILE '.codex\plugins\p2s-agent-coordination'
$CodexSkillsRoot = Join-Path $env:USERPROFILE '.agents\skills'
$P2S = Join-Path $InstallRoot 'bin\p2s-coord.cmd'
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\install.ps1 -Scope CurrentUser -PythonLauncher 'py' -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot -CodexSkillsRoot $CodexSkillsRoot
```

The runtime goes under `versions/<version>` with a launcher in `bin`; installation metadata lives in `$InstallRoot`. Six `p2s-*` skills go into `$ClaudeSkillsRoot`, the plugin into `$CodexPluginRoot`, and the five Codex skills into `$CodexSkillsRoot`. JetBrains Codex IDE reads the standalone skills, not plugin-contained skills; restart the IDE after installation and use `$p2s-coordination-start` or `/skills` to confirm discovery. The installer **does not change PATH**. Installed CLI examples use the in-memory `$P2S` path and PowerShell's call operator `&`.

For the default location, the canonical installed launcher expression is:

```powershell
$P2S = Join-Path $env:USERPROFILE '.p2s-agent-coordinator\bin\p2s-coord.cmd'
```

Public install parameters are `-Scope CurrentUser`, `-Update`, `-Recover`, `-PythonLauncher`, `-InstallRoot`, `-ClaudeSkillsRoot`, `-CodexPluginRoot`, and `-CodexSkillsRoot`. `-PythonLauncher` names a launcher accepting `-3 -c`, not an arbitrary Python executable. Custom roots must be distinct and nonoverlapping; reuse the exact roots for update and uninstall.

| Installation state | Safe action |
| --- | --- |
| fresh | Run the normal install command. |
| complete | Leave it unchanged, or use `-Update` only with a strictly newer package. |
| `recoverable-partial` | Stop for user review; run `-Recover` only after explicit approval and only for marker-proven P2S components. |
| foreign, marker mismatch, or unsafe | Do not delete, overwrite, or bypass ownership checks. Preserve the error for maintainer review. |

`-Recover` is not an automatic reinstall or cleanup command, and cannot be combined with `-Update`. See the [JetBrains install prompts](docs/guides/jetbrains-ide-install-prompts.ko.md) and the [first-use guide](docs/guides/first-use-after-install.ko.md) for the review-first flow.

## Verify installation

```powershell
& $P2S version
& $P2S --help
& $P2S --repo $ProjectRoot doctor --setup
& $P2S --repo $ProjectRoot doctor --setup --json
```

At this HEAD, `version` prints `1.0.2`. Setup diagnostics report runtime, project configuration, Codex plugin, Codex standalone skills, and Claude skills compatibility. A project not yet set up can report missing configuration; repeat after applying setup. `doctor --setup` discovers default installation locations, so custom-root diagnostics can report missing components even when your custom `$P2S` runs. Inspect the configured locations rather than interpreting this as a full custom-install ownership audit.

## Quick start: new project

Use `new` for a new project without an existing coordination workflow. P2S does not initialize Git. Run this initialization only if the target is genuinely new. Have an initial commit before claiming and handing off work, so Git HEAD exists.

```powershell
New-Item -ItemType Directory -Path $ProjectRoot -ErrorAction Stop | Out-Null
git -C $ProjectRoot init
git -C $ProjectRoot commit --allow-empty -m 'Initialize project'
$setupPlan = & $P2S --repo $ProjectRoot setup --mode new | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Setup planning failed.' }
$setupPlan | ConvertTo-Json -Depth 20
```

Review mutations, hashes, marker preview, configuration replacement reason, and unresolved entries. Only after approving that plan, run this separate block:

```powershell
& $P2S --repo $ProjectRoot setup --mode new --apply $setupPlan.planId
if ($LASTEXITCODE -ne 0) { throw 'Setup apply failed; review a fresh plan.' }
& $P2S --repo $ProjectRoot doctor --setup
& $P2S --repo $ProjectRoot doctor
```

Setup adds managed instruction blocks, configuration, a runtime ignore rule, and the ledger where needed. Runtime and detail directories are populated as commands need them. Review project changes in Git before beginning substantive work.

## Adopt an existing project

Choose `adopt` when the target already has agent instructions, legacy handoffs, or a memory workflow. Adoption preserves legacy source files and surrounding instructions and sets `transition`. Existing `AGENTS.md`/`CLAUDE.md` are candidates; if neither exists, setup targets `CLAUDE.md` and reports missing root instructions. A detected `development_guidelines/developer_guidelines_index.md` supplies routing candidates.

```powershell
git -C $ProjectRoot status --short
$adoptPlan = & $P2S --repo $ProjectRoot setup --mode adopt | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Adoption planning failed.' }
$adoptPlan | ConvertTo-Json -Depth 20
```

After reviewing and approving the plan:

```powershell
& $P2S --repo $ProjectRoot setup --mode adopt --apply $adoptPlan.planId
if ($LASTEXITCODE -ne 0) { throw 'Adoption apply failed; review a fresh plan.' }
& $P2S --repo $ProjectRoot doctor --setup
& $P2S --repo $ProjectRoot doctor
```

`setup --mode repair` uses the same plan/apply process for project setup repair. Read `configReplacementReason`: missing or invalid config can be replaced with defaults in the reviewed plan. Repair is not installation ownership recovery and does not fix every ledger or legacy conflict.

## Daily Codex → Claude workflow

This example coordinates a documentation review in the **target project**. Use actual paths, work summaries, checks, and item IDs for your task. Continue with the Install session variables. A Work-Key is a safe identifier of up to 128 characters: start with a letter or digit, then use letters, digits, `.`, `_`, or `-`.

First, Codex reads context and the routed documents, then captures claim JSON directly into memory:

```powershell
$workKey = 'DOC-001'
& $P2S --repo $ProjectRoot context --path 'README.md' --work-key $workKey
$route = & $P2S --repo $ProjectRoot docs-route --change-type documentation --intent 'Review project onboarding' --path 'README.md' | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Document routing failed.' }
$route | ConvertTo-Json -Depth 10
$claim = & $P2S --repo $ProjectRoot claim --work-key $workKey --agent codex --path 'README.md' --summary 'Review project onboarding' | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Claim failed.' }
$ownerToken = $claim.ownerToken
Remove-Variable claim
```

Read `readAlways` and `readNow`, perform the work, and run project-required verification. This example records a real whitespace check; it does not replace the selected profile's checks or substantive review. Add each actual required command and exit code. Keep report and evidence files in TEMP outside the target checkout, with no secrets. Their contents enter durable records; TEMP is not a secret store.

```powershell
git -C $ProjectRoot diff --check
$checkExit = $LASTEXITCODE
if ($checkExit -ne 0) { throw 'Resolve the check failure before this handoff.' }
$reportPath = Join-Path $env:TEMP ('p2s-report-' + [guid]::NewGuid().ToString('N') + '.json')
$report = @{
    lifecycleState = 'handoff-pending'
    summary = 'Project onboarding reviewed; ready for independent verification.'
    items = @(@{ id = 'DOC-1'; summary = 'Review onboarding instructions'; required = $true; verification = 'unverified' })
    tests = @(@{ command = 'git diff --check'; exitCode = $checkExit })
    risks = @()
    documentImpact = @('README.md reviewed')
    memoryCandidate = $false
    memoryReasons = @()
    verificationProfile = $route.verificationProfile
}
$report | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $reportPath -Encoding utf8NoBOM
& $P2S --repo $ProjectRoot handoff --work-key $workKey --report $reportPath --token $ownerToken
if ($LASTEXITCODE -ne 0) { throw 'Handoff failed; preserve the claim and error.' }
Remove-Variable ownerToken
```

A normal claimed handoff releases the claim after recording the handoff. An unclaimed small task can omit `--token`. To retain an existing claim, use `--keep-claim` and a report lifecycle of `blocked` or `paused`; it requires the matching token. Do not remove `$ownerToken` after a retained handoff.

Report fields must match this schema. `updates` is an optional list of nonempty strings. Item `evidence` and `risks` are optional string lists. Item verification accepts `unverified`, `partial`, `complete`, `accepted-no-change`, or `superseded`; IDs must be unique, and `required`/`memoryCandidate` must be booleans. Each report test has only `command` and integer `exitCode`. Reports are bounded UTF-8 JSON regular files (256 KiB maximum); linked paths are refused.

Claude now consumes the selected handoff. In another PowerShell session, restore the nonsecret Install variables and `$workKey`; do not transfer the former owner's token.

```powershell
$consumed = & $P2S --repo $ProjectRoot consume --work-key $workKey | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Consume failed.' }
$consumed | ConvertTo-Json -Depth 20
if (-not $consumed.snapshotMatches -or -not $consumed.headMatches) { throw 'Snapshot drift: review and use the partial/reopen workflow.' }
```

`consume` is read-only: it compares Git HEAD and file snapshots and returns metadata, `snapshotMatches`, `changedPaths`, and `headMatches`. Claude independently inspects source and item outcomes, reruns required checks, and handles memory. The CLI does not run tests or update Claude memory.

After independent review confirms `DOC-1` is complete, generate fresh evidence. Add all commands required by the handoff's profile, using exactly their configured command strings, actual exit codes, and execution times.

```powershell
git -C $ProjectRoot diff --check
$verifyExit = $LASTEXITCODE
$executedAt = [DateTimeOffset]::UtcNow.ToString('o')
if ($verifyExit -ne 0) { throw 'Verification failed; do not finalize complete.' }
$evidencePath = Join-Path $env:TEMP ('p2s-evidence-' + [guid]::NewGuid().ToString('N') + '.json')
$evidence = @{
    items = @{ 'DOC-1' = 'complete' }
    tests = @(@{ command = 'git diff --check'; exitCode = $verifyExit; executedAt = $executedAt })
}
$evidence | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $evidencePath -Encoding utf8NoBOM
& $P2S --repo $ProjectRoot finalize --work-key $workKey --verification complete --memory-disposition not-required --evidence-file $evidencePath
if ($LASTEXITCODE -ne 0) { throw 'Finalization failed; retain evidence and inspect the error.' }
```

Evidence has exactly `items` (an ID-to-result object) and `tests` (records with exactly `command`, `exitCode`, `executedAt`), with a 1 MiB limit. Evidence item results must be `complete`, `accepted-no-change`, or `superseded`, even for partial finalization. Terminal finalization requires explicit evidence for every required item, successful required profile checks, matching snapshot, and appropriate memory disposition. It archives detail and writes a ledger entry.

Use `not-required` only when no durable memory update is needed. Durable reasons are `architecture`, `data-contract`, `security-rule`, `durable-user-decision`, `project-rule`, and `persistent-risk`; terminal finalization with these reasons requires `updated`, after Claude actually updates memory. `memoryCandidate` alone is not the deciding condition.

For unfinished work, failed memory updates, or snapshot drift, prepare evidence containing only truly terminal item results (omit unfinished items) and actual checks. This is an alternative to terminal finalization, using that prepared `$evidencePath`:

```powershell
& $P2S --repo $ProjectRoot finalize --work-key $workKey --verification partial --memory-disposition not-required --evidence-file $evidencePath --next-lifecycle active
```

`partial` keeps the handoff and active record; `--next-lifecycle` must be `active` or `blocked`. Use `--memory-disposition failed` when a memory update failed; it is allowed only with `partial`. Terminal results forbid `--next-lifecycle`. A later follow-up to finalized work uses an explicit reason and preserves archive history:

```powershell
& $P2S --repo $ProjectRoot reopen --work-key $workKey --reason 'Additional verification is needed'
& $P2S --repo $ProjectRoot context --work-key $workKey
```

## Claim threshold and owner token

The current default policy calls for a claim when **any** condition holds: **at least 2 paths**, change type **`domain-logic`, `data-contract`, or `security-rule`**, or estimated duration **at least 30 minutes**. The default TTL is **120 minutes**. These are agent policy thresholds, not automatic CLI inference from your intent or elapsed time. A smaller task may still claim, as in the example.

Repeat `--path` for multiple paths. Paths are repository-relative; directory claims overlap descendants, and Windows comparisons are case-insensitive. For a rename, claim both old and new paths. Overlapping other Work-Keys are rejected. Expiry is reported as stale, not silently deleted; explicit release or takeover resolves ownership. One checkout is still shared writable state.

**Never put an owner token literal in terminal history or a Git-tracked file.** Capture claim/takeover JSON directly as above, never print or log it, and pass `--token $ownerToken`. `.agent-coordination/runtime/` is Git-ignored, but its stored token remains sensitive. Avoid transcripts or debug logging that expose expanded arguments. Do not force-add runtime files, embed tokens in scripts, or put tokens in reports/evidence.

While holding a claim, renew when needed; release only when intentionally relinquishing it. These are separate actions, not a sequence to run automatically:

```powershell
& $P2S --repo $ProjectRoot renew --work-key $workKey --token $ownerToken
```

```powershell
& $P2S --repo $ProjectRoot release --work-key $workKey --token $ownerToken
if ($LASTEXITCODE -eq 0) { Remove-Variable ownerToken }
```

After an explicit ownership decision, takeover rotates the token, records previous owner and reason, and does not require the old token. It is not restricted to expired claims:

```powershell
$taken = & $P2S --repo $ProjectRoot takeover --work-key $workKey --agent claude --reason 'Owner agreed to transfer this work' | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Takeover failed.' }
$ownerToken = $taken.ownerToken
Remove-Variable taken
```

## Documentation routing

`context` gives bounded human text (at most **8 KiB**, not JSON), compact Git facts, up to 20 active records, and `READ ALWAYS` instruction paths. It does not duplicate full instruction documents. `--work-key` selects detailed work context; paths filter relevant claims.

`docs-route` deterministically uses the target configuration, change type, and path globs. JSON keys are `readAlways`, `readNow`, `updateAfter`, `verificationProfile`, and `rationale`. Read at most three conditional documents in `readNow`; it can be empty. `updateAfter` contains configured update conditions, not an automatic edit list. `--intent` contributes rationale, not a full Markdown scan. Follow project rules for unrelated documentation drift.

Built-in profiles are `read-only`, `targeted-change`, `contract-change`, and `repository-policy`. Their default `requiredCommands` lists are empty; no route match selects `read-only`. Project owners must establish meaningful routing and verification requirements. Passing a default profile alone does not prove the task correct.

## Update and rollback

Use a reviewed newer release of the **coordinator repository**, keeping the same installation roots. Its package version must be strictly greater than the installed version; same-version reinstall and lower versions are rejected. There is no supported downgrade or manual rollback command.

```powershell
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\install.ps1 -Scope CurrentUser -Update -PythonLauncher 'py' -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot
& $P2S version
& $P2S --repo $ProjectRoot doctor --setup
```

Update validates existing ownership and hashes before staging runtime, launcher, skills, plugin, and metadata. Automatic rollback restores swapped components after failure. Successful update or successful rollback removes transaction backups; only failed rollback retains backups and prints their location. Preserve that exact error and retained transaction for maintainer recovery.

**Old experimental manifest constraint:** older installs with nested directories may have manifests produced by a file-only hash. Current hashes include files and directory entries, so update or uninstall can fail closed as **“Owned content was modified”** even if files look unchanged. Preserve the failed installation, user data, and exact error. Before a maintainer-approved reinstall, back up and assess every modified component and any user data it contains; reinstall only after that assessment. If immediate work is necessary, use a separate Windows profile or machine and ask a maintainer to establish ownership and recovery. Do not edit manifests or owner markers, delete components, forge hashes, or attempt force/bypass recovery.

## Detach versus uninstall

Detach applies to `$ProjectRoot`; it removes only P2S-managed `AGENTS.md`/`CLAUDE.md` marker blocks and keeps `.agent-coordination` records. Review its plan first:

```powershell
$detachPlan = & $P2S --repo $ProjectRoot detach | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Detach planning failed.' }
$detachPlan | ConvertTo-Json -Depth 20
```

After approval:

```powershell
& $P2S --repo $ProjectRoot detach --apply $detachPlan.planId
```

Uninstall removes the current-user tool installation. It does not detach projects, search for projects, or delete their records. If both are wanted, detach while the launcher is still available, then uninstall from the coordinator repository:

```powershell
Set-Location -LiteralPath $CoordinatorRoot
& .\scripts\uninstall.ps1 -Scope CurrentUser -InstallRoot $InstallRoot -ClaudeSkillsRoot $ClaudeSkillsRoot -CodexPluginRoot $CodexPluginRoot
```

These are all public uninstall parameters. The complete manifest and every owned component are validated before deletion; only listed components/metadata are removed, and unrelated paths remain. Deletion is not atomic. Preserve partial-removal or metadata-restoration errors and seek maintainer assistance. A missing manifest or repeated uninstall is refused rather than guessing what to delete. The old hash constraint in Update and rollback also applies here.

## Legacy migration

`legacy-active` blocks new P2S claims/handoffs. Adoption enters `transition`, where new Work-Keys use P2S and existing legacy keys must not be duplicated into a second workflow. `p2s-active` is the state selected by new setup. Do not run new setup on an adopted project as an activation shortcut.

Migration is separate from setup. It reads `AGENT_WORK_LOG.md` and `AGENT_WORK_LEDGER.md`, classifies Work-Keys, checks recorded commits against Git, and plans terminal archive candidates under `.agent-coordination/archive/legacy/`. Active or ambiguous candidates require review; migration does not automatically convert them into active P2S work or switch configuration to `p2s-active`.

```powershell
$migrationPlan = & $P2S --repo $ProjectRoot migrate-legacy | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Migration planning failed.' }
$migrationPlan | ConvertTo-Json -Depth 20
```

After reviewing classifications, `requiresUserReview`, sources, Git facts, and planned mutations, apply only the approved plan:

```powershell
& $P2S --repo $ProjectRoot migrate-legacy --apply $migrationPlan.planId
& $P2S --repo $ProjectRoot doctor
```

Source files remain intact. Source, target, or observed Git drift invalidates the plan. Duplicate legacy/P2S Work-Keys fail as conflicts; they are not auto-merged. Preserve evidence and resolve ownership with the project owner before proceeding.

## Worktree limitation

Claims and runtime indexes are local to one checkout and are not shared across Git worktrees. A worktree isolates working files; it does not create a cross-worktree claim registry. Each checkout needs its own setup and diagnostics. Coordinate branches and integration explicitly; local context cannot tell you whether a path is claimed elsewhere. Within one checkout, claims do not prevent another process from writing files.

## Troubleshooting

Start with the installed launcher and explicit target root:

```powershell
& $P2S version
& $P2S --repo $ProjectRoot doctor
& $P2S --repo $ProjectRoot doctor --json
& $P2S --repo $ProjectRoot doctor --setup --json
```

| Symptom | Action |
| --- | --- |
| Launcher not found | Recreate `$P2S` from the actual install root. PATH was not modified. |
| Python unavailable / metadata mismatch | Check the recorded interpreter remains installed and TEMP/Python paths use drive letters. Preserve the error; do not edit installed metadata. |
| Not a Git repository / missing HEAD | Check `$ProjectRoot`; initialize and create an initial commit only for a genuinely new project. |
| Plan-id no longer matches | Generate and review a fresh plan. |
| Foreign/modified install, invalid marker, missing manifest | Preserve installation and exact error; ask a maintainer to establish ownership/recovery. See the old hash constraint; use a separate profile/machine if urgent. |
| Installation rollback failed | Preserve the printed retained transaction path for maintainer recovery. |
| Uninstall fails during deletion | Some components may already be gone. Preserve remaining metadata and error; do not manually delete or bypass validation. |
| Claim overlap / stale claim | Review Work-Key, owner, scope, and expiry; explicitly coordinate release or reasoned takeover. Never expose the token. |
| Active index full | It is limited to 20 records; finish or explicitly release appropriate work rather than deleting state files. |
| Snapshot drift / missing evidence | Independently review changes and use partial/reopen as appropriate. Do not claim terminal success with stale evidence. |
| Required memory update failed | Use partial with `failed` and a next lifecycle; retain the handoff. |
| Invalid config or markers | Review a `setup --mode repair` plan and unresolved items; never hand-edit managed markers to defeat validation. |
| Legacy duplicate / archive or ledger inconsistency | Preserve records and diagnostics; ask the project owner or maintainer to resolve history. |

Check `$LASTEXITCODE` after CLI calls. Success is 0; conflicts are generally 1 and configuration/usage errors 2. Doctor reports issues without repairing them. CLI failures write human error text to stderr; do not parse it as successful JSON.

## CLI reference

All rows use the installed invocation `& $P2S --repo $ProjectRoot COMMAND`. Global `--repo` precedes the command and defaults to the current directory when omitted. `-h`/`--help` works globally and on every command. The table is option notation, not a PowerShell script; brackets mean optional and slashes separate choices. Every `--path` below is repeatable.

| Command | Options |
| --- | --- |
| `setup` | `--mode new/adopt/repair` (required), `[--apply PLAN_ID]` |
| `context` | `[--path PATH]`, `[--work-key KEY]` |
| `claim` | `--work-key KEY --agent codex/claude --path PATH --summary TEXT` |
| `renew` | `--work-key KEY --token $ownerToken` |
| `release` | `--work-key KEY --token $ownerToken` |
| `takeover` | `--work-key KEY --agent codex/claude --reason TEXT` |
| `docs-route` | `--change-type TYPE --intent TEXT`, `[--path PATH]` |
| `handoff` | `--work-key KEY --report FILE`, `[--token $ownerToken]`, `[--keep-claim]` |
| `consume` | `--work-key KEY` |
| `finalize` | `--work-key KEY --verification RESULT --memory-disposition DISPOSITION --evidence-file FILE`, `[--next-lifecycle active/blocked]` |
| `reopen` | `--work-key KEY --reason TEXT` |
| `doctor` | `[--setup]`, `[--json]` |
| `migrate-legacy` | `[--apply PLAN_ID]` |
| `detach` | `[--apply PLAN_ID]` |
| `version` | No command-specific options |

`TYPE`: `ui`, `architecture`, `domain-logic`, `data-contract`, `security-rule`, `documentation`, `bug-fix`. `RESULT`: `complete`, `accepted-no-change`, `superseded`, `partial`. `DISPOSITION`: `updated`, `not-required`, `failed`.

`context` emits human text ≤8 KiB. `doctor` and `doctor --setup` emit human text by default and JSON with `--json`. `version` emits a plain version. All other successful structured commands emit JSON, including plan/apply commands. **Claim and takeover JSON contain the sensitive owner token.**

```powershell
& $P2S --help
& $P2S --repo $ProjectRoot finalize --help
```

## Development and tests

These commands operate in the **coordinator repository**, not `$ProjectRoot`, and use a development environment rather than the installed launcher:

```powershell
Set-Location -LiteralPath $CoordinatorRoot
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -e '.[test]'
& .\.venv\Scripts\python.exe -m p2s_coord --help
& .\.venv\Scripts\python.exe -m pytest
```

Use Windows with PowerShell 7 and Git for the full suite; installer/launcher tests exercise Windows behavior and isolated temporary install roots. Coverage includes plans/drift, claims, report/evidence validation, snapshots, routing, migration, finalization/reopen, ownership hashes, update rollback, uninstall preservation, and launcher arguments. A focused documentation-contract check can run existing CLI tests:

```powershell
& .\.venv\Scripts\python.exe -m pytest tests/test_cli.py
```

See the [design specification](docs/specs/2026-08-31-p2s-agent-coordination-design.md) and [hardening plan, Task 6](docs/plans/2026-09-06-p2s-agent-coordinator-hardening.md). Current help, public PowerShell parameters, implementation, and tests define shipped behavior where older design wording differs. Keep both language guides synchronized when these contracts change.
