# P2S Agent Coordination Design Specification

> Status: Revised draft for final user review
> Date: 2026-08-31
> Revision: 2026-08-31 final design review incorporated
> Product name: P2S Agent Coordinator
> Plugin ID: `p2s-agent-coordination`

## 1. Purpose

P2S Agent Coordinator is a local-first coordination plugin for a user who runs Codex and Claude Code against the same repository. It reduces repeated context loading, makes concurrent work visible before edits, and preserves evidence-based handoff without treating an agent report or memory as the implementation truth.

The plugin is distributed from one Git-tracked source repository. It installs thin, role-appropriate entry skills for Codex and Claude Code, while both tools call the same local coordination command.

## 2. Goals

1. Start ordinary work from a compact Active Index rather than a full historical log.
2. Let an agent reserve a material edit scope before changing files and detect overlaps.
3. Keep durable handoff evidence grouped by stable `Work-Key`.
4. Let Claude Code revalidate a Codex handoff before it is finalized and before Claude-only memory is updated.
5. Route an agent to compact always-read operating instructions plus only child documents relevant to the requested change; update documentation only when the code change affects it.
6. Preserve current files, Git state, and executed tests as the highest evidence source.
7. Install safely into both new projects and existing projects such as `math_play` without overwriting existing instructions, skills, logs, or memory.

## 3. Non-goals

- No network service, database, daemon, cloud storage, or background polling in version 1.
- No automatic code edits, documentation rewrites, commits, pushes, deployments, or deletion of legacy records.
- No claim that a file reservation is an operating-system security boundary.
- No direct write to Claude Code memory by Codex or by the shared command.
- No migration of existing handoff files without a user-reviewed dry-run.
- No replacement of Git worktrees when true edit isolation is required.
- No semantic scan or automatic classification of the full Markdown corpus.
- No claim or message synchronization between separate Git worktrees in version 1.

## 4. Design principles

### 4.1 Evidence over narration

`git status`, the current checkout, current `HEAD`, diff contents, and test output decide implementation facts. Handoff files, ledgers, and Claude memory are recovery aids and must be rechecked.

### 4.2 Small index, deep lookup on demand

The only coordination state read at the beginning of a normal task is a capped Active Index. Project `rootInstructionPaths` remain required compact operating maps, but the CLI prints only their paths and never duplicates their contents. A detailed handoff is read only for its matching `Work-Key`; archived records are not startup input.

### 4.3 Advisory coordination, explicit isolation

Claims prevent accidental overlap by surfacing it before edits. They cannot stop an agent that bypasses the tool and edits a file directly. Separate worktrees remain the escalation path for meaningful parallel code changes.

### 4.4 Project rules remain project-owned

The plugin never copies a project's architecture, game, UI, or documentation rules into its own skills. It records only where the project exposes its rule entrypoint and documentation index.

### 4.5 Idempotent setup

Repeated setup updates only named marker blocks and coordination-owned state. It never deletes an existing `AGENTS.md`, `CLAUDE.md`, `.claude` directory, or project-specific handoff data. When old and P2S rules conflict, an approved marker states transition precedence for new Work-Keys.

## 5. Components

```text
P2S-Agent-Coordinator source repository
  ├─ Codex plugin metadata and Codex skill entrypoints
  ├─ Claude-compatible skill templates
  ├─ one standard-library Python coordination CLI
  ├─ PowerShell install wrapper for Windows
  └─ tests and fixtures

Target project
  ├─ existing AGENTS.md / CLAUDE.md      unchanged except marker block
  ├─ .agent-coordination/                plugin-managed project state
  └─ existing logs, ledgers, and memory  preserved as legacy/project data
```

### 5.1 Shared command

`p2s-coord` is the only component that writes coordination state. It uses Python standard library only and runs locally. `context` outputs human-readable text capped at 8 KiB. State-changing commands and structured-query commands use JSON by default for stable agent consumption. `doctor` defaults to human-readable text and offers `--json` for structured output. `version` reports the runtime package version only; `doctor --setup` reports runtime, plugin, skills, and config-schema compatibility.

### 5.2 Skills

