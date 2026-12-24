# D02 팀 차터: 책상 정리 로봇팔

D02 · 팀 차터 · 상태 작성 · v0.9

양식은 1일차 교안 11쪽의 예시문(로봇 A)을 따랐습니다. 교안은 차터를 반 쪽에 쓰라고 합니다.

## 목표 한 줄

MuJoCo에서 책상에 고정한 SO-101이 카메라 한 대로 단색 상자 한 개를 찾아 열린 수납장 한 개에 옮깁니다.

## 범위

| 구분 | 내용 |
| --- | --- |
| 지금 할 일 | 0. 에피소드별 결과 기록과 비교<br />1. 고정한 단안 카메라와 마커로 위치 찾기, 집어 옮기기, 놓고 안착 확인하기 |
| 성공한 뒤에 할 일 | 1단계에서 같은 상자를 더 놓고 [쌓기와 회전](roadmap.md#쌓기와-회전)을 연습합니다. |
| 이후 후보 | 2. 모양이 다른 상자와 물건<br />3. 여러 형태의 수납장과 손잡이<br />4. 웹 관제와 원격제어<br />5. 바퀴와 충전<br />6. 집 안 정리와 심부름 |
| 제외 | 색에 따른 분류, 천이나 케이블처럼 모양이 변하는 물건, 실물 로봇 구동 |

번호는 [로드맵](roadmap.md#단계)과 같습니다. 묶음 0은 모든 단계에서 함께 씁니다.

[단색 상자 한 개의 합격 기준](requirements.md#단색-상자-한-개)부터 확인합니다.
[실물 준비](setup.md)는 팔을 움직이지 않고 할 수 있습니다. 깊이 카메라는 쓰지 않습니다. 가림이나 높이 측정이 문제가 되면 두 번째 시점을 검토합니다.

## 플랫폼 결정

교재의 6자유도 예제 팔과 평행 집게(parallel gripper)로 하던 책상 정리 과제를 [SO-101에 맞게 바꿉니다](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기).

- [15장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/15-manipulation.md)

- 근거: [교재 원고 21장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md)에서 예제 팔로 물건을 집고 놓는 과정을 설명합니다.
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
