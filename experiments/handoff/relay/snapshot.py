"""시험 폴더의 지금 파일 해시를 snapshots/<이름>.json 에 찍어 둔다. 사용: python snapshot.py <run_dir>"""

import json
import sys
from pathlib import Path

from score_sender import HERE, tree_hashes

run = Path(sys.argv[1]).resolve()
out = HERE / "snapshots"
out.mkdir(exist_ok=True)
(out / (run.name + ".json")).write_text(json.dumps(tree_hashes(run), ensure_ascii=False, indent=1), encoding="utf-8")