| Skill | Primary role | Writes |
|---|---|---|
| `p2s-coordination-setup` | user-requested project initialization/adoption | setup-owned config and marker blocks after confirmation |
| `p2s-coordination-start` | Codex or Claude starts a scoped task | claim/runtime state for substantial edits |
| `p2s-coordination-docs-route` | select relevant docs and post-change update candidates | none; optionally a handoff candidate |
| `p2s-coordination-handoff` | implementer reports a completed or paused scope | one Work-Key handoff record |
| `p2s-coordination-consume` | Claude Code revalidates and finalizes | ledger/archive/runtime; Claude memory through Claude-only workflow |
| `p2s-coordination-doctor` | diagnose stale or inconsistent coordination state | none unless explicit repair command |

Skills are short instructions. State validation, atomic writes, and formatting belong in `p2s-coord`, not duplicated across skill files.

### 5.3 Installation, update, and removal model

The `P2S-Agent-Coordinator` Git repository is the distribution source of truth. The installer places a versioned local runtime and thin launcher under `%USERPROFILE%\\.p2s-agent-coordinator` by default, registers a personal Codex plugin based on `.codex-plugin/plugin.json`, and installs user-scoped `p2s-coordination-*` skills for Claude Code. A target project receives only `.agent-coordination` state and markers, never tool binaries or a machine-specific absolute install path.

An update installs the new version alongside the old one and atomically switches a `current` pointer. If update fails, the previous version remains usable. Removal may delete installed P2S runtime, plugin, skills, and explicitly approved markers only. It never automatically deletes project handoffs, ledgers, archives, or legacy logs. `p2s-coord version` reports the runtime package version; `doctor --setup` reports runtime, plugin, skills, and config-schema compatibility.

## 6. Target-project layout

```text
.agent-coordination/
  config.json                 # tracked; setup result, instructions, routing, verification, transition policy
  ledger.md                   # tracked; one compact final row per Work-Key
  runtime/                    # ignored; live same-worktree coordination data
    active.json               # bounded Active Index
    claims/                   # one JSON file per claimed normalized path
    locks/                    # short-lived mutation locks
  handoffs/                   # tracked pending Work-Key records
    <work-key>.md
  archive/                    # tracked finalized detail records, grouped by year-month
```

`runtime/` is ignored because it represents live local state. `handoffs/`, `archive/`, and `ledger.md` are durable project history. Claim coordination is scoped to one checkout. A separate worktree has independent runtime and cannot see another worktree's claims; Git source isolation and later merge handle that boundary. Version 1 provides no reservation or messaging synchronization between worktrees.

### 6.1 `config.json` contract

The configuration contains:

```json
{
  "schemaVersion": 1,
  "coordinationVersion": "1.0.0",
  "rootInstructionPaths": ["CLAUDE.md"],
  "documentRoutes": [],
  "verificationProfiles": {},
  "claimPolicy": {
    "requiredWhenFileCountAtLeast": 2,
    "requiredChangeTypes": ["domain-logic", "data-contract", "security-rule"],
    "requiredWhenEstimatedMinutesAtLeast": 30,
    "defaultTtlMinutes": 120
  },
  "memoryPolicy": "durable-decisions-only",
  "legacy": {"state": "legacy-active"},
  "outputBudget": {
    "contextBytes": 8192,
    "activeRecordLimit": 20,
    "activeSummaryCharacters": 120,
    "conditionalDocumentLimit": 3
  }
}
```

All project paths are repository-relative. Tracked configuration never stores a user-specific absolute install path. Values discovered by setup are candidates until the user confirms them in the adopt plan.

## 7. State model

### 7.1 Separate lifecycle from verification

A Work-Key never mixes progress state and verification result in one field.

```text
Lifecycle:
active → handoff-pending → archived
   ↘ paused
   ↘ blocked

Verification:
unverified → partial → complete
                      ↘ accepted-no-change
                      ↘ superseded
```

- `active`: an agent is working.
- `paused`: work stopped temporarily with a reason and expiry.
- `blocked`: an external condition or user decision is required.
- `handoff-pending`: the implementer requests independent Claude verification.
- `archived`: every required item met its terminal condition and is removed from normal startup lookup.
- `unverified`: no independent Claude verification exists.
- `partial`: only some items verified, or project facts changed after handoff.
- `complete`: every required item is verified against current project facts.
- `accepted-no-change`: the user selected current behavior and the canonical source records that decision.
- `superseded`: a newer decision replaced it and identifies the replacement Work-Key or Entry-ID.

