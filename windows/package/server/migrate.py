"""Update project-local registrations only. Leave tool IDs and job state intact."""
from pathlib import Path
import json,os,sys,subprocess as sp,tomllib,uuid
old='p2sjob'
new='p2s-agent-coordinator'
kit=Path(__file__).resolve().parents[1]
root=Path(sys.argv[1]).resolve(strict=True)
if not (root/'.git').is_dir(): raise ValueError('Git 프로젝트가 필요합니다.')
def safe(p):
    for q in [p,*p.parents]:
        if q==root:break
        if os.path.lexists(q) and (q.lstat().st_file_attributes & 1024 or q.is_file() and q.stat().st_nlink!=1):raise ValueError(q)
def put(p,data):
    t=p.with_name('.'+uuid.uuid4().hex)
    t.write_bytes(data)
    os.replace(t,p)
def unique(items):
    if len(dict(items))!=len(items):raise ValueError('중복 키')
    return dict(items)
changes={}
for fname,key in [('.mcp.json','mcpServers'),('opencode.json','mcp'),('.codex/config.toml','mcp_servers'),('AGENTS.md','')]:
    p=root/fname
    safe(p)
    if not p.exists():continue
    before=p.read_bytes()
    s=before.decode('utf-8-sig')
    if not key:
        s=s.replace(old+' MCP',new+' MCP')
    else:
        toml=fname.endswith('toml')
        doc=tomllib.loads(s) if toml else json.loads(s,object_pairs_hook=unique)
        servers=doc.get(key,{})
        if old not in servers:continue
        if new in servers:raise ValueError('이미 같은 이름이 있습니다. '+fname)
        item=servers.pop(old)
        cmd=item['command']
        args=cmd[:] if isinstance(cmd,list) else [cmd,*item['args']]
        if len(args)!=7 or args[1:4]!=['-B','-X','utf8'] or args[5]!='--project' or (root/args[6]).resolve()!=root:raise ValueError(fname)
        if not args[4].replace(chr(92),'/').endswith('/server/p2s_job.py') or not args[0].replace(chr(92),'/').endswith('/.venv/Scripts/python.exe'):raise ValueError('다른 서버 '+fname)
        for i,rel in [(0,'.venv/Scripts/python.exe'),(4,'server/p2s_job.py')]:
            dest=kit/rel
            args[i]=dest.as_posix() if Path(args[i]).is_absolute() else Path(os.path.relpath(dest,root)).as_posix()
        if isinstance(cmd,list):item['command']=args
        else:item.update(command=args[0],args=args[1:])
        servers[new]=item
        if toml:
            import re
            def rewrite(m):
                return '[mcp_servers.'+new+']'+re.sub(r'(?m)^(command|args)\s*=.*$',lambda x:x[1]+' = '+json.dumps(item[x[1]],ensure_ascii=False),m[1])
            s=re.sub(r'(?ms)^\[mcp_servers\.p2sjob\](.*?)(?=^\[|\Z)',rewrite,s)
            if tomllib.loads(s)!=doc:raise ValueError('설정 형식 확인 필요')
        else:s=json.dumps(doc,indent=2,ensure_ascii=False)+'\n'
    if s!=before.decode('utf-8-sig'):changes[p]=(before,s.encode())
backup=root/'.runtime'/('coordinator-'+uuid.uuid4().hex)
safe(backup)
for p,(data,_) in changes.items():
    out=backup/p.relative_to(root)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_bytes(data)
def core(action):
    sp.run(['powershell.exe','-NoProfile','-File',str(kit/'core/install.ps1'),action,'-Project',str(root)],check=True)
done=[]
try:
    for p,(before,b) in changes.items():
        if p.read_bytes()!=before:raise ValueError('편집 중 '+str(p))
        put(p,b)
        done.append(p)
    core('update')
except Exception:
    for p in reversed(done):
        if p.read_bytes()==changes[p][1]:put(p,changes[p][0])
    raise
print('변경한 설정과 안내 파일 수',len(done))
if done:print('백업',backup)

