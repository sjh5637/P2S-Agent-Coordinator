---
kind: todo
files: [report.py, test_report.py]
---
report.py 에 `class_report(students)` 추가. `students` 는 `{이름: [점수, ...]}`. 이름 가나다순으로 `"이름: 평균 (등급)"` 문자열 목록을 돌려준다. 예: `{"가": [80, 90]}` → `["가: 85.0 (B)"]`. test_report.py 에 테스트 추가(새로 만듦). 여기까지만 한다. 코드 모양은 grade.py 를 따른다.