`reopened` is an event, not a persistent state. New evidence or regression moves an archived Work-Key back to `active` with `unverified` or `partial` and appends the reason to history.

### 7.2 Sub-items

Every substantive handoff has at least one numbered item. Each item has an ID, summary, scope, verification result, evidence, and remaining risk. Partial completion of a multi-item Work-Key never closes the whole Work-Key. Archival requires every required item to be `complete`, `accepted-no-change`, or `superseded`.

### 7.3 Active Index record

Each active record contains only:

```json
{
  "workKey": "choice-count-adaptive-expansion",
  "lifecycleState": "active",
  "verificationResult": "unverified",
  "owner": "codex",
  "scope": ["lib/pages/example.dart", "test/example_test.dart"],
  "baseHead": "0123456789abcdef",
  "claimedAt": "2026-08-31T10:00:00Z",
  "expiresAt": "2026-08-31T12:00:00Z",
  "summary": "Adapt choice-count policy",
  "itemCounts": {"total": 2, "terminal": 0}
}
```

The index contains at most 20 records and each summary at most 120 characters. It excludes full test logs, diffs, memory text, and completed history. A 21st active task is rejected without silent eviction; the user selects an item to pause, resolve, or archive.

### 7.4 Claim record and threshold

A claim is one file per normalized repository-relative path. It contains `workKey`, `owner`, random owner token, `baseHead`, creation/expiry time, and path. A claim is valid only while its matching Active Index record remains active or paused.

By default, a claim is required for any of: two or more code/test files; a shared contract, game/domain logic, or data/security rule; or an estimated duration of at least 30 minutes. Small read-only investigation, documentation typos, and one-file local, readily reversible edits may skip it. A project may make this stricter through `claimPolicy`.

Paths reject `..` outside repository root, normalize slashes, and compare case-insensitively on Windows. A directory claim overlaps all descendants. Rename or move claims both old and new paths.

## 8. Command contract

### 8.1 `setup`

```text
p2s-coord setup --mode new|adopt|repair
p2s-coord setup --mode new|adopt|repair --apply <plan-id>
```

Behavior:

1. Setup without an apply flag is always read-only plan mode.
2. Confirm target is a Git repository or report that Git initialization is required; never initialize it automatically.
3. Detect `AGENTS.md`, `CLAUDE.md`, README files, existing handoff logs, documentation indexes, and documented verification commands.
4. Print planned files, marker locations, routing candidates, verification profiles, and legacy transition state.
5. Give the plan a `plan-id` containing target-file hashes.
6. Write layout, `.gitignore` entries, and markers only when the user applies that reviewed `plan-id`.
7. Abort if target hashes changed since planning and require a new plan.
8. Mark uncertain entrypoint candidates as unresolved instead of writing a guess.
9. Never delete or transform legacy handoffs during setup.
10. Run `doctor --setup` after apply and report every created or modified path.

`adopt` is required when an existing project has any agent rules, handoff files, or durable memory workflow. `math_play` must use `adopt`.

### 8.2 `context`

```text
p2s-coord context [--path <repo-path>] [--work-key <key>]
```

Reads current `HEAD`, concise Git status, at most 20 Active Index records, and `rootInstructionPaths` from config. `READ ALWAYS` includes those compact instruction paths but never duplicates their contents; `CLAUDE.md` is one for `math_play`. With a path, it shows only overlapping claims. It opens detailed handoff only for an explicit Work-Key. Output is human-readable text capped at 8 KiB.

### 8.3 `claim`, `renew`, `release`, and `takeover`

```text
p2s-coord claim --work-key <key> --agent codex|claude --path <repo-path> [--path <repo-path> ...] --summary <text>
p2s-coord renew --work-key <key> --token <owner-token>
p2s-coord release --work-key <key> --token <owner-token>
p2s-coord takeover --work-key <key> --agent codex|claude --reason <text>
```

`claim` rejects an overlapping live claim held by another Work-Key. Claim files are created exclusively, and index updates occur under a short lock. A claim never silently replaces another claim. Expiry causes `doctor` to report `stale`; it does not erase the claim. `takeover` requires an explicit reason and leaves the prior owner in history.

