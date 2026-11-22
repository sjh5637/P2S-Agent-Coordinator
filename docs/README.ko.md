# 프로젝트 문서 안내

이 프로젝트를 이해하거나 개선 방향을 검토하려면 아래 문서를 참고한다.

| 문서 | 내용 |
| --- | --- |
| [토큰 사용량을 포함한 재검토 의견서](COORDINATOR_REVISED_OPINION_TOKEN_COST.ko.md) | 개선안의 기술적 보완·AI 사용량 측정과 가정·절약 조건·수정 우선순위 |
| [사용 편의성 개선 분석 보고서](COORDINATOR_USABILITY_REVIEW.ko.md) | 사용자 부담의 원인·개선안·우선순위·위험·수용 기준·사용자 시험·검토 질문 |
| [설치·프로젝트 연결과 설계 해설](guides/installation-and-onboarding-explained.ko.md) | 설치가 복잡했던 원인·새 프로젝트와 기존 프로젝트 절차·실행 예시·현재 구현과 통합 설계의 차이 |
| [상세 프로젝트 문서](PROJECT_REFERENCE.ko.md) | 목적·아키텍처·모듈·데이터 계약·전체 CLI·설치·협업·검증·복구·한계 |
| [재사용·확장 설계서](REUSE_AND_EXTENSION_BLUEPRINT.ko.md) | 재사용 원칙·새 제품 방향·제안 모델·runner·저장 방식·API·로드맵·명세 템플릿 |

문서들은 2026-10-12 현재 작업 파일을 분석한 자료다. 커밋되지 않은 기능과 신규 설계 제안을 구분해 설명한다.

바로 사용하려면 [한글 사용자 가이드](../README.ko.md)와 [설치 직후 첫 사용 가이드](guides/first-use-after-install.ko.md)를 읽는다. IDE에 붙여넣을 설치 안내는 [JetBrains 설치 프롬프트](guides/jetbrains-ide-install-prompts.ko.md)를 참고한다.

`specs/`는 시점별 설계, `plans/`는 구현 계획과 과거 검증 기록이다. 과거 문서의 완료 상태보다 현재 코드·Git·새 검증 결과를 우선한다.
