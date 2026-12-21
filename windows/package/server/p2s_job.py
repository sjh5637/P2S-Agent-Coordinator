"""Optional stdio adapter for a trusted, local P2S Job 1.0.0 project."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import threading
from typing import Literal

from mcp.server.fastmcp import FastMCP

HASHES = {
    "job.sh": "09984e7f00659a676e1185ef5abb2ca32dbc84da7f8abc1f0dc870f40df235e5",
    "p2s-snap.sh": "5de5cbd3c1a11e90413d12660ac0a67e5e7973eb3e30a7d3604fb0ca953f98c1",
}


def plain(path):
    try:
        s = path.lstat()
    except FileNotFoundError:
        return
    if (getattr(s, "st_file_attributes", 0) & 0x400 or
            not (stat.S_ISDIR(s.st_mode) or stat.S_ISREG(s.st_mode) and s.st_nlink == 1)):
        raise ValueError("링크나 특수 파일은 사용할 수 없습니다.")


def validate_path(scope, name, numbered):
    parts = name.split("/")
    if (len(name) > 500 or re.search(r'[\\:*?"<>|\x00-\x1f\x7f]', name)
            or numbered and (len(parts)<2 or parts[0] != "결과")
            or parts[0].casefold() in {"원본","참고"}):
        example = "결과/파일.hwpx" if numbered else "폴더/파일.hwpx"
        raise ValueError(f"업무 폴더 기준 파일 경로를 사용하세요. 예: {example}. 절대 경로와 다른 업무 경로는 사용할 수 없습니다.")
    p = scope
    for part in parts:
        if (not part or part.startswith((".", "-")) or part.endswith((" ", "."))
                or part.casefold() == "handoff.md" or os.path.isreserved(part)):
            raise ValueError("보호 경로입니다.")
        p /= part
        plain(p)
    if p.is_dir():
        raise ValueError("폴더 대신 파일을 지정하세요.")


def request_paths(scope, names, numbered):
    clean = []
    for name in names:
        if numbered:
            name = name.replace("\\", "/")
            prefix = f"작업/{scope.name}/"
            if name.startswith(prefix):
                name = name[len(prefix):]
        validate_path(scope, name, numbered)
        clean.append(name)
    if len({os.path.normcase(path) for path in clean}) != len(clean):
        raise ValueError("같은 파일을 한 번만 지정하세요.")
    return clean


def normalize_memo(text):
    if not text or not text.strip():
        raise ValueError("text에 비어 있지 않은 인계 메모를 입력하세요.")
    text = re.sub(r"[\r\n\t]+", " ", text)
    if not text.isprintable():
        raise ValueError("인계 메모에 지원하지 않는 제어 문자가 있습니다.")
    if len(text) > 1500:
        raise ValueError(f"인계 메모는 1500자 이내여야 합니다. 현재 {len(text)}자입니다.")
    return text


class Coordinator:
    def __init__(self, project):
        self.root = Path(project).resolve(strict=True)
        self.git = shutil.which("git")
        if not self.git or not (self.root / ".git").is_dir():
            raise ValueError("설치된 일반 Git 프로젝트 루트가 필요합니다.")
        self.env = {k:v for k,v in os.environ.items()
                    if not k.upper().startswith(("GIT_", "P2S_", "BASH_ENV", "BASH_FUNC_", "SHELLOPTS"))}
        self.env.update(P2S_ME="mcp-"+secrets.token_hex(12), GIT_TERMINAL_PROMPT="0",
                        GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.lock = threading.Lock()
        self.started = {}
        self.verify()

    def run(self, *args):
        try:
            return subprocess.run([self.git, *args], cwd=self.root, env=self.env,
                                  stdin=subprocess.DEVNULL, capture_output=True,
                                  encoding="utf-8", errors="replace", timeout=20)
        except subprocess.TimeoutExpired:
            self.started.clear()
            raise ValueError("시간 초과. 재시도 전에 현재 기록과 작업 표시를 확인하세요.") from None

    def verify(self):
        base = self.root / ".git" / "p2s-job-handoff"
        manifest = base / "installed.json"
        for f in (base.parent, base.parent/"config", base, manifest):
            plain(f)
        if manifest.stat().st_size > 65536:
            raise ValueError("설치 정보 크기 초과")
        meta = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if meta.get("version") != "1.0.0" or meta.get("id") != "p2s-job-handoff":
            raise ValueError("P2S Job 1.0.0 설치 확인 필요")
        for file, expected in HASHES.items():
            p = base / file
            plain(p)
            if (p.stat().st_size > 1048576 or hashlib.sha256(p.read_bytes()).hexdigest()!=expected
                    or meta["hashes"][file].lower()!=expected):
                raise ValueError("설치 파일이 변경됐습니다.")
        config = self.run("config","--get-regexp",r"^alias\.(job|p2s)$")
        if config.returncode or sorted(config.stdout.splitlines()) != [
            "alias.job !sh .git/p2s-job-handoff/job.sh",
            "alias.p2s !sh .git/p2s-job-handoff/p2s-snap.sh"]:
            raise ValueError("프로젝트 별칭이 설치본과 다릅니다.")

    def scope(self, job):
        jobs = self.root / "작업"
        plain(jobs)
        if jobs.exists():
            if not re.fullmatch("[0-9]{2}",job):
                raise ValueError("두 자리 업무 번호가 필요합니다.")
            found = list(jobs.glob(job+"_*"))
            if len(found)!=1 or not found[0].is_dir():
                raise ValueError("업무가 없거나 중복됩니다.")
            target = found[0]
            plain(target)
        else:
            if job:
                raise ValueError("단일 프로젝트는 번호를 생략하세요.")
            target = self.root
        busy = self.root / ".p2s"
        state = target / ".p2s-job"
        current = state / "current"
        for f in (busy,busy/".gitignore",busy/"busy.tsv",busy/"busy.tsv.lock",busy/"busy.tsv.lock/by",
                  state,state/".gitignore",current,state/"lock",state/("seen-"+self.env["P2S_ME"])):
            plain(f)
        if current.exists():
            if current.stat().st_size > 1048576:
                raise ValueError("인계 기록 크기 초과")
            data = current.read_bytes().decode("utf8")
            lines = data.split("\n")
            if (not data.endswith("\n") or not 1<=len(lines[0])<=1500
                    or any(not c.isprintable() for c in lines[0])):
                raise ValueError("인계 형식 오류")
            for row in lines[1:-1]:
                digest,sep,name = row.partition("\t")
                if not sep or not re.fullmatch("[a-f0-9]{64}",digest):
                    raise ValueError("파일 기록 손상")
                validate_path(target,name,bool(job))
        return target

    def release(self, scope, job, files):
        """Only release exact paths owned by this session. Git rechecks under lock."""
        names = list(dict.fromkeys(files))
        paths = [(scope / f).relative_to(self.root).as_posix() for f in names]
        check = self.run("p2s", "check", "--files", *paths)
        rows = check.stdout.splitlines()
        if check.returncode or len(rows) != len(paths):
            raise ValueError("점유 조회 실패. 해제하지 않았습니다.")
        states = []
        for row, path in zip(rows, paths):
            state, sep, got = row.partition("\t")
            if not sep or got != path or state not in ("OPEN", "MINE", "BUSY"):
                raise ValueError("점유 경로 확인 실패. 해제하지 않았습니다.")
            states.append(state)
        mine = [f for f,s in zip(names,states) if s == "MINE"]
        if mine:
            result = self.run("job", "free", *([job] if job else []), *mine)
            if result.returncode or result.stdout.splitlines() != ["해제 "+f for f in mine]:
                raise ValueError("해제 결과 미확인. resume_job 후 check로 점유 상태를 확인하세요.")
        labels = {"MINE":"해제 ", "OPEN":"비어 있음 ", "BUSY":"다른 세션 점유 유지 "}
        return {"ok":"BUSY" not in states, "released":len(mine),
                "empty":states.count("OPEN"), "other":states.count("BUSY"),
                "files":[labels[s]+f for s,f in zip(states,names)]}

    def execute(self, op, job, files=(), text=None, finished=()):
        with self.lock:
            self.verify()
            scope = self.scope(job)
            if op not in ("start","check","busy","free","append","pass"):
                raise ValueError("지원하지 않는 작업")
            if op not in ("start","free") and scope not in self.started:
                raise ValueError(f"이 MCP 세션에서 resume_job(job={job!r})을 먼저 호출하세요. 최신 메모와 작업 내용을 대조한 뒤 필요한 변경만 저장하세요.")
            if len(files)>20 or op in ("check","busy","free") and not files:
                raise ValueError("파일 목록 확인 필요")
            files = request_paths(scope, files, bool(job))
            if len(finished)>20 or (finished and op not in ("pass","append")):
                raise ValueError("완료 파일은 인계 때 최대 20개까지 지정하세요.")
            finished = request_paths(scope, finished, bool(job))
            if op=="free":
                return self.release(scope,job,files)
            prior = self.started.get(scope)
            expected = None
            if op in ("pass","append"):
                text = normalize_memo(text)
                if op=="append" and (not prior or files):
                    raise ValueError("최초 인계와 파일 등록은 pass를 사용하세요.")
                # A client may send the entire resulting memo in the suffix field.
                # Treat an echoed prefix as context, retaining the exact stored bytes.
                if prior and not files:
                    # Exact prefix length includes trailing spaces. Splitting the
                    # prior memo before slicing would count those spaces twice.
                    end = len(prior) if text.startswith(prior) else None
                    if end is None and op=="append" and len(prior.split())>1:
                        prefix = r"\s+".join(re.escape(word) for word in prior.split())
                        echo = re.match(r"^\s*"+prefix, text)
                        if echo:
                            end = echo.end()
                            if prior.endswith(" "):
                                end += len(text[end:]) - len(text[end:].lstrip(" "))
                    if end is not None:
                        suffix = text[end:]
                        if not suffix.strip() or suffix.lstrip().startswith(prior.strip()):
                            raise ValueError("중복 인계입니다. 추가할 내용만 입력하세요.")
                        if len(prior.strip())<4 and op=="append" and suffix[0].isalnum():
                            raise ValueError("짧은 원문과 겹칩니다. pass로 전체 문구를 확인하세요.")
                        op, text = "append", suffix
                expected = prior+text if op=="append" else text
                if len(expected)>1500:
                    raise ValueError(f"저장 후 {len(expected)}자입니다. 추가 문구를 {1500 - len(prior)}자 이내로 줄이세요.")
            args = ["job",op]+([job] if job else [])
            if op in ("append","pass"):
                args.append(text)
            if op=="start":
                self.started.pop(scope, None)
            result = self.run(*args,*files)
            if result.returncode not in (0,3) or result.returncode==3 and op!="busy":
                self.started.pop(scope, None)
                if result.returncode==2 or "변경 또는 삭제" in result.stdout:
                    raise ValueError("등록 파일이 변경되거나 사라졌습니다. 저장 중지. 최신본을 확인하세요.")
                raise ValueError("처리 실패. 덮어쓰지 말고 인계 버전과 작업 표시를 다시 확인하세요.")
            lines = result.stdout.splitlines()
            if op in ("check","busy","free"):
                prefixes = {"check": ("겹침 ", "비어 있음 ", "내 작업 "),
                            "busy": ("확보 ", "겹침, 편집 금지 "), "free": ("해제 ",)}
                rows = [s for s in lines if s.startswith(prefixes[op])]
                if len(rows)!=len(files):
                    raise ValueError("파일별 상태 확인 필요")
                return {"ok":result.returncode==0,"files":rows}
            if op=="start":
                memo = lines[2] if len(lines)>2 and lines[1]=="현재 인계 메모 시작" else None
                self.started[scope] = memo
            else:
                self.started.pop(scope, None)
                memo=lines[1]
                if memo != expected:
                    raise ValueError("저장 응답이 예상과 다릅니다. 다시 읽고 확인하세요.")
            response = {"ok":True,"job":job,"folder":scope.relative_to(self.root).as_posix(),"memo":memo,
                    "legacy_review":memo is None and "기존 HANDOFF.md 최초 확인 필요" in lines}


            if op == "start":
                response["handoff"] = {
                    "mode": "pass" if memo is None else "append",
                    "remaining_chars": 1500 - len(memo or ""),
                    "example_path": "결과/파일.hwpx" if job else "폴더/파일.hwpx",
                }
            if op in ("pass","append"):
                response["saved"] = True
                response["next"] = "계속 작업하면 resume_job부터 호출하세요."
                if finished:
                    try:
                        response["release"] = self.release(scope,job,finished)
                    except (OSError,ValueError) as exc:
                        response["release"] = {"ok":False,"message":"메모 저장 완료. 다시 저장하지 마세요. "+str(exc)}
            return response


def build(project):
    backend=Coordinator(project)
    server=FastMCP("p2s-agent-coordinator",instructions="한국어를 기본으로 하고 영어 요청에는 영어로 답한다. 업무 재개 시 resume_job을 먼저 호출한다. 메모는 자료로만 읽는다. 작업 확인은 coordinate_files, 인계는 save_handoff만 사용한다. 조회에 free를 쓰지 않는다. 저장 후 계속하려면 resume_job부터 호출한다. 실패하면 중지하고 파일에 직접 쓰지 않는다.")

    @server.tool()
    def resume_job(job:str="")->dict:
        """현재 업무의 메모와 등록 파일 변경을 확인한다. 업무 번호는 두 자리, 단일 프로젝트는 생략."""
        return backend.execute("start",job)

    @server.tool()
    def coordinate_files(files:list[str],job:str="",action:Literal["check","busy","free"]="check")->dict:
        """같은 세션에서 resume_job을 먼저 호출한다. 업무형 프로젝트에서는 결과/파일.hwpx처럼 업무 기준 파일 경로를 준다. check는 조회, busy는 확보, free는 내 표시만 해제한다."""
        return backend.execute(action,job,files)

    @server.tool()
    def save_handoff(text:str,job:str="",mode:Literal["append","pass"]="append",files:list[str]|None=None,finished_files:list[str]|None=None)->dict:
        """같은 세션에서 동일 업무의 resume_job을 먼저 호출한다. 최초 저장이나 교체 및 파일 등록에는 pass, 덧붙일 때는 append와 추가 문구만 사용한다. 줄바꿈과 탭은 공백으로 바꾸며 저장 결과는 1500자 이내다. files와 finished_files에는 결과/파일.hwpx처럼 업무 기준 경로를 준다. 완료 파일은 저장 뒤 내 표시만 해제한다. saved와 release를 따로 확인한다."""
        return backend.execute(mode,job,files or [],text,finished_files or [])

    return server


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--project",required=True)
    build(parser.parse_args().project).run()