Only agents in the same checkout share claims. Git supplies strong isolation across worktrees; the CLI never guesses that an invisible worktree claim exists.

### 8.4 `docs-route`

```text
p2s-coord docs-route --change-type ui|architecture|domain-logic|data-contract|security-rule|documentation|bug-fix --intent <text> [--path <repo-path> ...]
```

The command reads only `config.json` and applies a confirmed routing map deterministically. The skill/agent classifies natural-language intent into a change type; the CLI matches change type and path globs to `rootInstructionPaths` plus one to three conditional child documents. `--intent` is retained for a human-reviewable rationale and handoff audit, not as permission to scan the full Markdown corpus.

```text
READ ALWAYS: 1 root instruction path
READ NOW: 1-3 conditional paths
UPDATE AFTER: 1 path, only when public pattern changes
EVIDENCE: repository policy required only if documentation changes
```

Each route has change type, optional path globs, read paths, priority, update condition, and verification profile. Setup discovers candidate indexes, but only user-confirmed rules from the adopt plan are written. The agent remains responsible for a truthful change type. The command neither copies nor edits documentation.

For `math_play`, setup will point this route to its existing `CLAUDE.md` change table and `development_guidelines/developer_guidelines_index.md`; it will not duplicate the long guide catalog.

### 8.5 `handoff`

```text
p2s-coord handoff --work-key <key> --report <report.json> [--token <owner-token>] [--keep-claim]
```

The report contains lifecycle, behavior summary, numbered sub-items, actual test commands and exit codes, remaining risks, documentation impact, and `memoryCandidate`. The CLI validates schema, atomically updates `handoffs/<work-key>.md`, and captures:

- `baseHead` and `handoffHead`;
- changed paths and staged/unstaged/untracked classification;
- SHA-256 for each changed file;
- claim scope and handoff time;
- prior Entry lineage.

It stores neither full diff nor complete test logs. A claimed normal `handoff-pending` requires the matching `--token` and releases the claim after recording the handoff. A small task started without a claim may hand off without a token. Blocked or paused work retains its claim only with explicit `--keep-claim`. If Git facts or file hashes change after release, consume requires `partial` or reopen.

### 8.6 `consume` and `finalize`

Only the Claude Code skill calls these after independent verification:

```text
p2s-coord consume --work-key <key>
p2s-coord finalize --work-key <key> --verification complete|partial|accepted-no-change|superseded --memory-disposition updated|not-required|failed --evidence-file <evidence.json> [--next-lifecycle active|blocked]
p2s-coord reopen --work-key <key> --reason <text>
```

`consume` is read-only and shows only the selected Work-Key lineage, the difference between handoff snapshot and current Git/file hashes, sub-items, and applicable verification profile. It cannot assert success or open unrelated Work-Keys or archives.

The Claude skill independently verifies current source, `HEAD` inclusion, and required tests, then decides memory policy. Under `durable-decisions-only`, memory is required only for architecture decisions, data/security contracts, durable user choices, repeated project rules, or persistent significant risks. Small bug fixes, typos, local refactors, and facts already represented by code/tests/docs use `not-required`.

`finalize` validates evidence schema, every required sub-item's terminal condition, snapshot consistency, and memory disposition. Required memory with `failed` blocks completion. Only a successful terminal result writes one ledger row and archives detail. `partial` requires `--next-lifecycle`, keeps handoff, and returns lifecycle to `active` or `blocked`. `reopen` appends an event and reason without deleting history.

The shared CLI cannot technically know whether a human or Claude executed it. This restriction is a workflow contract reinforced by separate skill exposure and audit history, not an OS security boundary.

### 8.7 `doctor`

```text
p2s-coord doctor [--setup] [--json]
```

`doctor` defaults to human-readable text; `--json` selects stable structured output for agent consumption. `doctor --setup` includes runtime, plugin, skills, and config-schema compatibility.

Read-only checks:

- malformed JSON or Markdown frontmatter;
- Active Index record without matching handoff/claim state;
- live claim with expired timestamp;
- claim whose `baseHead` is no longer an ancestor of current `HEAD`;
- overlapping claim files;
- claims overlapping after Windows case, slash, and ancestor/descendant normalization;
- terminal handoff not present in ledger;
- handoff snapshot inconsistent with current file hashes;
- runtime directory accidentally tracked by Git;
- duplicated or malformed marker blocks;
- configured documentation entrypoint missing;
- one Work-Key present in both legacy and P2S stores;
- incompatible runtime, plugin, skill, or config-schema versions;
- configured root-instruction or context output budget exceeded.

