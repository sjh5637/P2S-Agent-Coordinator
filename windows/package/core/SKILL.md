---
name: p2s-agent-coordinator-handoff
description: 다른 에이전트에게 작업을 넘기거나 인계를 마무리할 때 사용한다. Hand off work to another agent.
---

# 다른 에이전트에게 작업을 넘기거나 인계를 마무리할 때

한국어로 안내하고 영어 요청에는 영어로 답한다. 작업/이 있으면 두 자리 번호를 쓰고 불명확하면 묻는다. 단일 프로젝트는 번호를 생략한다.
p2s-agent-coordinator MCP를 우선 사용한다. 같은 세션에서 업무를 시작하거나 저장 후 계속할 때 resume_job으로 최신 메모를 확인한다. 다른 사람의 변경을 덮어쓰지 않는다.
- 업무 경로는 결과/보고서.hwpx처럼 쓴다. 원본과 참고는 읽기 전용이다. 점유 조회는 coordinate_files의 check를 쓴다.
- 완료한 일, 최신 파일, 남은 일과 주의사항을 한 줄로 요약한다. 기존 메모와 합쳐 1500자 이내로 쓴다. 줄바꿈과 탭은 공백으로 저장된다.
- save_handoff는 최초·전체 교체·감시 파일(files) 등록에 pass, 추가 문구만 보낼 때 append를 쓴다. 시험 메모를 저장하지 않는다.
- 내가 마친 파일만 finished_files에 넣고 없으면 생략한다. saved와 memo를 확인하고 release의 해제·빈 파일·타인 점유를 구분한다. 해제 실패로 메모를 다시 저장하지 않는다. 구버전은 내가 확보하고 마친 파일만 free로 해제한다.
변경 경고, 오류, 응답 누락 시 중단하고 보고한다. 임의 승인이나 직접 기록은 금지한다. MCP 미설치 시에만 저장소 루트에서 git job start, pass 또는 append, free를 사용한다.
