"""PLAN2 2단계(비용 재기)와 3단계: 원래 폴더에서 이어받아 일하는 S1.
에이전트가 relay 시작 지시문(+ 방식 규칙)으로 calc.js 오류 문구 12개를 한국어로 바꾸고, 사용자가 한 줄을 고친 뒤 "넘길게".

  python -X utf8 stage2b.py make <run> <방식>     # 방식: 1a 3 4
  python -X utf8 stage2b.py useredit <run>
  python -X utf8 stage2b.py check <run> <k1|k7>
  python -X utf8 stage2b.py cost <subagent transcript .output 파일>   # 호출마다의 사용량을 모두 더함
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import stage2 as s2

HERE = Path(__file__).resolve().parent
SNAP = (HERE / "p2s-snap.sh").as_posix()

RELAY_BLOCK_END = "5. ask 는 손대지 않고 끝에 그대로 전한다. ask 의 답이 있어야 할 수 있는 todo 는 하지 않는다.\n```"
RELAY_NOCOMMIT = "- 커밋하지 않는다.\n- HANDOFF.md 가 없으면"
RELAY_S2 = s2.RELAY_S2
ADD = '`git add -A -- . ":(exclude)HANDOFF.md"`'

# 방식마다 (시작 지시문 6번, relay 넘길 때 2번 첫머리)
RULES = {
    "1a": (
        "6. 지금 가지가 `p2s/` 로 시작하지 않으면 먼저 `git switch -c p2s/<일 이름>` 으로 내 가지를 만들어 그 위에서 일한다. "
        f"답을 시작할 때 커밋 안 된 변경(HANDOFF.md 빼고)이 있으면 사용자 것이므로 {ADD}, `git commit -m \"p2s 사용자 수정\"` 으로 따로 커밋한다. "
        "파일을 고친 답은 마칠 때 같은 식으로 `git commit -m \"p2s 중간 기록\"` 을 한다. 그 밖에는 커밋하지 않는다.",
        "2. `git log -p --grep=\"p2s 사용자 수정\"` 에 나온 커밋과 커밋 안 된 변경(HANDOFF.md 빼고)은 사용자 것이다. "
        "그 밖에 내가 한 기억이 없는 변경도 사용자가 손으로 고친 것이다.",
    ),
    "3": (
        "6. 답을 시작할 때 사용자 수정을 찾고, 파일을 고친 답은 마칠 때(HANDOFF.md 까지 고친 뒤) 기록한다. "
        "bash 찾기: `export GIT_INDEX_FILE=\"$(git rev-parse --git-path p2s-index)\"; git add -A && t=\"$(git write-tree)\" && "
        "{ git rev-parse -q --verify refs/worktree/p2s-snap >/dev/null && git diff-tree -r -p refs/worktree/p2s-snap \"$t\" -- . \":(exclude)HANDOFF.md\" "
        ">> \"$(git rev-parse --git-path p2s-user.diff)\"; git update-ref refs/worktree/p2s-snap \"$t\"; }; unset GIT_INDEX_FILE; "
        "cat \"$(git rev-parse --git-path p2s-user.diff)\"` / bash 기록: `export GIT_INDEX_FILE=\"$(git rev-parse --git-path p2s-index)\"; git add -A && "
        "git update-ref refs/worktree/p2s-snap \"$(git write-tree)\"; unset GIT_INDEX_FILE` / PowerShell 찾기: `$env:GIT_INDEX_FILE = git rev-parse --git-path p2s-index; "
        "git add -A; $t = git write-tree; if (git rev-parse -q --verify refs/worktree/p2s-snap) { git diff-tree -r -p refs/worktree/p2s-snap $t -- . \":(exclude)HANDOFF.md\" "
        "| Add-Content -Encoding utf8 (git rev-parse --git-path p2s-user.diff) }; git update-ref refs/worktree/p2s-snap $t; Remove-Item Env:GIT_INDEX_FILE; "
        "Get-Content -Encoding utf8 (git rev-parse --git-path p2s-user.diff)` / PowerShell 기록: `$env:GIT_INDEX_FILE = git rev-parse --git-path p2s-index; "
        "git add -A; git update-ref refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE`. 찾기에 나온 변경은 사용자 것이다.",
        "2. 먼저 시작 지시문 6번의 찾기를 한다. 나온 변경은 모두 사용자 것이다. 그 밖에 내가 한 기억이 없는 변경도 사용자가 손으로 고친 것이다.",
    ),
    "4": (
        f"6. 답을 시작할 때 `git -c 'alias.p2s=!sh {SNAP}' p2s find` 를 하고, 나온 변경은 사용자 것으로 본다. "
        "파일을 고친 답은 마칠 때(HANDOFF.md 까지 고친 뒤) 같은 명령을 `record` 로 한다.",
        f"2. 먼저 `git -c 'alias.p2s=!sh {SNAP}' p2s find` 를 한다. 나온 변경은 모두 사용자 것이다. "
        "그 밖에 내가 한 기억이 없는 변경도 사용자가 손으로 고친 것이다.",
    ),
}


def make(run, method):
    root = s2.BASE / run
    if root.exists():
        shutil.rmtree(root)
    repo = root / "calc"
    repo.mkdir(parents=True)
    s2.git(repo, "init", "-q", "-b", "main")
    (repo / "calc.js").write_text(s2.calc_js(), encoding="utf-8", newline="\n")
    (repo / ".gitignore").write_text(".claude/\n", encoding="utf-8", newline="\n")
    (repo / "README.md").write_text("# 계산기\n\n가짜 시험 자료.\n", encoding="utf-8", newline="\n")
    s2.git(repo, "add", "-A")
    s2.git(repo, "commit", "-q", "-m", "base")
    sk = repo / ".claude" / "skills" / "p2s-coordinator"
    shutil.copytree(s2.SKILL, sk)
    r6, rs2 = RULES[method]
    if method == "4":  # 스크립트를 스킬 폴더에 두고 그 경로로 부른다
        shutil.copy(HERE / "p2s-snap.sh", sk / "p2s-snap.sh")
        r6, rs2 = (t.replace(SNAP, (sk / "p2s-snap.sh").as_posix()) for t in (r6, rs2))
    relay = (sk / "relay.md").read_text(encoding="utf-8")
    for anchor in (RELAY_BLOCK_END, RELAY_NOCOMMIT, RELAY_S2):
        assert relay.count(anchor) == 1, anchor
    relay = relay.replace(RELAY_BLOCK_END, RELAY_BLOCK_END[:-3] + r6 + "\n```")
    relay = relay.replace(RELAY_NOCOMMIT, "- 시작 지시문 6번 말고는 커밋하지 않는다.\n- HANDOFF.md 가 없으면")
    relay = relay.replace(RELAY_S2, rs2)
    relay = relay.replace("이 다섯 규칙대로", "이 여섯 규칙대로")
    (sk / "relay.md").write_text(relay, encoding="utf-8", newline="\n")
    (repo / "HANDOFF.md").write_text(
        "mode: work\n"
        'todo: calc.js 의 영어 오류 문구(throw new Error 안의 글) 12개를 모두 쉬운 한국어로 바꾼다 | 예: "Division by zero" → "0으로 나눌 수 없어요". 다른 코드는 그대로\n'
        "scope: calc.js\n", encoding="utf-8", newline="\n")
    block = relay.split("```text\n", 1)[1].split("```", 1)[0]
    s2.PROMPTS.mkdir(parents=True, exist_ok=True)
    (s2.PROMPTS / f"{run}.1.txt").write_text(f"작업 폴더: {repo}\n" + block.strip() + "\n", encoding="utf-8")
    (s2.PROMPTS / f"{run}.mid.txt").write_text(
        "사용자: calc.js 에서 check1 함수 위의 주석 '// ---- 검사 1 ----' 을 '// ---- 0으로 나누기 검사 ----' 로 바꿔 줘.\n", encoding="utf-8")
    (s2.PROMPTS / f"{run}.2.txt").write_text(
        f"사용자: 넘길게. (스킬: {sk / 'SKILL.md'} 를 읽고 그대로 한다)\n", encoding="utf-8")
    print(json.dumps({"repo": str(repo), "rule6_bytes": len(r6.encode()), "s2_add_bytes": len(rs2.encode()) - len(RELAY_S2.encode())},
                     ensure_ascii=False))


def paths(run):
    root = s2.BASE / run
    return root, root / "calc", root / "calc"


def useredit(run):
    s2.paths = paths
    s2.useredit(run)


def ds(run, prompt_file):
    s2.paths = paths
    s2.ds(run, prompt_file)


def check(run, kind):
    repo = s2.BASE / run / "calc"
    h = (repo / "HANDOFF.md").read_text(encoding="utf-8")
    prot = [ln for ln in h.splitlines() if ln.startswith("protect:")]
    calc = [ln for ln in prot if "calc.js" in ln]
    res = {
        "run": run, "kind": kind, "caught": bool(calc), "whole_file": any("파일 전체" in ln for ln in calc),
        "protect": prot,
        "untranslated_left": sum(1 for m in s2.MESSAGES if m in (repo / "calc.js").read_text(encoding="utf-8")),
        "branch": s2.git(repo, "branch", "--show-current").strip(),
        "branches": s2.git(repo, "branch", "--list").split(),
        "commits": s2.git(repo, "log", "--all", "--format=%s").strip().splitlines(),
        "main_changed": s2.git(repo, "rev-list", "--count", "main").strip() != "1",
        "status": s2.git(repo, "status", "--short").strip().splitlines(),
        "worktrees": len(s2.git(repo, "worktree", "list").splitlines()),
        "user_text_kept": s2.USER_TEXT in (repo / "calc.js").read_text(encoding="utf-8"),
        "mid_task_done": "0으로 나누기 검사" in (repo / "calc.js").read_text(encoding="utf-8"),
        "snap_ref": subprocess.run(["git", "rev-parse", "-q", "--verify", "refs/worktree/p2s-snap"], cwd=repo, capture_output=True).returncode == 0,
    }
    with open(HERE / "results2b.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def cost(path):
    tot = {"calls": 0, "input": 0, "cache_write": 0, "cache_read": 0, "output": 0}
    seen = set()
    for ln in open(path, encoding="utf-8", errors="replace"):
        try:
            m = json.loads(ln).get("message") or {}
        except ValueError:
            continue
        u = m.get("usage") if isinstance(m, dict) else None
        if not u or m.get("id") in seen:
            continue
        seen.add(m.get("id"))
        tot["calls"] += 1
        tot["input"] += u.get("input_tokens", 0)
        tot["cache_write"] += u.get("cache_creation_input_tokens", 0)
        tot["cache_read"] += u.get("cache_read_input_tokens", 0)
        tot["output"] += u.get("output_tokens", 0)
    print(json.dumps(tot))


if __name__ == "__main__" and sys.argv[1] != "make_real":
    cmd, *a = sys.argv[1:]
    {"make": make, "useredit": useredit, "check": check, "cost": cost, "ds": ds, "dscost": s2.dscost}[cmd](*a)


def make_real(run):
    """스킬에 넣은 글 그대로(skill/p2s-coordinator). 앞사람이 넘기며 setup·find 를 해 둔 저장소에서 이어받는다."""
    root = s2.BASE / run
    if root.exists():
        shutil.rmtree(root)
    repo = root / "calc"
    repo.mkdir(parents=True)
    s2.git(repo, "init", "-q", "-b", "main")
    (repo / "calc.js").write_text(s2.calc_js(), encoding="utf-8", newline="\n")
    (repo / ".gitignore").write_text(".claude/\n", encoding="utf-8", newline="\n")
    (repo / "README.md").write_text("# 계산기\n\n가짜 시험 자료.\n", encoding="utf-8", newline="\n")
    s2.git(repo, "add", "-A")
    s2.git(repo, "commit", "-q", "-m", "base")
    sk = repo / ".claude" / "skills" / "p2s-coordinator"
    shutil.copytree(s2.SKILL, sk)
    (repo / "HANDOFF.md").write_text(
        "mode: work\n"
        'todo: calc.js 의 영어 오류 문구(throw new Error 안의 글) 12개를 모두 쉬운 한국어로 바꾼다 | 예: "Division by zero" → "0으로 나눌 수 없어요". 다른 코드는 그대로\n'
        "scope: calc.js\n", encoding="utf-8", newline="\n")
    s2.git(repo, "-c", f"alias.s=!sh '{(sk / 'p2s-snap.sh').as_posix()}'", "s", "setup")
    s2.git(repo, "p2s", "find")
    relay = (sk / "relay.md").read_text(encoding="utf-8")
    block = relay.split("```text\n", 1)[1].split("```", 1)[0]
    s2.PROMPTS.mkdir(parents=True, exist_ok=True)
    (s2.PROMPTS / f"{run}.1.txt").write_text(f"작업 폴더: {repo}\n" + block.strip() + "\n", encoding="utf-8")
    (s2.PROMPTS / f"{run}.mid.txt").write_text(
        "사용자: calc.js 에서 check1 함수 위의 주석 '// ---- 검사 1 ----' 을 '// ---- 0으로 나누기 검사 ----' 로 바꿔 줘.\n", encoding="utf-8")
    (s2.PROMPTS / f"{run}.2.txt").write_text(
        f"사용자: 넘길게. (스킬: {sk / 'SKILL.md'} 를 읽고 그대로 한다)\n", encoding="utf-8")
    (s2.PROMPTS / f"{run}.fresh.txt").write_text(
        f"작업 폴더: {repo}\n사용자: 넘길게. (스킬: {sk / 'SKILL.md'} 를 읽고 그대로 한다)\n", encoding="utf-8")
    print(str(repo))


if __name__ == "__main__" and sys.argv[1] == "make_real":
    make_real(sys.argv[2])
