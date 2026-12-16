# 산출물 목록: 책상 정리 로봇팔

**초안입니다.** 양식은 1일차 교안 14쪽의 예시안을 따랐습니다. "관련 요구사항" 열은 1일차 교안 14쪽의 머리말 예를 따라 더했습니다. "파일" 열은 이 프로젝트가 더했습니다.

| ID | 산출물 | 실무 명칭 | 스테이지 | 작성 | 검토 | 상태 | 버전 | 파일 | 관련 요구사항 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D01 | 문제 정의서 | Problem Statement | 01 | 개인 | 개인 | 초안 | v0.1 | [problem.md](problem.md) | 없음 |
| D02 | 팀 차터 | Project Charter | 01 | 개인 | 개인 | 초안 | v0.1 | [charter.md](charter.md) | 없음 |
| D03 | 요구사항 명세 | Requirements Specification | 02 | PM | QA | 초안 | v0.1 | [requirements.md](requirements.md) | R-01~R-07 |
| D06 | 시스템 구조 | System Architecture | 03 | 시뮬레이션 | 개발·QA | 초안 | v0.1 | [architecture.md](architecture.md) | R-01~R-07 |
| D07 | 장면 구성표 | Scene Specification | 03 | 시뮬레이션 | 미정 | 초안 | v0.1 | [scene.md](scene.md), [desk_v0.xml](../scenes/desk_v0.xml) | R-01, R-02, R-05, R-07 |
| D08 | 안전 개념 | Safety Concept | 03 | 시뮬레이션 | 개발·QA | 초안 | v0.1 | [architecture.md의 안전 개념](architecture.md#d08-안전-개념) | R-02, R-03, R-05, R-07 |
| 설계 ① | 기능 분해서 | Functional Decomposition | 03 | PM | QA | 작성 | v0.2 | [functions.md](functions.md), [function_blocks.svg](img/function_blocks.svg) | R-01~R-07 |
| 설계 ② | 개념 설계서 | Concept Design | 03 | PM | 팀 전원 | 작성 | v0.1 | [concept.md](concept.md) | R-01, R-03, R-05 |
| 없음 | 개발 환경 명세 | Development Environment | 03 | 개발 | 미정 | 작성 | v0.1 | [env.md](env.md) | 없음 |

5일차까지 작성한 문서를 적었습니다. D04와 D05는 후속 산출물입니다.

5일차 교안은 그날의 문서에 D 번호를 붙이지 않습니다. 기능 분해서와 개념 설계서의 머리말은 스테이지와 설계 번호(03 Design ①, 03 Design ②)로 시작합니다(5일차 교안 13쪽, 5일차 교안 17쪽). D 번호를 붙일지는 강사에게 묻습니다.

## 읽는 법

- 상태는 작성 → 검토 → 승인 순서로 바뀝니다(1일차 교안 14쪽).
- 초안은 아직 근거가 다 갖춰지지 않아 고칠 것이 예정된 문서 상태입니다(5일차 교안 8쪽). 4일차 결과물 D06, D07, D08을 이 상태로 둡니다(5일차 교안 10쪽). 장면(D07)은 6일차와 7일차에, 안전 개념(D08)은 8일차에, 시스템 구조(D06)의 인터페이스는 9일차에 고칩니다(5일차 교안 8쪽).
- D01, D02, D03도 고칠 것이 남아 초안으로 둡니다. 5일차 교안 8쪽은 1주차가 끝난 때의 상태를 D02 승인, D01 검토, D03 검토로 적습니다. 고칠 것을 다 고치면 D01과 D03은 검토로, D02는 검토를 거쳐 승인으로 올립니다. 문서 머리말의 상태와 버전도 맞춥니다.
- 5일차 문서 셋은 기능 분해서와 개념 설계서 예시문의 머리말을 따라 상태를 작성으로 적었습니다(5일차 교안 13쪽, 5일차 교안 17쪽).
- 문서를 고치면 버전을 올립니다(예: v0.1 → v0.2). 상태가 초안에서 다른 상태로 바뀔 때도 버전을 올립니다.
- 문서마다 맨 위에 같은 머리말을 붙입니다. 1일차 교안 14쪽의 예: "D03 · 요구사항 명세 · 작성 김PM · 검토 박QA · 상태 검토 · v0.3 · 관련 R-01~R-06 / T-01~T-07"

## 저장소 주소

https://github.com/Kwangseok-Won/robo-cleaner
