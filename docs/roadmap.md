# 단계별 길잡이: 책상 위의 팔에서 집 안의 로봇까지

**초안입니다.** 2026-11-30에 초기 프로젝트 구상을 바탕으로 썼습니다.

이 문서는 교안이 요구하는 산출물에 없습니다.

1단계의 설계가 뒤 단계를 막지 않게 하려고 둔 문서입니다. 뒤 단계는 윤곽만 적었습니다.

## 어디까지 자세히 쓰나

이 저장소의 문서는 1단계만 끝까지 풀어 썼습니다. 이유는 셋입니다.

- 수업이 2026-11-30까지 다룬 것은 기구학, MuJoCo, ROS 2, URDF, 하드웨어, 칼만 필터, 그리고 비전의 앞부분입니다. 집게, 주행, 지도는 아직 다루지 않았습니다.
- 프로젝트의 문서는 한 가지 작업의 숫자를 요구합니다. 2일차 교안도 로봇이 일 전체를 맡지 않고 한 단계를 맡아야 범위 안에서 끝난다고 합니다.
- 시간이 짧습니다. 1일차부터 5일차까지를 따라잡는 것이 먼저입니다.

이 선택은 바뀔 수 있습니다. 2단계부터 시작하려면 개념 설계에서 이동식 플랫폼 후보를 비교하고 요구사항을 다시 씁니다.

## 단계

| 단계 | 희망 구현 | 더해지는 것 | 필요한 것 |
| --- | --- | --- | --- |
| 1 | "책상 위에 robot arm을 놔두고 있으면 자동으로 물건 정리 (Pick and Place)" | 물건 찾기, 집고 놓기, 상태 머신, 판정 | 3장 기구학, 4장 MuJoCo. 교재 9장 비전. [원고 15장 매니퓰레이션](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/15-manipulation.md)과 [21장 책상 정리](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md) |
| 2 | "바퀴 장착 (3륜, 4륜, 무한궤도 등), 바퀴가 끼어서 움직이지 못 하면 robot arm으로 지형 극복 - 벽 밀기 등" | 이동 바닥, 주행, 끼임 알아차리기, 팔로 밀어 벗어나기 | [원고 14장 내비게이션](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/14-navigation.md). [14.1절이 차동 구동](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/14-navigation.md#141-차동-구동-바퀴-두-개로-움직이는-법)을, [14.7절이 막혔을 때의 복구 행동](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/14-navigation.md#147-막혔을-때-도착-판정과-복구-행동)을 다룹니다. 4장 18차시의 팔로 상자 밀기 |
| 3-1 | "집에 풀어놓으면 자동으로 신발장 정리" | 집 안 지도와 위치 찾기, 바닥의 물건 집기, 선반에 놓기 | [원고 11장 SLAM](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/11-slam.md), [13장 경로 계획](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/13-path-planning.md), [14장 내비게이션](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/14-navigation.md). 예시안 C(바닥 물건 줍기)와 예시안 A(선반에 놓기) |
| 3-2 | "심부름 기능 - 리모컨을 사람에게 가져다 주는 task 등" | 사람 찾기, 물건 건네기, 말로 받은 지시 알아듣기 | 교재 10장 사람 자세. [원고 19장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/19-foundation-models.md) 언어 지시(수업 전) |
| n | "빨래 정리 - 수건 접기 등" | 모양이 변하는 물건 다루기 | 아래 "알아 둘 것"을 봅니다 |

## 1단계에서 미리 해 둔 것

- 물건 위치를 월드 좌표계 기준으로 주고받습니다. 받침이 움직여도 인터페이스가 그대로입니다.
- 상태 머신은 작업 목표와 대기 자세 복귀를 요청하고, 팔 관절 각도 계산은 `arm`에 맡깁니다.
- 이동 바닥의 자리를 속도 명령(`cmd_vel`)으로 남겨 두었습니다.
- 팔을 편 채로는 이동하지 않는다는 규칙을 2단계 몫으로 적어 두었습니다.

자세한 내용은 architecture.md의 "뒤 단계를 막지 않으려고 고른 것" 절에 있습니다.

## 알아 둘 것

- **바퀴의 형식(2단계)**
  - 3륜, 4륜, 무한궤도를 고르는 일은 5일차의 개념 설계와 같은 방법으로 합니다.
  - 후보를 두세 개 놓고 요구사항으로 비교합니다.
  - 5일차 교안 16쪽은 통로 순찰 로봇의 후보로 차동 바퀴, 메카넘 휠, 사족 보행을 듭니다.
  - 교재 원고에는 차동 구동 로봇이 있고([14.1절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/14-navigation.md#141-차동-구동-바퀴-두-개로-움직이는-법)), 메카넘 휠은 14장에 한 번 나오며, 무한궤도는 나오지 않습니다.
  - 주제 선정 가이드라인은 하드웨어가 핵심인 주제를 피하라고 합니다. MuJoCo만으로는 검증되지 않기 때문입니다. 바퀴의 형식이 주제의 중심이 되면 이 경고에 걸립니다.
- **신발과 리모컨(3단계)**
  - 비교한 제품([Roborock Saros Z70](https://us.roborock.com/pages/roborock-saros-z70))의 제조사 페이지는 샌들을 현관 깔개 쪽으로 옮긴다고 안내하고 있습니다.
  - 해당 제품이 드는 무게는 300 g까지입니다. 3일차 교안 7쪽은 이 숫자의 근거를 설계 제약(얇은 몸을 유지해야 해서 팔이 작다)으로 취급하고 있습니다.
- **수건 접기(n단계)**
  - 주제 선정 가이드라인은 천과 액체 다루기를 연구 수준의 주제로 꼽고 피하라고 합니다. 제조사 페이지에 수건은 집어 옮기는 물건으로만 나옵니다.
  - [원고 21.9절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#219-더-나아가기-바꿔-볼-곳)은 모양이 제각각인 물건에는 집는 자세의 규칙이 맞지 않으므로 모방 학습([원고 18장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/18-imitation-learning.md))을 써 보라고 합니다.
- **난이도**: 주제 선정 가이드라인의 눈금으로
  - 1단계는 L2(감지 후 반응)입니다.
  - 뒤 단계로 갈수록 L3(학습)에 가까워집니다.
