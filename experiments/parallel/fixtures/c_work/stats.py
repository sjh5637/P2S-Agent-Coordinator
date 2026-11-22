"""점수 통계."""


def median(scores):
    """가운데 값. 짝수 개면 가운데 둘의 평균, 빈 목록이면 0."""
    if not scores:
        return 0
    ordered = sorted(scores)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2