Exit status is `0` clean, `1` inconsistency found, `2` invalid setup or invocation.

### 8.8 Installation lifecycle and project detach

```powershell
./install.ps1 -Scope CurrentUser
./install.ps1 -Scope CurrentUser -Update
p2s-coord version
p2s-coord detach
p2s-coord detach --apply <plan-id>
./uninstall.ps1 -Scope CurrentUser
```

Install and update default to current-user scope. Any PATH change appears as a separate plan item and requires approval. `detach` is read-only by default and removes P2S markers from the selected project only with an approved plan-id; it preserves `.agent-coordination` records. Global uninstall removes runtime, Codex plugin, and Claude skills but never searches for and mutates projects.

### 8.9 User documentation and language policy

The repository provides two user guides describing the same product behavior. `README.md` is the default English guide and links to `README.ko.md` near the top. `README.ko.md` is a complete Korean guide rather than a summary and links back to the English guide.

Both guides cover supported versions and pre-install checks; installation, PATH setup, and validation; new and adopt setup with plan-id application; the complete daily collaboration workflow; claim and owner-token safety; updates and recovery; detach versus uninstall; legacy transition and record preservation; troubleshooting; and a compact CLI reference, with commands users can run directly.

Examples must be verified against the implemented CLI and scripts. The guides do not promise options or recovery behavior that has not been implemented. Install, update, or uninstall changes update both language guides in the same change.

## 9. Agent workflows

### 9.1 Small read-only investigation

```text
Agent → context
      → read code and only routed documents
      → report result
```

No claim, handoff, ledger update, or document evidence verification is required unless the result becomes a durable coordination decision.

### 9.2 Substantive implementation

```text
Agent → context --path                 # check rootInstructionPaths
      → docs-route --intent --path for documented behavior
      → claim when claimPolicy requires it
      → edit and run focused tests
      → handoff with itemized report
Claude → consume one Work-Key
       → independently verify Git/file hashes/tests
       → choose memoryDisposition and update required memory
       → finalize only when terminal conditions pass
```

### 9.3 Unrelated documentation drift discovered during work

The agent does not silently expand the work. It records a `document-drift` candidate in the current handoff, including path and observed mismatch. The candidate becomes a separate Work-Key unless it affects safety, data contract, or the current task's correctness.

### 9.4 Strong isolation

If a second agent needs to modify overlapping code before the first handoff, `claim` reports overlap. The agents either negotiate one owner, serialize work, or use distinct Git worktrees. The plugin never tries to auto-merge concurrent source edits.

## 10. Documentation routing policy

Documentation routing is a mandatory consideration, not a mandatory documentation edit.

| Change type | Read | Update condition |
|---|---|---|
| bug-fix preserving existing contract | relevant local code/test; project rule only if needed | no update by default |
| UI change | relevant UI guide and component rule | update only if shared UI pattern changes |
| domain/game logic | domain guide and current call path | update if contract, progression, or generation behavior changes |
| architecture/service ownership | architecture guide | always evaluate architecture document impact |
| data/security contract | data/rules guide and deployment contract | update required when contract changes |
| documentation task | evidence protocol and targeted current-state docs | evidence verification required |

The routing map is project configuration. It can reference an existing project index rather than duplicate every guide path.

### 10.1 Risk-based verification profiles

Each documentation route selects one verification profile.

- `read-only`: investigation without file writes; no test command by default.
- `targeted-change`: unit, widget, or static checks directly covering changed paths.
- `contract-change`: impact tests and documentation checks for shared API, game/domain, data, or security contracts.
- `repository-policy`: project policy verifier for documentation completion, archive, or deletion.

A profile contains user-confirmed required commands, allowed skip reasons, and documentation-evidence requirements. Setup only proposes commands it discovers. Finalize rejects `complete` when evidence lacks a required command, exit code, or execution time, or when it failed. A command that cannot run because of environment leaves a reason and risk and results in `partial` or `blocked`.

