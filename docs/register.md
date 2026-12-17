# 산출물 목록: 책상 정리 로봇팔

9일차 기준 · 상태 작성 · v0.13

양식은 1일차 교안 14쪽의 예시안을 따랐습니다. "관련 요구사항" 열은 1일차 교안 14쪽의 머리말 예를 따라 더했습니다. "파일" 열은 이 프로젝트가 더했습니다.

| ID | 산출물 | 실무 명칭 | 스테이지 | 작성 | 검토 | 상태 | 버전 | 파일 | 관련 요구사항 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D01 | 문제 정의서 | Problem Statement | 01 | 개인 | 개인 | 작성 | v0.4 | [problem.md](problem.md) | 없음 |
| D02 | 팀 차터 | Project Charter | 01 | 개인 | 개인 | 작성 | v0.4 | [charter.md](charter.md) | 없음 |
| D03 | 요구사항 명세 | Requirements Specification | 02 | PM | QA | 작성 | v0.6 | [requirements.md](requirements.md) | R-01–R-07 |
| D04 | 테스트 목록과 요구사항 추적표 | Test Plan and Traceability Matrix | 03 | QA·운영 | 미정 | 작성 | v0.5 | [tests.md](tests.md) | R-01–R-07 |
| D05 | 개발 계획과 완료 기준 | Work Breakdown Structure | 03 | PM | 미정 | 작성 | v0.6 | [wbs.md](wbs.md) | R-01–R-07 |
| D05 | 프로젝트 위험 목록 | Risk Register | 03 | PM | 미정 | 작성 | v0.2 | [plan.md](plan.md) | R-01–R-07 |
| D06 | 시스템 구조 | System Architecture | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.8 | [architecture.md](architecture.md), [관계도](img/architecture.png) | R-01–R-07 |
| D07 | 장면 구성표 | Scene Specification | 03 | 시뮬레이션 | 미정 | 작성 | v0.7 | [scene.md](scene.md), [desk_v0.xml](../scenes/desk_v0.xml) | R-01, R-02, R-05, R-07 |
| D08 | 안전 개념 | Safety Concept | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.5 | [risk.md](risk.md) | R-02, R-03, R-05, R-07 |
| 설계 ① | 기능 분해서 | Functional Decomposition | 03 | PM | QA | 작성 | v0.6 | [functions.md](functions.md), [function_blocks.svg](img/function_blocks.svg) | R-01–R-07 |
| 설계 ② | 개념 설계서 | Concept Design | 03 | PM | 팀 전원 | 작성 | v0.5 | [concept.md](concept.md) | R-01, R-03, R-05 |
| 없음 | 개발 환경 명세 | Development Environment | 03 | 개발 | 미정 | 작성 | v0.1 | [env.md](env.md) | 없음 |
| 설계 ③ | 기구 설계 | Mechanical Design | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.3 | [mechanism.md](mechanism.md), [도달 확인 그림](img/reach.png) | R-01, R-02, R-03, R-05, R-07 |
| 설계 ④ | 구동과 전원 검토 | Drives and Power | 03 | 시뮬레이션 | 미정 | 작성 | v0.3 | [drive.md](drive.md) | R-01, R-03, R-05 |
| 설계 ⑤ | 센서 설계 | Sensor Design | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.3 | [sensors.md](sensors.md) | R-01–R-07 |
| 설계 ⑥ | 부품표 | Bill of Materials | 03 | PM | 미정 | 작성 | v0.2 | [bom.md](bom.md) | R-01, R-05, R-07 |
| 설계 ⑦⑨ | D06 소프트웨어 구조 | Software Architecture | 03 | 개발 | 팀 전원 | 작성 | v0.2 | [software.md](software.md) | R-01–R-07 |
| 설계 ⑧ | 동작 설계 | Motion Design | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.4 | [behavior.md](behavior.md), [정상 동작과 재시도](img/behavior_flow.png), [정지와 판정](img/behavior_stop.png) | R-01–R-07 |

[9일차 용어 정리 전 목록](https://github.com/Kwangseok-Won/robo-cleaner/blob/a2dd3cc445d41de053b4ddcc569b2253f1d62eae/docs/register.md)에서 개정 전 문서와 버전을 확인할 수 있습니다. 일차별 변경과 확인하지 못한 항목은 [개발 기록](../dev_log.md)에 남겼습니다. 작성과 검토 열은 맡을 역할입니다. 과정에서 검토나 승인을 받았다는 뜻은 아닙니다.

5일차 교안은 그날의 문서에 D 번호를 붙이지 않습니다. 기능 분해서와 개념 설계서의 머리말은 스테이지와 설계 번호(03 Design ①, 03 Design ②)로 시작합니다(5일차 교안 13쪽, 5일차 교안 17쪽). D 번호를 붙일지는 강사에게 묻습니다.

## 읽는 법

- 상태는 작성 → 검토 → 승인 순서로 바뀝니다(1일차 교안 14쪽).
- 초안은 근거를 더 갖춰야 하는 문서입니다(5일차 교안 8쪽). 이 프로젝트에서는 초안 표시를 첫 버전(v0.1)에만 씁니다. 개발 환경 명세는 5일차에 작성한 v0.1을 그대로 씁니다.
- 4일차의 D06, D07, D08은 당시 초안이었습니다(5일차 교안 10쪽). D07은 6·7일차, D08은 8일차, D06은 9일차에 개정했습니다. 무작위 배치·속도 제한·통합 테스트는 남아 있습니다.
- 5일차 교안 8쪽의 1주차 말 목표는 D02 승인, D01·D03 검토입니다. 이 프로젝트에서는 개정한 문서를 작성으로 표시합니다. 실제로 검토나 승인을 받으면 상태를 바꿉니다.
- 문서를 고치면 버전을 올립니다(예: v0.1 → v0.2). 상태가 초안에서 다른 상태로 바뀔 때도 버전을 올립니다.
- 문서마다 맨 위에 같은 머리말을 붙입니다. 1일차 교안 14쪽의 예: "D03 · 요구사항 명세 · 작성 김PM · 검토 박QA · 상태 검토 · v0.3 · 관련 R-01–R-06 / T-01–T-07"

## Repository

https://github.com/Kwangseok-Won/robo-cleaner

## 참고한 교안

그림 속 상태와 버전은 교안의 예시입니다. 이 프로젝트의 현재 상태와 버전은 위 표에서 확인합니다.

![1일차 교안 14쪽. 작성자, 검토자, 상태, 버전을 기록하는 산출물 목록 예시](../static/day1-page14.png)
