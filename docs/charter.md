# D02 팀 차터: 책상 정리 로봇팔

D02 · 팀 차터 · 11일차 준비 · 상태 작성 · v0.14

양식은 1일차 교안 11쪽의 예시문(로봇 A)을 따랐습니다. 교안은 차터를 반 쪽에 쓰라고 합니다.

## 목표 한 줄

MuJoCo에서 책상에 고정한 SO-101이 카메라 한 대로 단색 상자를 찾아 원하는 위치와 방향으로 놓습니다.

## 범위

| 구분 | 내용 |
| --- | --- |
| 한다(In) | 0. 여러 에피소드 평가, 결과 기록<br />1. 고정한 단안 카메라와 마커로 단색 상자 찾기, 방향 맞추기, 제자리·수납장 안·같은 규격의 상자 위에 놓고 안착 확인하기 |
| 할 수 있다면 한다 (Optional) | 2. 웹 관제, 모바일 원격제어와 알림(2-1 보기, 2-2 웹에서 제어. 2-3 알림은 나중에)<br />3. 여러 형태의 수납장, 모양이 다른 손잡이 여닫기, 서랍 안 물건 정리<br />4. 모양이 다른 상자, 육면체가 아닌 물건<br />5. 바퀴로 이동하기(3륜, 4륜, 무한궤도 등), 충전 위치로 복귀, 장애물 회피, 지형지물 극복(벽 밀기 등)<br />6. 집 안 정리, 사용자에게 물건을 가져다 주는 배달 심부름 |
| 안 한다(Out) | 색에 따른 분류, 천이나 케이블처럼 모양이 변하는 물건, 실물 로봇 구동 |

번호는 먼저 할 차례이고 [로드맵](roadmap.md#단계)의 단계 번호와 같습니다. 묶음 0은 모든 단계에서 함께 씁니다.

1단계는 [수납장에 넣기](pick_place.md)부터 시작합니다. [빈 수납장 선택](multi_bin.md)에서는 번호와 바닥 격자로 목적지를 고르고, 다시 찍은 사진에서 필수 번호가 사라지면 집기 전에 멈춥니다. [손목 회전](wrist_place.md)은 집어 든 상자의 방향을 바꾸고, [책상 위 굴리기](roll_stack.md)는 위를 향하는 면을 바꿉니다. [연습 순서](roadmap.md#쌓기와-회전)에 따라 두 동작을 따로 확인합니다.

[실물 준비](setup.md)는 팔을 움직이지 않고 할 수 있습니다.

depth camera는 쓰지 않습니다.

가림이나 높이 측정이 문제가 되면 두 번째 시점을 검토합니다.

## 플랫폼 결정

교재의 6-DoF 예제 팔과 parallel gripper (평행 집게)로 하던 책상 정리 과제를 [SO-101에 맞게 바꿉니다](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기).

- [15장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/15-manipulation.md)

- 근거: [교재 원고 21장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md)에서 예제 팔로 물건을 집고 놓는 과정을 설명합니다.
  - [원고 21.7절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#217-평가-여러-판으로-재기)은 시뮬레이션을 20회 실행해 블록 80개를 모두 정리했다고 적고 있습니다.

## 역할

| 역할 | 맡는 산출물 |
| --- | --- |
| PM | D02, D03, D05 |
| 시뮬레이션 | D06, D07, D08 |
| 개발 | 저장소, 인식·선택·동작과 결과 확인 |
| QA·운영 | D04 |

## 일하는 방식

- 자동 테스트 및 CI/CD Quality Gate
- [Repository](https://github.com/Kwangseok-Won/robo-cleaner)

## 참고한 교안

![1일차 교안 11쪽. 음료 진열 로봇팔의 목표, 범위, 플랫폼과 역할을 정한 팀 차터 예시](../static/day1-page11.png)
