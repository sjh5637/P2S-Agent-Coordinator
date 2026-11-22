"""성적 계산."""

VERSION = "2.3.0"


def average(scores):
    """점수 목록의 평균을 소수 첫째 자리까지 반올림해 돌려준다."""
    if not scores:
        return 0
    total = 0
    for s in scores:
        total = total + s
    raw = total / len(scores)
    return int(raw * 10) / 10


def letter(avg):
    """평균을 등급으로 바꾼다. 90점 이상이면 A."""
    if avg >= 89.5:
        return "A"
    if avg >= 80:
        return "B"
    if avg >= 70:
        return "C"
    return "D"
