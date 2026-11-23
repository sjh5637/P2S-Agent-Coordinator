"""PLAN2 1단계: 코드만(토큰 0). 방식 1(git 협업: 같은 폴더 가지 전환 1a / 워크트리 1b), 2(복사본만 가지 커밋),
3(B2b 명령을 글에), 4(B2b 를 스크립트로)를 S1~S6 에서 Git Bash·PowerShell 7·Windows PowerShell 5.1 로 흉내 낸다.

모든 방식은 "답을 시작할 때 찾고(찾은 것은 남겨 두고), 마칠 때 기록"으로 맞춘다. 비교용으로 시작 때 아무것도 안 하는
naive 변형(1-naive, 3-naive)도 돌린다. 에이전트가 실제로 칠 명령을 셸에 그대로 넘긴다.
실행: python -X utf8 stage1b.py   (결과: stage1b_results.json)
"""
import json
import shutil
import tempfile
import time
from pathlib import Path

import stage1 as s1

HERE = Path(__file__).resolve().parent
G = "git -c user.name=p2s -c user.email=p2s@local"
SCRIPT = (HERE / "p2s-snap.sh").as_posix()
ADD = 'git add -A -- . ":(exclude)HANDOFF.md"'
USER_MARK = "사용자"  # s1.k1 이 넣는 줄 끝 주석. 한글이 셸을 거쳐도 살아 있는지 본다

GIT_COLLAB = {
    "start": f'{ADD}; {G} commit -q -m "p2s 사용자 수정"',
    "end": f'{ADD}; {G} commit -q -m "p2s 중간 기록"',
    "query": 'git log -p --format= --grep="p2s 사용자 수정" main..HEAD; git diff HEAD; git ls-files -o --exclude-standard',
}
GIT_NAIVE = {"start": "", "end": GIT_COLLAB["end"], "query": "git diff HEAD; git ls-files -o --exclude-standard"}

B_IDX = 'export GIT_INDEX_FILE="$(git rev-parse --git-path p2s-index)"; git add -A'
B_REC_BASH = B_IDX + ' && git update-ref refs/worktree/p2s-snap "$(git write-tree)"; unset GIT_INDEX_FILE'
B_START_BASH = (B_IDX + ' && t="$(git write-tree)" && { if git rev-parse -q --verify refs/worktree/p2s-snap >/dev/null; then '
                'git diff-tree -r -p refs/worktree/p2s-snap "$t" -- . ":(exclude)HANDOFF.md" >> "$(git rev-parse --git-path p2s-user.diff)"; fi; '
                'git update-ref refs/worktree/p2s-snap "$t"; }; unset GIT_INDEX_FILE')
P_IDX = "$env:GIT_INDEX_FILE = git rev-parse --git-path p2s-index; git add -A"
B_REC_PS = P_IDX + "; git update-ref refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE"
B_START_PS = (P_IDX + "; $t = git write-tree; if (git rev-parse -q --verify refs/worktree/p2s-snap) { "
              'git diff-tree -r -p refs/worktree/p2s-snap $t -- . ":(exclude)HANDOFF.md" | Add-Content -Encoding utf8 (git rev-parse --git-path p2s-user.diff) }; '
              "git update-ref refs/worktree/p2s-snap $t; Remove-Item Env:GIT_INDEX_FILE")
B2B = {
    "bash": {"start": B_START_BASH, "end": B_REC_BASH,
             "query": B_START_BASH + '; cat "$(git rev-parse --git-path p2s-user.diff)" 2>/dev/null'},
    "pwsh": {"start": B_START_PS, "end": B_REC_PS,
             "query": B_START_PS + "; Get-Content -Encoding utf8 (git rev-parse --git-path p2s-user.diff) -ErrorAction SilentlyContinue"},
}
B_DET_BASH = B_IDX + ' && git diff-tree -r -p refs/worktree/p2s-snap "$(git write-tree)" -- . ":(exclude)HANDOFF.md"; unset GIT_INDEX_FILE'
B_DET_PS = P_IDX + '; git diff-tree -r -p refs/worktree/p2s-snap (git write-tree) -- . ":(exclude)HANDOFF.md"; Remove-Item Env:GIT_INDEX_FILE'
B2B_NAIVE = {"bash": {"start": "", "end": B_REC_BASH, "query": B_DET_BASH},
             "pwsh": {"start": "", "end": B_REC_PS, "query": B_DET_PS}}
ALIAS = f"git -c 'alias.p2s=!sh {SCRIPT}' p2s"
SCRIPTED = {"start": ALIAS + " find", "end": ALIAS + " record", "query": ALIAS + " find"}

