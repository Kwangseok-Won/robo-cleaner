# D02 팀 차터: 책상 정리 로봇팔

D02 · 팀 차터 · 상태 작성 · v0.8

양식은 1일차 교안 11쪽의 예시문(로봇 A)을 따랐습니다. 교안은 차터를 반 쪽에 쓰라고 합니다.

## 목표 한 줄

SO101 로봇 팔이 도달할 수 있는 영역에 흩어진 물건을 카메라로 찾아 종류별로 정리하는 과제를 MuJoCo 시뮬레이션으로 입증합니다.

## 범위

| 구분 | 내용 |
| --- | --- |
| 한다(In) | 0. 여러 에피소드 평가, 결과 기록 <br /> 1. 고정한 일반 카메라 한 대로 물건과 수납장 찾기, 색으로 종류 구분, 집기와 놓기, 집기 실패 시 재시도, 정리 규칙에 없는 물건은 그대로 두기 <br /> 2. 육면체가 아닌 물건, 겹쳐 쌓인 물건 <br /> 3. 여러 형태의 수납장, 모양이 다른 손잡이 여닫기, 서랍 안 물건 정리 <br /> 4. 웹 관제, 모바일 원격제어와 알림 <br /> 5. 바퀴로 이동하기 (3륜, 4륜, 무한궤도 등), 충전 위치로 복귀, 장애물 회피, 지형지물 극복 (벽 밀기 등) <br /> 6. 집 안 정리, 사용자에게 물건을 가져다 주는 배달 심부름 |
| 안 한다(Out) | 천이나 케이블처럼 모양이 변하는 물건, 실물 로봇 |

위 번호는 기능 묶음이자 개발하는 순서입니다. [로드맵](roadmap.md)의 단계 번호와 같고, 묶음 0은 모든 단계에서 함께 씁니다.

10일차에 순서를 바꿨습니다. 3과 4에 있던 바퀴와 충전을 5로 미루고, 그 앞에 여러 모양의 물건, 손잡이가 있는 수납장, 웹 관제를 넣었습니다.

실물에서도 쓸 수 있는 센서만 씁니다. 깊이 카메라는 쓰지 않습니다. 손목 카메라를 쓸지는 아직 정하지 않았고, 고정 카메라 한 대로 부족한 일이 드러나면 정합니다.

[요구사항 명세](requirements.md)에서 이번 단계의 우선순위와 합격 기준을 정합니다.

## 플랫폼 결정

교재에서 사용한 6-DoF 예제 팔에 평행 집게(parallel gripper)를 달아놓은 책상 정리 과제를 기반으로 [개조](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기)합니다.

- [15장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/15-manipulation.md)

- 근거: [교재 원고 21장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md)이 같은 일을 이 팔로 합니다.
  - [원고 21.7절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#217-평가-여러-판으로-재기)은 시뮬레이션을 20회 실행해 블록 80개를 모두 정리했다고 적고 있습니다.

## 역할

| 역할 | 맡는 산출물 |
| --- | --- |
| PM | D02, D03, D05 |
| 시뮬레이션 | D06, D07, D08 |
| 개발 | 저장소, 판정 함수 |
| QA·운영 | D04 |

## 일하는 방식

- 자동 테스트 및 CI/CD Quality Gate
- [Repository](https://github.com/Kwangseok-Won/robo-cleaner)

## 참고한 교안

![1일차 교안 11쪽. 음료 진열 로봇팔의 목표, 범위, 플랫폼과 역할을 정한 팀 차터 예시](../static/day1-page11.png)
