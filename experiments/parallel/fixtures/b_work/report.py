"""반 성적표."""

from grade import average, letter

# TODO: class_report(students) 추가


def top_student(students):
    """평균이 가장 높은 학생. 같으면 가나다순으로 앞선 이름, 없으면 None."""
    if not students:
        return None
    return sorted(students, key=lambda name: (-average(students[name]), name))[0]
