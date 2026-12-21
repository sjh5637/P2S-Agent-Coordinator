---
name: p2s-agent-coordinator-check
description: 다른 에이전트가 파일을 편집 중인지, 작업이 겹치는지 확인할 때 사용한다. Check file conflicts and ownership.
---

# 다른 에이전트가 파일을 편집 중인지, 작업이 겹치는지 확인할 때

한국어로 안내한다. 영어 요청에는 영어로 답한다. Respond in English when requested.
작업/이 있으면 해당 작업 번호 두 자리를 쓴다. 불분명하면 먼저 묻는다. 단일 프로젝트는 번호를 생략한다.
p2s-agent-coordinator MCP가 연결되어 있으면 우선 사용한다. 설치되지 않은 경우에만 저장소 루트에서 같은 기능의 git job 명령을 사용한다. 두 방식을 섞지 않는다.
조회만 요청하면 coordinate_files의 check만 사용한다. 파일을 열거나 점유하거나 해제하지 않는다. 셸에서는 git job check를 쓴다. 실제 편집 요청이 있을 때만 busy로 확보한 파일을 다시 읽고 작업한다. 겹치는 파일은 건너뛰고 마친 파일만 free로 해제한다.
파일은 작업 기준 상대 경로를 쓴다. 원본과 참고는 읽기 전용이다. 변경 경고, 오류, 응답 누락이 있으면 중단하고 보고한다. 임의로 변경을 승인하거나 직접 메모 파일에 쓰지 않는다.
