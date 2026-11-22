"""반 성적표."""

from grade import average, letter


def class_report(students):
    """이름 가나다순으로 "이름: 평균 (등급)" 목록을 돌려준다."""
    lines = []
    for name in sorted(students):
        # 작업 중: 평균과 등급 붙이기
        lines.append(name)
    return lines
