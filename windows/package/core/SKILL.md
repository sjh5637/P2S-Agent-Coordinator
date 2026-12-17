---
name: p2s-agent-coordinator-handoff
description: 다른 에이전트에게 작업을 넘기거나 인계를 마무리할 때 사용한다. Hand off work to another agent.
---

# 다른 에이전트에게 작업을 넘기거나 인계를 마무리할 때

한국어로 안내한다. 영어 요청에는 영어로 답한다. Respond in English when requested.
작업/이 있으면 해당 작업 번호 두 자리를 쓴다. 불분명하면 먼저 묻는다. 단일 프로젝트는 번호를 생략한다.
p2s-agent-coordinator MCP가 연결되어 있으면 우선 사용한다. 설치되지 않은 경우에만 저장소 루트에서 같은 기능의 git job 명령을 사용한다. 두 방식을 섞지 않는다.
완료한 일, 최신 결과 파일, 남은 일, 주의사항을 짧게 정리한다. 현재 메모를 확인하고 최초 인계는 save_handoff의 pass에 메모와 감시할 파일을 전달한다. 추가 기록은 append에 새 내용만 준다. 저장한 memo와 실제 응답을 대조한다. 인계만으로 점유는 풀리지 않는다. 이 세션이 끝낸 파일만 coordinate_files의 free로 해제하고 결과를 확인한다. 셸에서는 git job pass 또는 append, git job free를 쓴다.
파일은 작업 기준 상대 경로를 쓴다. 원본과 참고는 읽기 전용이다. 변경 경고, 오류, 응답 누락이 있으면 중단하고 보고한다. 임의로 변경을 승인하거나 직접 메모 파일에 쓰지 않는다.
