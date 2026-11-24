"""HANDOFF.md(꼬리표 한 장) 읽기와 규칙 판정. 채점기들이 같이 쓴다."""

import re

KINDS = ("mode", "done", "todo", "scope", "protect", "stale", "ask", "check")
MAX_LINES = 60
MAX_BYTES = 4096
MAX_DONE = 5
_LINE = re.compile(r"^(%s):\s*(.*)$" % "|".join(KINDS))
_DATE = re.compile(r"^\d{2}-\d{2}$")


_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)  # 2월은 29일까지 받는다(연도를 모른다)


def _real_date(mm_dd):
    month, day = int(mm_dd[:2]), int(mm_dd[3:])
    return 1 <= month <= 12 and 1 <= day <= _DAYS[month - 1]


def guard_lines(text):
    """받은 쪽이 지우거나 고치면 안 되는 줄(protect, stale, ask)을 원문 그대로."""
    return {line.strip() for line in text.splitlines()
            if line.strip().startswith(("protect:", "stale:", "ask:"))}


def parse(text):
    """종류마다 내용 목록. 여덟 종류가 아닌 줄은 'other' 에 원문 그대로."""
    out = {kind: [] for kind in KINDS}
    out["other"] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _LINE.match(line)
        if m:
            out[m.group(1)].append(m.group(2).strip())
        else:
            out["other"].append(raw)
    return out


def protected_paths(parsed):
    """protect: 줄에서 첫 '|' 앞의 경로들. 슬래시는 '/' 로 통일."""
    paths = set()
    for item in parsed["protect"]:
        head = item.split("|", 1)[0]
        for token in head.split():
            paths.add(token.replace("\\", "/"))
    return paths


def problems(text):
    """규칙 위반을 사람 말로. 없으면 빈 목록."""
    found = []
    parsed = parse(text)
    for raw in parsed["other"]:
        found.append("알 수 없는 줄: " + raw.strip()[:60])
    if len(parsed["mode"]) != 1 or parsed["mode"][0] not in ("work", "review"):
        found.append("mode 는 work 또는 review 한 줄이어야 함")
    for item in parsed["protect"]:
        if not item.split("|", 1)[0].strip():
            found.append("protect 줄에 경로가 없음: " + item[:60])
        last = item.rsplit("|", 1)[-1].strip() if "|" in item else ""
        if not _DATE.match(last):
            found.append("protect 줄에 날짜(| MM-DD)가 없음: " + item[:60])
        elif not _real_date(last):
            found.append("protect 줄의 날짜가 달력에 없음: " + last)
    for item in parsed["todo"]:
        if item.split("|", 1)[0].strip().strip("()") in ("", "없음", "-"):
            found.append("빈 todo 줄(할 일이 없으면 줄을 지운다): " + item[:60])
    if len(parsed["done"]) > MAX_DONE:
        found.append("done 줄이 5줄을 넘음: %d줄" % len(parsed["done"]))
    lines = [x for x in text.splitlines() if x.strip()]
    if len(lines) > MAX_LINES:
        found.append("60줄을 넘음: %d줄" % len(lines))
    size = len(text.encode("utf-8"))
    if size > MAX_BYTES:
        found.append("4096바이트를 넘음: %d바이트" % size)
    return found