## 11. Setup and adoption safety

### 11.1 Marker format

```markdown
<!-- P2S_AGENT_COORDINATION:START -->
- P2S state: legacy-active | transition | p2s-active
- root instructions and context entry command
- canonical store and precedence for new Work-Keys
- Codex handoff / Claude consume-finalize roles
<!-- P2S_AGENT_COORDINATION:END -->
```

Setup may only replace content inside these exact markers. If a target instruction file lacks markers, the plan previews location and precedence; only an approved plan-id may write it.

### 11.2 Legacy transition states

Adoption distinguishes preserving legacy data from running legacy and P2S startup/write rules simultaneously.

- `legacy-active`: only the legacy system is canonical. P2S may plan and diagnose but writes no new handoff.
- `transition`: existing pending Work-Keys finish in legacy or migrate explicitly; every new Work-Key uses P2S only.
- `p2s-active`: P2S is canonical for new work; legacy log and ledger are read-only history or migration input.

For new Work-Keys, the transition marker explicitly supersedes legacy requirements to read full `AGENT_WORK_LOG/LEDGER` and append to `AGENT_WORK_LOG`. One Work-Key must never be written to both stores. `context` and `doctor` report a duplicate as conflict and never auto-merge it.

`math_play` begins adoption in `transition`. It reaches `p2s-active` only after all legacy pending entries are closed or classified by approved migration and the user approves activation.

### 11.3 Legacy migration

Migration is not part of normal setup.

```text
p2s-coord migrate-legacy
p2s-coord migrate-legacy --apply <plan-id>
```

The command without apply groups legacy entries by Work-Key, compares them with current Git, labels each active candidate, terminal archive candidate, ambiguous, or ignored, and produces a read-only plan-id. `--apply <plan-id>` is allowed only while target hashes still match. It never deletes source legacy files in version 1.

## 12. Error handling and recovery

| Situation | Required behavior |
|---|---|
| target is not Git repository | setup reports prerequisite; does not initialize Git unless user separately requests it |
| target files changed after an approved setup plan | reject plan-id and generate a new read-only plan |
| another live claim overlaps | reject claim; print existing Work-Key, owner, paths, and expiry |
| claim is stale | doctor reports it; only explicit takeover/release changes it |
| Active Index already has 20 records | reject new claim without evicting an existing item |
| process exits mid-write | write temp file then atomic rename; doctor detects incomplete artifacts |
| Git or file hashes changed after handoff | consume reports mismatch and requires `partial` or reopen |
| configured document path missing | docs-route reports configuration error; does not guess replacement |
| same Work-Key exists in legacy and P2S | doctor reports transition conflict and never auto-merges or deletes |
| Claude memory update fails | finalize cannot be `complete` when memory is required; preserve handoff |
| installed version and config schema conflict | block writes and direct user to version/repair; keep read-only diagnosis available |

## 13. Security and privacy

- State files must not contain credentials, personal data, complete test logs, or chat transcripts.
- Handoffs contain paths, commit IDs, file hashes, concise test outcomes, behavior summaries, and risks only.
- The plugin sends no data to external services.
- Setup requests confirmation before writing target-project instructions or `.gitignore`.
- The project owner remains responsible for tool permissions and filesystem access.

## 14. Acceptance criteria

### 14.1 Setup

- setup without an apply flag changes no files and reports discovery, plan, and plan-id.
- `setup --mode new --apply <plan-id>` writes only when planned targets are unchanged.
- `setup --mode adopt` preserves existing `AGENTS.md`, `CLAUDE.md`, handoffs, ledgers, and `.claude` content.
- running setup twice leaves one marker block and does not duplicate `.gitignore` entries.
- `math_play` starts in `transition` and forbids duplicate new Work-Keys.

### 14.2 Coordination state

- `context` reads no archive, always lists `rootInstructionPaths`, and prints at most 20 active records within 8 KiB (8,192 bytes).
- in one checkout, a second Work-Key cannot claim a live path that overlaps after case, slash, and ancestor normalization.
- cross-worktree claims are not shared, and output/documentation states this limitation.
- release requires the matching owner token.
- stale claims remain visible until explicit release or takeover.
- interrupted index update leaves recoverable state detectable by doctor.
- a 21st active item never silently evicts an existing one.

