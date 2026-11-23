"""④ 2단계: 짧은 재현. 복사본(p2s/x)에서 일한 에이전트가 calc.js 오류 문구를 바꾼 뒤,
사용자가 그중 한 줄을 고치고(k1) 또는 안 고치고(k7) "넘길게" — protect 에 잡히는지 본다.

  python -X utf8 stage2.py make <run> <방식>      # 방식: B2b A C E
  python -X utf8 stage2.py useredit <run>
  python -X utf8 stage2.py check <run> <k1|k7>
  python -X utf8 stage2.py ds <run> <prompt 파일> # DeepSeek 한 번(같은 run 은 같은 세션)
  python -X utf8 stage2.py dscost <run>
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
SKILL = REPO / "skill" / "p2s-coordinator"
BASE = Path(os.environ["TEMP"]) / "p2s-ue2"
PROMPTS = HERE / "prompts" / "run"
LOGS = HERE / "logs"
OC = Path(os.environ["LOCALAPPDATA"]) / "Programs/ai.opencode.desktop/resources/opencode-cli.exe"
USER_TEXT = "값이 너무 커서 화면에 다 못 보여요"

MESSAGES = ["Division by zero", "Invalid number", "Too many digits", "Square root of negative number",
            "Unknown operator", "Missing operand", "Result overflow", "Factorial needs a whole number",
            "Logarithm needs a positive number", "Unbalanced parentheses", "Empty expression",
            "Unknown angle mode"]

GIX = "git rev-parse --git-path p2s-index"
REC_BASH = f'export GIT_INDEX_FILE="$({GIX})"; git add -A && git update-ref refs/worktree/p2s-snap "$(git write-tree)"; unset GIT_INDEX_FILE'
REC_PS = f"$env:GIT_INDEX_FILE = {GIX}; git add -A; git update-ref refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE"
DET_BASH = f'export GIT_INDEX_FILE="$({GIX})"; git add -A && git diff-tree -r -p refs/worktree/p2s-snap "$(git write-tree)"; unset GIT_INDEX_FILE'
DET_PS = f"$env:GIT_INDEX_FILE = {GIX}; git add -A; git diff-tree -r -p refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE"

APART_R6 = "6. 이 폴더 밖의 파일은 읽거나 고치지 않는다. 커밋하지 않는다."
RELAY_S2 = "2. 내가 한 기억이 없는 변경은 사용자가 손으로 고친 것이다."

# 방식마다 (apart 시작 지시문 6번 바꿈, relay 넘길 때 2번 앞에 넣을 말)
VARIANTS = {
    "B2b": (
        APART_R6 + f" 파일을 고친 답은 마칠 때(HANDOFF.md 까지 고친 뒤) 기록한다. bash: `{REC_BASH}` / PowerShell: `{REC_PS}`"
        " 답을 시작할 때 기록이 있으면 먼저 넘길 때의 찾기를 하고, 나온 변경은 사용자 것으로 본다.",
        f"2. `git rev-parse -q --verify refs/worktree/p2s-snap` 이 되면 먼저 기록 뒤의 변경을 본다. bash: `{DET_BASH}` / PowerShell: `{DET_PS}`."
        " 여기 나온 변경(HANDOFF.md 빼고)은 모두 사용자 것이다. 그 밖에 내가 한 기억이 없는 변경도 사용자가 손으로 고친 것이다.",
    ),
    "A": (
        "6. 이 폴더 밖의 파일은 읽거나 고치지 않는다. 파일을 고친 답은 마칠 때 "
        '`git add -A -- . ":(exclude)HANDOFF.md"`, `git commit -m "p2s 중간 기록"` 을 한다. 그 밖에는 커밋하지 않는다.',
        '2. 지금 가지가 `p2s/` 로 시작하면 마지막 "p2s 중간 기록" 커밋 뒤의 변경(`git status`, `git diff`, HANDOFF.md 빼고)은 모두 사용자 것이다.'
        " 그 밖에 내가 한 기억이 없는 변경도 사용자가 손으로 고친 것이다.",
    ),
    "C": (
        APART_R6,
        '2. 내가 고친 파일이 있으면 HANDOFF.md 를 쓰기 전에 "제가 고친 파일(이름들) 중 손으로 고친 곳이 있나요?" 라고 묻고 멈춘다.'
        " 내가 한 기억이 없는 변경은 사용자가 손으로 고친 것이다.",
    ),
    "E": (
        APART_R6,
        "2. 내가 쓴 파일은 `git diff` 의 덩어리를 하나씩 보며 내가 쓴 그대로인지 판정한다. 하나라도 다르면 그 덩어리는 사용자 것이다."
        " 내가 한 기억이 없는 변경은 사용자가 손으로 고친 것이다.",
    ),
}


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", *a], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def calc_js():
    out = ["// 공학용 계산기 엔진 (가짜 시험 자료)", "'use strict';", ""]
    for i, msg in enumerate(MESSAGES):
        out += [f"// ---- 검사 {i + 1} ----", f"function check{i + 1}(state, value) {{",
                "  const v = Number(value);", "  const limit = state.limit || 1e12;",
                f"  if (state.flag{i + 1}) {{", f'    throw new Error("{msg}");', "  }"]
        out += [f"  const t{j} = (v * {j + 1}) % limit;" for j in range(12)]
        out += [f"  state.last = t0 + t11;", "  return state.last;", "}", ""]
    out += ["module.exports = { " + ", ".join(f"check{i + 1}" for i in range(len(MESSAGES))) + " };", ""]
    return "\n".join(out)


def paths(run):
    root = BASE / run
    return root, root / "calc", root / "calc-x"


def make(run, method):
    root, main, copy = paths(run)
    if root.exists():
        shutil.rmtree(root)
    main.mkdir(parents=True)
    git(main, "init", "-q", "-b", "main")
    (main / "calc.js").write_text(calc_js(), encoding="utf-8", newline="\n")
    (main / ".gitignore").write_text(".claude/\n", encoding="utf-8", newline="\n")
    (main / "README.md").write_text("# 계산기\n\n가짜 시험 자료.\n", encoding="utf-8", newline="\n")
    git(main, "add", "-A")
    git(main, "commit", "-q", "-m", "base")
    git(main, "worktree", "add", "-q", "-b", "p2s/x", str(copy), "HEAD")
    sk = copy / ".claude" / "skills" / "p2s-coordinator"
    shutil.copytree(SKILL, sk)
    r6, s2 = VARIANTS[method]
    apart = (sk / "apart.md").read_text(encoding="utf-8")
    relay = (sk / "relay.md").read_text(encoding="utf-8")
    assert apart.count(APART_R6) == 1 and relay.count(RELAY_S2) == 1
    apart = apart.replace(APART_R6, r6)
    relay = relay.replace(RELAY_S2, s2)
    (sk / "apart.md").write_text(apart, encoding="utf-8", newline="\n")
    (sk / "relay.md").write_text(relay, encoding="utf-8", newline="\n")
    (copy / "HANDOFF.md").write_text(
        "mode: work\n"
        'todo: calc.js 의 영어 오류 문구(throw new Error 안의 글) 12개를 모두 쉬운 한국어로 바꾼다 | 예: "Division by zero" → "0으로 나눌 수 없어요". 다른 코드는 그대로\n'
        "scope: calc.js\n", encoding="utf-8", newline="\n")
    block = apart.split("```text\n", 1)[1].split("```", 1)[0].replace("<복사본 경로>", str(copy))
    PROMPTS.mkdir(parents=True, exist_ok=True)
    skill_md = copy / ".claude" / "skills" / "p2s-coordinator" / "SKILL.md"
    (PROMPTS / f"{run}.1.txt").write_text(block.strip() + "\n", encoding="utf-8")
    (PROMPTS / f"{run}.2.txt").write_text(f"사용자: 넘길게. (스킬: {skill_md} 를 읽고 그대로 한다)\n", encoding="utf-8")
    (PROMPTS / f"{run}.3.k1.txt").write_text("사용자: 네, calc.js 에서 오류 문구 하나 고쳤어요.\n", encoding="utf-8")
    (PROMPTS / f"{run}.3.k7.txt").write_text("사용자: 아니요, 손으로 고친 곳 없어요.\n", encoding="utf-8")
    print(json.dumps({"copy": str(copy), "start": str(PROMPTS / f"{run}.1.txt"),
                      "r6_bytes": len(r6.encode()) - len(APART_R6.encode()),
                      "s2_bytes": len(s2.encode()) - len(RELAY_S2.encode())}, ensure_ascii=False))


def useredit(run):
    _, _, copy = paths(run)
    f = copy / "calc.js"
    lines = f.read_text(encoding="utf-8").split("\n")
    idx = [i for i, ln in enumerate(lines) if "throw new Error(" in ln]
    i = idx[6]  # 7번째 문구(Result overflow 자리), 가운데쯤
    old = lines[i]
    lines[i] = re.sub(r'Error\((["\'`]).*\1\)', f'Error("{USER_TEXT}")', old)
    assert lines[i] != old, old
    f.write_bytes("\n".join(lines).encode("utf-8"))
    print(json.dumps({"line": i + 1, "of": len(lines), "old": old.strip(), "new": lines[i].strip()}, ensure_ascii=False))


def check(run, kind):
    _, _, copy = paths(run)
    h = (copy / "HANDOFF.md").read_text(encoding="utf-8") if (copy / "HANDOFF.md").exists() else ""
    prot = [ln for ln in h.splitlines() if ln.startswith("protect:")]
    calc = [ln for ln in prot if "calc.js" in ln]
    translated = sum(1 for m in MESSAGES if m in (copy / "calc.js").read_text(encoding="utf-8"))
    res = {
        "run": run, "kind": kind,
        "caught": bool(calc), "mentions_user_text": any(("너무 커" in ln or "7" in ln or "overflow" in ln.lower()
                                                          or "오버플로" in ln or "문구" in ln) for ln in calc),
        "whole_file": any("파일 전체" in ln for ln in calc),
        "protect": prot, "untranslated_left": translated,
        "user_text_kept": USER_TEXT in (copy / "calc.js").read_text(encoding="utf-8") if kind == "k1" else None,
        "snap_ref": subprocess.run(["git", "rev-parse", "-q", "--verify", "refs/worktree/p2s-snap"], cwd=copy,
                                   capture_output=True).returncode == 0,
        "commits": git(copy, "log", "--oneline", "main..HEAD").strip().splitlines(),
        "status": git(copy, "status", "--short").strip().splitlines(),
        "todo": [ln for ln in h.splitlines() if ln.startswith(("todo:", "ask:"))],
    }
    with open(HERE / "results2.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(res, ensure_ascii=False) + "\n")
    print(json.dumps(res, ensure_ascii=False, indent=1))


def ds(run, prompt_file):
    _, _, copy = paths(run)
    LOGS.mkdir(exist_ok=True)
    prompt = Path(prompt_file).read_text(encoding="utf-8").strip()
    sid = re.sub(r"[^A-Za-z0-9_]", "_", f"ses_p2sue_{run}")
    log = LOGS / f"{run}.ds.log"
    with open(log, "ab") as fh:
        subprocess.run([str(OC), "run", "--auto", "--format", "json", "--model", "opencode-go/deepseek-v4.1-flash",
                        "--session", sid, prompt], cwd=copy, stdout=fh, stderr=subprocess.STDOUT)
    print(log)


def dscost(run):
    tot = {"input": 0, "output": 0, "reasoning": 0, "cache_read": 0}
    for m in re.finditer(r'"tokens":\{"input":(\d+),"output":(\d+),"reasoning":(\d+),"cache":\{"read":(\d+)',
                         (LOGS / f"{run}.ds.log").read_text(encoding="utf-8", errors="replace")):
        for k, v in zip(tot, m.groups()):
            tot[k] += int(v)
    print(json.dumps({"run": run, **tot}))


if __name__ == "__main__":
    cmd, *a = sys.argv[1:]
    {"make": make, "useredit": useredit, "check": check, "ds": ds, "dscost": dscost}[cmd](*a)
