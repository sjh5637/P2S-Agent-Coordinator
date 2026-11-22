"""성적 글 읽기."""


def _score(cell, no):
    if cell == "결":
        return 0
    try:
        value = int(cell)
    except ValueError:
        raise ValueError("%d번째 줄: 점수가 숫자가 아님: %r" % (no, cell)) from None
    if not 0 <= value <= 100:
        raise ValueError("%d번째 줄: 점수는 0 부터 100 까지: %r" % (no, cell))
    return value


def parse_scores(text):
    """'이름, 점수, ...' 줄들을 읽어 {이름: [점수, ...]} 를 돌려준다."""
    students = {}
    no = 0
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        no += 1
        cells = [c.strip() for c in line.split(",")]
        name = " ".join(cells[0].split())
        if not name:
            raise ValueError("%d번째 줄: 이름이 없음" % no)
        scores = students.setdefault(name, [])
        for cell in cells[1:]:
            if cell:
                scores.append(_score(cell, no))
    return students
