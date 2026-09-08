# Hardening Completion Runbook

> **For agentic workers:** Use one writer for this runbook; reviewers are read-only. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the remaining P2S hardening documentation and verification without losing ownership or test evidence.

**Architecture:** The existing `feature/p2s-hardening` worktree is the only writable workspace. Every phase produces a commit or a preserved verification artifact before the next phase begins. Reviewers inspect committed diffs only.

**Tech Stack:** Python 3.14 test runner, PowerShell 7 parser, Git, Markdown.

---

### Task 1: Close the bilingual documentation review

**Files:**
- Modify: `README.ko.md`

- [ ] Verify the Korean guide contains executable setup, handoff report/evidence, partial finalization, owner-token, detach/uninstall, routing, and legacy safety guidance.
- [ ] Run `git diff --check HEAD^ HEAD` and compare the 17 `##` headings in `README.md` and `README.ko.md`.
- [ ] Obtain one read-only specification review and one read-only quality review of the committed documentation.

### Task 2: Produce durable verification evidence

**Files:**
- Create (Git-ignored temporary evidence): `.p2s-final-pytest-result.log`

- [ ] Run `python -m pytest -W error` with stdout/stderr redirected to `.p2s-final-pytest-result.log` and append `P2S_EXIT_CODE=<code>` without deleting the file.
- [ ] Separately read the final 60 lines and confirm the exit marker before making any pass claim.
- [ ] Run `python -m compileall -q src tests`, `pytest tests/test_plugin_skills.py -v`, the PowerShell parser loop for the three scripts, and `git diff --check`; preserve each result in the final status document.

### Task 3: Publish completion evidence

**Files:**
- Modify: `docs/plans/IMPLEMENTATION_STATUS.md`

- [ ] Record the hardening plan path, commit range, fresh test count/time, E2E evidence, parser/plugin checks, and the pre-release old-manifest fail-closed limitation.
- [ ] Remove stale claims that the next task is Task 13 and identify the hardening branch/worktree accurately.
- [ ] Commit the status update, run `git status --short --branch`, then request one final read-only review of the complete hardening range.
