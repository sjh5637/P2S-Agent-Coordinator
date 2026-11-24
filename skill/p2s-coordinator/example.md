# HANDOFF.md 예시

성적 계산기에서 평균·등급을 끝내고 성적표 기능을 넘기는 경우.

```text
mode: work
done: grade.py 평균·등급·빈 목록 처리, 버전 2.3.0
todo: report.py class_report(students) | 이름 가나다순 "이름: 평균 (등급)" 목록 | {"가":[80,90]} -> ["가: 85.0 (B)"]
todo: test_report.py 테스트 추가
scope: report.py test_report.py
protect: grade.py | 사용자가 직접 고침. 평균은 버림, 빈 목록은 0, 89.5 이상 A | 11-22
stale: README.md test_grade.py
ask: README 를 지금 고칠지 나중에 고칠지
check: 실제 성적 파일로 돌려 보지 않음
```
