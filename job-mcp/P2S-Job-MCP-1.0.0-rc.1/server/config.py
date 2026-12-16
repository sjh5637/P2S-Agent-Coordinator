"""Print only the p2sjob settings for one host. No configuration writes."""
import argparse
import json
import sys
from pathlib import Path
from p2s_job import Coordinator

parser = argparse.ArgumentParser()
parser.add_argument("client", choices=("codex","claude","opencode"))
parser.add_argument("--project",required=True)
opts = parser.parse_args()
root = Coordinator(opts.project).root
command = Path(sys.executable).as_posix()
args = ["-B","-X","utf8",Path(__file__).resolve().with_name("p2s_job.py").as_posix(),
        "--project",root.as_posix()]
if opts.client == "codex":
    print("[mcp_servers.p2sjob]")
    print("command = " + json.dumps(command,ensure_ascii=False))
    print("args = " + json.dumps(args,ensure_ascii=False))
else:
    if opts.client == "claude":
        doc = {"mcpServers":{"p2sjob":{"command":command,"args":args}}}
    else:
        doc = {"mcp":{"p2sjob":{"type":"local","command":[command,*args],"enabled":True}}}
    print(json.dumps(doc,ensure_ascii=False,indent=2))