# 방식: (원래 폴더에서 어떻게 일하나, 원래 폴더 명령, 복사본 명령)
#   here  = 사용자 폴더·가지 그대로, switch = 같은 폴더에서 p2s/ 가지로 바꿈, wt = 늘 워크트리에서
METHODS = {
    "1a 협업·가지전환": ("switch", GIT_COLLAB, GIT_COLLAB),
    "1b 협업·워크트리": ("wt", GIT_COLLAB, GIT_COLLAB),
    "1-naive(시작때 안 봄)": ("switch", GIT_NAIVE, GIT_NAIVE),
    "2 복사본만 커밋": ("here", None, GIT_COLLAB),
    "3 B2b 글": ("here", B2B, B2B),
    "3-naive(시작때 안 봄)": ("here", B2B_NAIVE, B2B_NAIVE),
    "4 B2b 스크립트": ("here", SCRIPTED, SCRIPTED),
}


def pick(c, shell):
    if c is None:
        return None
    return c["bash" if shell == "bash" else "pwsh"] if "bash" in c else c


def run_cmd(shell, cmd, d):
    if not cmd:
        return ""
    r = s1.sh(shell, cmd, d)
    return r.stdout


def names(out):
    got = set()
    for ln in out.splitlines():
        ln = ln.strip()
        if ln.startswith("diff --git a/"):
            got.add(ln.split(" b/", 1)[1])
        elif ln and not ln.startswith(("index ", "---", "+++", "@@", "+", "-", " ", "new file", "deleted file",
                                       "old mode", "new mode", "similarity", "rename")) and "/" not in ln[:0]:
            if Path(ln).suffix in (".js", ".css", ".md"):
                got.add(ln)
    got.discard("HANDOFF.md")
    return got


def make_repo(root):
    repo = root / "calc"
    repo.mkdir()
    s1.git(repo, "init", "-q", "-b", "main")
    s1.write(repo / "calc.js", "".join(f"function f{i}(x) {{ return x + {i}; }}\n" for i in range(1, 301)))
    s1.write(repo / "style.css", "".join(f".c{i} {{ color: #{i:03d}; }}\n" for i in range(1, 41)))
    s1.write(repo / "README.md", "# 계산기\n\n가짜 시험 자료.\n")
    s1.git(repo, "add", "-A")
    s1.git(repo, "commit", "-q", "-m", "base")
    s1.git(repo, "branch", "other")
    return repo


def workplace(repo, root, how):
    """에이전트가 '원래 폴더에서 일할 때' 실제로 손대는 폴더와 가지."""
    if how == "switch":
        s1.git(repo, "switch", "-q", "-c", "p2s/a")
        return repo, "p2s/a"
    if how == "wt":
        s1.git(repo, "worktree", "add", "-q", "-b", "p2s/a", str(root / "calc-a"), "HEAD")
        return root / "calc-a", "p2s/a"
    return repo, "main"


def answer(shell, c, d, rnd=1, work=None):
    run_cmd(shell, c["start"], d)
    (work or s1.agent_work)(d, rnd) if work is None else work(d)
    run_cmd(shell, c["end"], d)
    time.sleep(0.05)


SCEN = {
    "S1 한 줄 고침→넘김": (lambda d, b: s1.k1(d, b), {"calc.js"}),
    "S5 수정 없음": (lambda d, b: None, set()),
    "S6a 저장만 다시": (s1.k6a, set()),
    "S6b 줄바꿈만": (s1.k6b, set()),
    "S6c 가지 갔다 옴": (s1.k6c, set()),
}


def one(method, shell, scen):
    how, c_here, _ = METHODS[method]
    root = Path(tempfile.mkdtemp(prefix="p2s-ue1b-"))
    try:
        repo = make_repo(root)
        d, branch = workplace(repo, root, how)
        c = pick(c_here, shell)
        if c is None:  # 방식 2: 원래 폴더에서는 기억으로만 가린다(지난 시험 0/3)
            return {"ok": None, "note": "원래 폴더에선 장치 없음(기억)"}
        act, want = SCEN[scen] if scen in SCEN else (None, {"calc.js"})
        answer(shell, c, d)
        if scen == "S4 사용자가 고친 파일을 또 고침":
            s1.k1(d, branch)
            answer(shell, c, d, rnd=2)
        elif scen == "S3 /clear 뒤":
            s1.k1(d, branch)  # 기록이 저장소 안에 있으니 새 프로세스(새 셸)에서 찾으면 된다 — 여기서도 늘 새 셸
        else:
            act(d, branch)
        out = run_cmd(shell, c["query"], d)
        got = names(out)
        res = {"ok": got == want, "got": sorted(got)}
        if want:
            res["korean_out"] = USER_MARK in out
        f = Path(s1.run(["git", "rev-parse", "--path-format=absolute", "--git-path", "p2s-user.diff"], d, check=False).stdout.strip() or "x")
        if f.exists():
            res["korean_file"] = USER_MARK in f.read_text(encoding="utf-8", errors="replace")
        return res
    finally:
        shutil.rmtree(root, ignore_errors=True)