### 14.3 Handoff and finalization

- handoff captures HEAD, change classification, and per-file SHA-256 even when supplied narrative is inaccurate.
- numbered sub-items prevent partial completion from becoming whole-Work-Key completion.
- consume reads only selected Work-Key chain, not all historical handoffs.
- consume refuses to infer completion when current files differ from handoff snapshot.
- terminal finalize requires all sub-items, verification profile, and memory disposition before writing one ledger row and archiving detail.
- `partial` or failed verification leaves the handoff active or blocked.
- `partial` finalize cannot run without `--next-lifecycle`.

### 14.4 Documentation routing

- `docs-route` uses intent/path and confirmed routes to select root instructions plus at most one to three child documents.
- `docs-route` neither scans the full Markdown corpus nor edits documents.
- a bug-fix route does not require documentation update by default.
- a data/security route identifies required document impact.
- unrelated drift becomes a candidate, not an automatic unrelated edit.

### 14.5 Installation lifecycle

- `version` reports the runtime package version only; `doctor --setup` reports runtime, Codex plugin, Claude skills, and config-schema compatibility.
- a failed update leaves the previous version executable.
- removal deletes P2S-owned installation and approved markers only, preserving project and legacy records.
- detach is read-only by default and removes no marker without an approved plan-id.
- tracked config contains no user-specific absolute install path.

### 14.6 Token and output budget

- context is at most 8 KiB (8,192 bytes), Active Index at most 20 records, and summary at most 120 characters.
- docs-route selects at most three conditional documents and prints no document body.
- ordinary startup never reads full legacy log/ledger, archive, or unrelated memory.
- consume reads only the selected Work-Key.
- only explicit doctor or migration diagnosis may produce long output.

## 15. Test strategy

### 15.1 Unit tests

- config schema and repository-relative paths;
- Windows case, slash, `..`, and directory ancestry;
- claim/create/renew/release/takeover and owner token;
- Active Index 20-record and summary limits;
- state transitions, sub-item terminal conditions, and memory disposition;
- file-hash snapshots and atomic temporary-file rename;
- idempotent marker and `.gitignore` updates;
- owned-path and plan-id validation for install/update/detach/uninstall;
- docs-route priority and three-document limit.

### 15.2 Integration tests

- only one of two simultaneous overlapping claims succeeds;
- doctor detects interrupted state mutation;
- file change after handoff causes consume to require partial;
- finalize/archive rejects partial sub-items;
- required memory with failed disposition rejects complete;
- duplicate legacy/P2S Work-Key causes doctor failure;
- changed target after setup plan rejects plan-id;
- failed update preserves old runtime.

### 15.3 Fixtures and end-to-end

- new setup in a minimal Git repository;
- adopt in a repository with existing AGENTS/CLAUDE/handoff;
- transition using a fixture that mirrors `math_play`;
- output budgets: context 8 KiB (8,192 bytes), active 20, summary 120, docs three;
- file-access assertion that ordinary context/consume does not open archive, full legacy logs, or unrelated memory;
- Windows PowerShell install → setup plan → apply → claim → handoff → consume → finalize → update → uninstall.

Only after fixtures pass may the tool run a read-only adopt plan against real `math_play`. No project file changes before user approval of that plan.

## 16. Delivery phases

1. Repository/plugin/install-runtime skeleton with version/update/uninstall.
2. Safe setup planning, plan-id apply, and marker idempotence.
3. Coordination state: context, claim, release, doctor.
4. Itemized handoff, snapshot, consume/finalize, ledger/archive.
5. Documentation routing, verification profiles, memory disposition.
6. Legacy transition/migration and `math_play` adopt fixture.
7. Windows end-to-end and real `math_play` read-only adopt plan.

Each phase must pass independently before the next. Real project files change only after the user reviews `setup --mode adopt` output and explicitly applies its plan-id.

## 17. Explicit deferred decisions

- Whether a future release adds a Git hook for advisory claim warnings.
- Whether claims gain optional TTL renewal reminders.
- Whether cross-worktree messaging is needed; version 1 only coordinates the same working directory.
- Whether real-time notifications or an external coordination service are needed.
- Whether documentation indexes gain semantic auto-analysis; version 1 uses only user-confirmed routes.
