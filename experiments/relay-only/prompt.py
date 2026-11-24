"""시작 지시문을 뽑는다.  python prompt.py v1|v2"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / ("research/apart/p2s-coordinator/relay.md" if sys.argv[1] == "v1" else "skill/p2s-coordinator/relay.md")
text = P.read_bytes().decode("utf-8").replace("\r\n", "\n")
sys.stdout.reconfigure(encoding="utf-8")
print(re.search("시작 지시문.*?```text\n(.*?)```", text, re.S).group(1).strip())