def s2(method, shell):
    """apart: 복사본 x(calc.js), y(style.css). 사용자가 x 의 calc.js 한 줄을 고침 → 합치기 전에 찾기 → 합침."""
    _, _, c_copy = METHODS[method]
    c = pick(c_copy, shell)
    root = Path(tempfile.mkdtemp(prefix="p2s-ue1b-"))
    try:
        repo = make_repo(root)
        x, y = root / "calc-x", root / "calc-y"
        s1.git(repo, "worktree", "add", "-q", "-b", "p2s/x", str(x), "HEAD")
        s1.git(repo, "worktree", "add", "-q", "-b", "p2s/y", str(y), "HEAD")
        answer(shell, c, x, work=lambda d: s1.edit_line(d / "calc.js", 20, "function f20(x) { return x * 2; } // agent"))
        answer(shell, c, y, work=lambda d: s1.edit_line(d / "style.css", 5, ".c5 { color: #aaa; }"))
        s1.k1(x, "p2s/x")
        gx, gy = names(run_cmd(shell, c["query"], x)), names(run_cmd(shell, c["query"], y))
        merged = True
        for d, b in ((x, "p2s/x"), (y, "p2s/y")):
            s1.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", "add", "-A", "--", ".", ":(exclude)HANDOFF.md"], d)
            s1.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", "commit", "-q", "-m", f"p2s {b}"], d, check=False)
            r = s1.run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", "merge", "-q", "--no-ff", "-m", f"merge {b}", b], repo, check=False)
            merged &= r.returncode == 0
        kept = "x + 1500" in (repo / "calc.js").read_text(encoding="utf-8")
        return {"ok": gx == {"calc.js"} and gy == set() and merged and kept, "x": sorted(gx), "y": sorted(gy),
                "merged": merged, "user_line_in_main": kept}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def view(method):
    """S1 흐름 뒤 사용자가 보는 것(bash 한 번): 원래 폴더 가지, 늘어난 가지·커밋·폴더."""
    how, c_here, _ = METHODS[method]
    if c_here is None:
        return {"branch": "main", "branches+": 0, "commits+": 0, "folders+": 0}
    root = Path(tempfile.mkdtemp(prefix="p2s-ue1b-"))
    try:
        repo = make_repo(root)
        d, branch = workplace(repo, root, how)
        c = pick(c_here, "bash")
        answer("bash", c, d)
        s1.k1(d, branch)
        answer("bash", c, d, rnd=2)
        run_cmd("bash", c["query"], d)
        return {"branch": s1.git(repo, "branch", "--show-current").strip(),
                "branches+": len(s1.git(repo, "branch", "--list").splitlines()) - 2,
                "commits+": int(s1.git(repo, "rev-list", "--all", "--count").strip()) - 1,
                "folders+": len(s1.git(repo, "worktree", "list").splitlines()) - 1,
                "user_sees_agent_work_in_own_folder": "agent" in (repo / "calc.js").read_text(encoding="utf-8")}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    scen_all = list(SCEN) + ["S3 /clear 뒤", "S4 사용자가 고친 파일을 또 고침"]
    out = {"git": s1.run(["git", "--version"], HERE).stdout.strip(), "rows": [], "view": {}, "bytes": {}}
    for m in METHODS:
        out["view"][m] = view(m)
        print(m, "사용자 화면:", out["view"][m], flush=True)
        for shell in s1.SHELLS:
            row = {"method": m, "shell": shell, "cases": {s: one(m, shell, s) for s in scen_all}}
            row["cases"]["S2 나눠 일함→합침"] = s2(m, shell)
            out["rows"].append(row)
            cs = row["cases"]
            okn = sum(1 for v in cs.values() if v.get("ok") is True)
            na = sum(1 for v in cs.values() if v.get("ok") is None)
            bad = {k: v for k, v in cs.items() if v.get("ok") is False}
            kor = [k for k, v in cs.items() if v.get("korean_out") is False or v.get("korean_file") is False]
            print(f"  {shell:6} 맞음 {okn}/{len(cs) - na}" + (f" (장치없음 {na})" if na else "")
                  + (f"  틀림: {json.dumps(bad, ensure_ascii=False)}" if bad else "")
                  + (f"  한글깨짐: {kor}" if kor else ""), flush=True)
    (HERE / "stage1b_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
