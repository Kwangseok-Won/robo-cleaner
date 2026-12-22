# 구조 대응표: 책상 정리 로봇팔

04 Development · 10일차 · 개발·QA 작성 · 팀 전원 검토 · 상태 작성 · v0.2 · 관련 R-01–R-07

[시스템 구조 D06](architecture.md) · [모듈과 함수](software.md#모듈과-함수) · [동작 설계](behavior.md) · [테스트 목록 D04](tests.md) · [명세 양식](spec/_template.md)

**9일차까지의 설계를 저장소의 어느 폴더에 둘지 정한 표입니다.**

10일차 교안 8쪽의 표준 구조와 11쪽의 순서를 따랐습니다. 새로 설계한 내용은 없습니다.

지금 있는 코드는 판정 함수와 실행 명령의 틀뿐입니다. "예정"이라고 적은 파일은 명세를 승인한 뒤에 만듭니다.

## ① 블록 → 층 → 폴더

[D06 다이어그램](architecture.md#다이어그램)의 블록을 여섯 층으로 나누고 [모듈 표](software.md#모듈과-함수)의 파일을 넣었습니다. 자리는 `src/robo_cleaner/` 아래입니다.

| 블록 | 층 | 자리 | 함수 | 지금 |
| --- | --- | --- | --- | --- |
| 인식 `perception` | 감지 | `perception/perception.py` | 카메라 보정(이름 미정), `detect`, `track` | 예정 |
| 상태 머신 `task` | 판단 | `decision/fsm.py` | `next_state` | 예정 |
| 이동·그리퍼 `arm` | 행동 | `control/arm.py` | `plan`, `control` | 예정 |
| 안전 감시 | 안전 | `safety/safety.py` | `in_workspace`, `watchdog` | 예정 |
| 판정 `episode_judge` | 기록 | `logging/episode_judge.py`<br />[`logging/judge.py`](../src/robo_cleaner/logging/judge.py) | `observe`, `finish`<br />`judge_episode` | 예정<br />있음 |
| 로그 `logger` | 기록 | `logging/logger.py` | `write_event`, `write_result` | 예정 |
| 시뮬레이터 `simulator`<br />(카메라와 관절 센서 포함) | 연결 | `io/sim.py` | `reset`, `advance`, `capture` | 예정 |

안전 감시는 다이어그램에 따로 그리지 않았습니다. [D06](architecture.md#코어가-주고받을-값)에서 `arm`과 `simulator`가 함께 쓰는 함수로 정했습니다.

## ② 다른 설계 문서 → 저장소 자리

| 설계 문서의 것 | 자리 | 지금 |
| --- | --- | --- |
| [기구](mechanism.md): SO-101 | [`models/`](../models/README.md) | 받는 방법만 적음 |
| 4일차 [Scene](scene.md) | [`scenes/desk_v0.xml`](../scenes/desk_v0.xml) | 있음 |
| 숫자: 작업 영역, 제어 주기, 상태별 시간, 촬영 크기, 배치 범위, 블록과 수납장의 크기, 책상 윗면의 높이, 마커 카드의 크기, 대기 자세의 관절각 | [`config/robo_cleaner.toml`](../config/robo_cleaner.toml) | 있음 |
| 숫자를 읽는 코드 | `src/robo_cleaner/config.py` | 예정 |
| 상태 머신의 시작점 | [`src/robo_cleaner/run.py`](../src/robo_cleaner/run.py) | 틀만 있음 |
| [모듈 표](software.md#모듈과-함수)의 파일 하나 | `docs/spec/<모듈>.md` | [양식](spec/_template.md)만 있음 |
| [인터페이스 표](architecture.md#인터페이스-표)의 데이터와 단위 | 그 명세의 "함수" 칸 | 양식만 있음 |
| 단위 테스트 U | `tests/unit/` | U-01 |
| 전이 테스트 S | `tests/fsm/` | 비어 있음 |
| 통합 테스트 I | `tests/integration/` | 비어 있음, 11일차 |
| 시스템 테스트 T와 조건 테스트 C | `tests/system/` | 비어 있음, 12일차 |
| 개발 기록 | [`docs/dev_log.md`](dev_log.md) | 있음 |
| 실행할 때 생기는 기록 | `logs/`, `results/` | git에서 제외 |

설정 파일에는 문서가 제어기의 값으로 정했거나 잠정으로 제안한 숫자만 옮겼습니다. 한 블록 실험에만 쓴 값과 [아직 정하지 못한 값](architecture.md#정하지-못한-것)은 넣지 않았습니다. 촬영 크기만은 첫 후보인 640×480픽셀을 잠정으로 넣었습니다.

## 층 규칙

10일차 교안 7쪽의 규칙을 이 프로젝트에 맞춰 적었습니다.

- 층을 건너뛰지 않습니다. 감지는 행동을 부르지 않고 판단만 행동을 부릅니다.
  - [D06](architecture.md#다이어그램)에는 예외가 둘 있습니다. 판단은 `io/sim.py`에 촬영을 직접 요청하고(①), 명령이 끊겨 멈췄다는 알림도 `io/sim.py`에서 직접 받습니다(⑧).
- `mujoco`는 `io/`에서만 가져옵니다. 사진도 `io/sim.py`의 `capture()`가 찍어 감지에 넘깁니다.
- 블록과 수납장의 실제 좌표(⑧)는 기록 층의 판정기에만 보냅니다. 감지·판단·행동은 이 좌표도, Scene 파일에 적힌 블록·수납장·카메라의 위치도 읽지 않습니다.
- 실물 로봇으로 옮길 때는 `io/`만 바꿉니다. 그래서 `io/`는 판정용 ⑧을 빼면 영상, 관절 상태, 시각, 정지 알림처럼 실물에서도 얻을 수 있는 값만 넘깁니다.

층 이름 `logging`과 `io`는 파이썬 표준 모듈과 같습니다.

- `uv run --locked robo-cleaner`로 실행하면 서로 섞이지 않습니다.
- `python src/robo_cleaner/run.py`처럼 파일을 직접 실행하면 이 폴더가 표준 `logging`을 가립니다.
  - 지금의 `run.py`는 가져오는 모듈이 없어 조용히 끝납니다. 표준 `logging`이나 이를 쓰는 `asyncio`를 가져오면 오류가 납니다.

## 교안과 다르게 둔 것

| 교안 | 이 저장소 | 이유 |
| --- | --- | --- |
| 모델 폴더를 `models/`에 그대로 둠(10쪽) | `scripts/fetch_model.py`가 `.menagerie/`에 받음 | 4일차부터 원본을 내려받아 씁니다. Docker도 이 폴더에 모델을 연결합니다. |
| 로봇과 Scene을 `io/sim.py`에서 합침(10쪽) | `desk_v0.xml`이 `<model>`과 `<attach>`로 붙임 | 교안의 오류는 `include`로 엮을 때 생깁니다. 이 방식은 Scene 검사 31개를 통과했습니다. |

- 설치·동기화 도구의 테스트 두 개는 로봇의 테스트가 아니어서 `tests/` 바로 아래에 뒀습니다.
- `docker/`, `static/`은 교안의 구조에 없지만 그대로 뒀습니다.

## 아직 정하지 않은 것

- `arm`은 경로를 계산할 때, `perception`은 보정할 때와 팔이 가린 곳을 계산할 때 팔의 치수와 모양을 씁니다. 둘 다 [모델에서 읽기로](architecture.md#시뮬레이션과-시간) 했습니다. `mujoco`를 `io/`에서만 쓰려면 `io/sim.py`가 이 값을 읽어 넘겨야 합니다. 세 모듈의 명세에서 정합니다.
- 카메라 보정은 에피소드와 따로 한 번 실행합니다. 팔을 16가지 자세로 움직이고 사진과 함께 관절각을 읽어야 하므로 감지 층 혼자서는 할 수 없습니다. 실행하는 명령, 팔을 움직이는 방법, 책상 마커의 좌표를 저장할 파일은 `perception.py`, `arm.py`, `sim.py`의 명세에서 함께 정합니다.
- ROS 2 노드를 둘 폴더는 교안에 없습니다. [W07](wbs.md#무엇이-끝나면-다음-작업을-시작하나)에서 정합니다.
- 교안은 `results/`에 무엇을 둘지 적지 않았습니다. 에피소드 결과는 [R-06의 테스트](tests.md#요구사항별로-남은-테스트)가 확인하는 `logs/results.csv`에 쓰고, `results/`의 쓰임은 12일차에 정합니다.
