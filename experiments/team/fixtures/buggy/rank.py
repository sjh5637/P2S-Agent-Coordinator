"""등수표."""

from grade import average, letter


def rank_table(students, top=None):
    """{이름: [점수, ...]} 를 받아 등수표 줄 목록을 돌려준다."""
    if top is not None and top <= 0:
        raise ValueError("top 은 1 이상이어야 한다")
    scored = [n for n in students if students[n]]
    scored.sort(key=lambda n: (-average(students[n]), n))
    lines = []
    rank, prev = 0, None
    for i, name in enumerate(scored, 1):
        avg = average(students[name])
        if avg != prev:
            rank, prev = i, avg
        mark = " !" if letter(avg) == "D" else ""
        lines.append("%d. %s %s (%s)%s" % (rank, name, avg, letter(avg), mark))
    if top is not None:
        return lines[:top]
    for name in students:
        if not students[name]:
            lines.append("-. %s 점수 없음" % name)
    return lines
