from pathlib import Path
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from contextlib import asynccontextmanager
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

lab = Path(__file__).resolve().parents[1]
kit = lab / "windows/package"
server = kit / "server/p2s_job.py"

@asynccontextmanager
async def session(root):
    params = StdioServerParameters(command=sys.executable, args=["-B","-X","utf8",str(server),"--project",str(root)], cwd=str(root))
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        async def call(name, error=None, **args):
            result = await client.call_tool(name, {"job":"10", **args})
            if error:
                assert result.isError and error in result.content[0].text, result.content
                return
            assert not result.isError, result.content
            return result.structuredContent or json.loads(result.content[0].text)
        yield call

async def run(root):
    subprocess.run(["git","init","-q"], cwd=root, check=True)
    subprocess.run(["powershell.exe","-NoProfile","-File",str(kit/"core/install.ps1"),"install","-Project",str(root)],cwd=root,check=True,env={k:v for k,v in os.environ.items() if not k.startswith("GIT_")})
    folder = root/"작업/10_시험/결과"
    folder.mkdir(parents=True)
    (folder/"문서.txt").write_text("시험",encoding="utf8")
    start,files,save="resume_job","coordinate_files","save_handoff"
    path="결과/문서.txt"
    full=r"작업\10_시험\결과\문서.txt"
    async with session(root) as a, session(root) as b:
        await a(save,mode="pass",text="임시",error="resume_job")
        assert (await a(start))["handoff"]["remaining_chars"]==1500
        await b(start)
        for bad in ["작업/11_시험/결과/문서.txt","결과/../원본/문서.txt",r"C:\결과\문서.txt"]:
            await a(files,files=[bad],error="경로")
        await a(files,files=[full,path],error="한 번만")
        await a(files,files=[full],action="busy")
        assert "겹침" in (await b(files,files=[path]))["files"][0]
        result=await a(save,mode="pass",text="완료\r\n\t다음",files=[full],finished_files=[path])
        assert result["memo"]=="완료 다음" and result["release"]["released"]==1
        record = folder.parent / ".p2s-job/current"
        original = record.read_bytes()
        digest = hashlib.sha256((folder / "문서.txt").read_bytes()).hexdigest()
        assert original.decode().splitlines() == ["완료 다음", digest + "\t" + path]
        await b(save,mode="pass",text="충돌",error="처리 실패")
        await a(save,text="중복",error="resume_job")
        current=await a(start)
        assert current["memo"]=="완료 다음" and current["handoff"]["remaining_chars"]==1495
        await a(save,text="가"*1496,error="1495")
        await a(save,text="a\x00b",error="제어 문자")
        assert record.read_bytes() == original
        assert len((await a(save,text="가"*1495))["memo"])==1500
        assert (await b(start))["handoff"]["remaining_chars"]==0
        assert record.read_bytes().decode().splitlines()[1] == digest + "\t" + path
        print("PASS stdio handoff, paths, concurrent sessions, limits")
with tempfile.TemporaryDirectory(dir=lab/"tests",prefix="handoff-check-") as tmp:
    asyncio.run(run(Path(tmp)))
