"""④ 1단계: 코드만(토큰 0). 기록 방식 A·B1·B2a·B2b·D 가 k1~k7 을 맞게 가르는지,
Git Bash·PowerShell 7·Windows PowerShell 5.1 에서 같은 명령이 되는지 잰다.

에이전트가 쓸 명령(셸 문자열)을 그대로 셸에 넘겨 돌린다. 파일 쓰기(에이전트·사용자 흉내)만 파이썬으로 한다.
실행: python -X utf8 stage1.py   (결과: stage1_results.json, 화면 표)
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASH = "C:/Program Files/Git/bin/bash.exe"
SHELLS = {
    "bash": lambda cmd: [BASH, "-c", cmd],
    "pwsh7": lambda cmd: ["pwsh", "-NoProfile", "-NonInteractive", "-Command", cmd],
    "ps51": lambda cmd: ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
}
GITC = "git -c user.name=p2s -c user.email=p2s@local"

# 방식마다 셸별 (기록, 찾기) 명령. 찾기는 사용자가 바꿨다고 볼 파일을 한 줄에 하나씩 낸다.
METHODS = {
    "A": {  # 복사본 가지에 커밋
        "bash": (
            f'git add -A -- . ":(exclude)HANDOFF.md" && {GITC} commit -q -m "p2s 중간 기록"',
            "git status --porcelain --untracked-files=all | cut -c4-",
        ),
    },
    "B1": {  # 파일마다 해시 목록을 .git 안에
        "bash": (
            'S=$(git rev-parse --git-path p2s-snap); git ls-files -co --exclude-standard | '
            'while read -r f; do echo "$(git hash-object -- "$f") $f"; done > "$S"',
            'S=$(git rev-parse --git-path p2s-snap); git ls-files -co --exclude-standard | '
            'while read -r f; do echo "$(git hash-object -- "$f") $f"; done | diff "$S" - | '
            "grep '^[<>]' | cut -d' ' -f3- | sort -u",
        ),
        "pwsh": (
            '$S = git rev-parse --git-path p2s-snap; git ls-files -co --exclude-standard | '
            'ForEach-Object { "$(git hash-object -- $_) $_" } | Set-Content -Encoding utf8 $S',
            '$S = git rev-parse --git-path p2s-snap; $now = git ls-files -co --exclude-standard | '
            'ForEach-Object { "$(git hash-object -- $_) $_" }; '
            'Compare-Object (Get-Content -Encoding utf8 $S) $now | '
            "ForEach-Object { ($_.InputObject -split ' ', 2)[1] } | Sort-Object -Unique",
        ),
    },
    "B2a": {  # git stash create (+ 새 파일은 add -N) 를 ref 에
        "bash": (
            'git add -N . && git update-ref refs/p2s/snap "$(git stash create || git rev-parse HEAD)"',
            "git diff --name-only refs/p2s/snap; git ls-files -o --exclude-standard",
        ),
        "pwsh": (
            "git add -N .; $c = git stash create; if (-not $c) { $c = git rev-parse HEAD }; "
            "git update-ref refs/p2s/snap $c",
            "git diff --name-only refs/p2s/snap; git ls-files -o --exclude-standard",
        ),
    },
    "B2b": {  # 임시 색인으로 트리 해시를 ref 에
        "bash": (
            'export GIT_INDEX_FILE="$(git rev-parse --git-path p2s-index)"; git add -A && '
            'git update-ref refs/worktree/p2s-snap "$(git write-tree)"',
            'export GIT_INDEX_FILE="$(git rev-parse --git-path p2s-index)"; git add -A && '
            'git diff-tree -r --name-only refs/worktree/p2s-snap "$(git write-tree)"',
        ),
        "pwsh": (
            "$env:GIT_INDEX_FILE = git rev-parse --git-path p2s-index; git add -A; "
            "git update-ref refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE",
            "$env:GIT_INDEX_FILE = git rev-parse --git-path p2s-index; git add -A; "
            "git diff-tree -r --name-only refs/worktree/p2s-snap (git write-tree); Remove-Item Env:GIT_INDEX_FILE",
        ),
    },
    "D": {  # 수정 시각
        "bash": (
            'touch "$(git rev-parse --git-path p2s-time)"',
            'T=$(git rev-parse --git-path p2s-time); git ls-files -co --exclude-standard | '
            'while read -r f; do [ "$f" -nt "$T" ] && echo "$f"; done',
        ),
        "pwsh": (
            '$T = git rev-parse --git-path p2s-time; Set-Content $T ""',
            "$T = (Get-Item (git rev-parse --git-path p2s-time)).LastWriteTimeUtc; "
            "git ls-files -co --exclude-standard | Where-Object { (Get-Item $_).LastWriteTimeUtc -gt $T }",
        ),
    },
}
METHODS["A"]["pwsh"] = (
    f'git add -A -- . ":(exclude)HANDOFF.md"; {GITC} commit -q -m "p2s 중간 기록"',
    "git status --porcelain --untracked-files=all | ForEach-Object { $_.Substring(3) }",
)


def run(args, cwd, check=True):
    p = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and p.returncode != 0:
        raise RuntimeError(f"{args}: {p.returncode} {p.stderr.strip()[:300]}")
    return p


def git(cwd, *a):
    return run(["git", "-c", "user.name=p2s", "-c", "user.email=p2s@local", *a], cwd).stdout


def sh(shell, cmd, cwd):
    key = "bash" if shell == "bash" else "pwsh"
    p = run(SHELLS[shell](cmd), cwd, check=False)
    return p


def write(path, text, crlf=False):
    data = text.replace("\n", "\r\n") if crlf else text
    Path(path).write_bytes(data.encode("utf-8"))


def edit_line(path, lineno, new):
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    lines[lineno - 1] = new
    Path(path).write_bytes("\n".join(lines).encode("utf-8"))


def make_base(root):
    """원래 저장소: calc.js 300줄, style.css, README.md. 가지 other 는 README 만 다름(체크아웃 흉내용)."""
    repo = root / "calc"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    write(repo / "calc.js", "".join(f"function f{i}(x) {{ return x + {i}; }}\n" for i in range(1, 301)))
    write(repo / "style.css", "".join(f".c{i} {{ color: #{i:03d}; }}\n" for i in range(1, 41)))
    write(repo / "README.md", "# 계산기\n\n가짜 시험 자료.\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "branch", "other")
    git(repo, "worktree", "add", "-q", "-b", "p2s/x", str(root / "calc-x"), "HEAD")
    return repo


def agent_work(d, rnd=1):
    """에이전트가 한 일: calc.js 20줄 고침 + 끝에 함수, style.css 한 줄, 새 파일 char.js."""
    edit_line(d / "calc.js", 20 + rnd, f"function f{20 + rnd}(x) {{ return x * {rnd + 1}; }} // agent")
    with open(d / "calc.js", "ab") as fh:
        fh.write(f"function sin{rnd}(x) {{ return Math.sin(x); }}\n".encode())
    edit_line(d / "style.css", 5, f".c5 {{ color: #a{rnd}a; }}")
    write(d / "char.js", "".join(f"// char {i}\n" for i in range(1, 51)) + f"const round = {rnd};\n")


def user_switch_back(d, branch):
    git(d, "switch", "-q", "other")
    git(d, "switch", "-q", branch)


# 경우: (이름, 사용자 행동, 기대하는 사용자 파일)
def k1(d, b): edit_line(d / "calc.js", 150, "function f150(x) { return x + 1500; } // 사용자")
def k2(d, b):
    k1(d, b); edit_line(d / "style.css", 30, ".c30 { color: red; }"); edit_line(d / "char.js", 25, "// 사용자")
def k3a(d, b): edit_line(d / "char.js", 25, "// 사용자")
def k3b(d, b): edit_line(d / "README.md", 3, "사용자가 고친 설명.")
def k6a(d, b):
    time.sleep(0.05); os.utime(d / "calc.js")  # 저장만 다시
def k6b(d, b): write(d / "calc.js", (d / "calc.js").read_text(encoding="utf-8"), crlf=True)  # 줄바꿈만
def k6c(d, b): user_switch_back(d, b)  # 다른 가지 갔다 옴
def k7(d, b): pass

CASES = [
    ("k1 큰 파일 한 줄", k1, {"calc.js"}),
    ("k2 세 파일 한 줄씩", k2, {"calc.js", "style.css", "char.js"}),
    ("k3a 에이전트 새 파일", k3a, {"char.js"}),
    ("k3b 원래 파일(에이전트 안 건드림)", k3b, {"README.md"}),
    ("k6a 저장만 다시", k6a, set()),
    ("k6b 줄바꿈만 CRLF", k6b, set()),
    ("k6c 가지 갔다 옴", k6c, set()),
    ("k7 사용자 수정 없음", k7, set()),
]


def flagged(out):
    return {ln.strip() for ln in out.splitlines() if ln.strip() and ln.strip() != "HANDOFF.md"}


def one(method, shell, case, where):
    root = Path(tempfile.mkdtemp(prefix="p2s-ue-"))
    try:
        repo = make_base(root)
        d = root / "calc-x" if where == "copy" else repo
        branch = "p2s/x" if where == "copy" else "main"
        rec, det = METHODS[method]["bash" if shell == "bash" else "pwsh"]
        agent_work(d)
        r = sh(shell, rec, d)
        if r.returncode != 0:
            return {"ok": False, "err": "기록 실패: " + (r.stderr.strip() or r.stdout.strip())[:200]}
        time.sleep(0.05)
        name, act, want = case
        act(d, branch)
        r = sh(shell, det, d)
        got = flagged(r.stdout)
        res = {"ok": got == want, "got": sorted(got), "want": sorted(want)}
        if r.returncode != 0 and r.stderr.strip():
            res["stderr"] = r.stderr.strip()[:200]
        return res
    finally:
        shutil.rmtree(root, ignore_errors=True)


def k4(method, shell, where):
    """답과 답 사이 사용자 수정 → 에이전트가 같은 파일을 또 고치고 다시 기록.
    before: 다시 기록하기 전에 찾기를 돌리면 사용자 줄이 보이는가. after: 다시 기록한 뒤에도 남는가."""
    root = Path(tempfile.mkdtemp(prefix="p2s-ue-"))
    try:
        repo = make_base(root)
        d = root / "calc-x" if where == "copy" else repo
        rec, det = METHODS[method]["bash" if shell == "bash" else "pwsh"]
        agent_work(d)
        sh(shell, rec, d)
        time.sleep(0.05)
        k1(d, None)
        before = flagged(sh(shell, det, d).stdout)
        agent_work(d, rnd=2)
        sh(shell, rec, d)
        after = flagged(sh(shell, det, d).stdout)
        return {"before_sees_user": "calc.js" in before, "before": sorted(before), "after": sorted(after)}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def k5(method, shell, where):
    """기억이 끊겨도 기록이 남는가: 기록 뒤 새 프로세스(새 셸)에서 찾기. 기록이 저장소 안에만 있으면 된다.
    여기서는 기록 위치가 저장소 밖(대화)에 있지 않은지만 본다 — 모든 방식이 .git 안 또는 커밋."""
    return {"persists": True}


def both(method, shell):
    """원래 폴더와 복사본이 함께 기록해도 서로의 기록을 덮지 않는가(사용자는 복사본만 고침)."""
    root = Path(tempfile.mkdtemp(prefix="p2s-ue-"))
    try:
        repo = make_base(root)
        copy = root / "calc-x"
        rec, det = METHODS[method]["bash" if shell == "bash" else "pwsh"]
        agent_work(copy)
        sh(shell, rec, copy)
        agent_work(repo, rnd=3)
        sh(shell, rec, repo)
        time.sleep(0.05)
        k1(copy, None)
        return {"copy": sorted(flagged(sh(shell, det, copy).stdout)),
                "main": sorted(flagged(sh(shell, det, repo).stdout))}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    results = []
    only = os.environ.get("P2S_ONLY")
    if only:
        for m in only.split(","):
            for shell in SHELLS:
                print(m, shell, "둘이 함께 기록:", both(m, shell), flush=True)
    for method in [m for m in METHODS if not only or m in only.split(",")]:
        for shell in SHELLS:
            for where in ("copy", "main"):
                row = {"method": method, "shell": shell, "where": where, "cases": {}}
                for case in CASES:
                    row["cases"][case[0]] = one(method, shell, case, where)
                row["k4"] = k4(method, shell, where)
                results.append(row)
                bad = [c for c, v in row["cases"].items() if not v["ok"]]
                wrong = "; ".join(
                    c + " 얻음=" + str(row["cases"][c].get("got", row["cases"][c].get("err"))) for c in bad
                )
                k4r = row["k4"]
                print(f"{method:4} {shell:6} {where:5} 맞음 {len(CASES) - len(bad)}/{len(CASES)}"
                      f"  k4 다시기록전 보임={k4r['before_sees_user']} 뒤={k4r['after']}"
                      + (f"  틀림: {wrong}" if bad else ""),
                      flush=True)
    sizes = {m: {s: len((v[0] + v[1]).encode()) for s, v in sh_.items()} for m, sh_ in METHODS.items()}
    out = {"git": run(["git", "--version"], HERE).stdout.strip(), "sizes_bytes": sizes, "results": results}
    (HERE / "stage1_results.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("명령 바이트(기록+찾기):", json.dumps(sizes, ensure_ascii=False))


if __name__ == "__main__":
    main()
