# robo-cleaner: 책상 정리 로봇팔

ROS 2의 처음 세 스텝을 수업의 컨테이너에서 돌려 보고 그 결과를 더했습니다.

프로젝트 1일차부터 4일차까지의 산출물을 이 프로젝트(robo-cleaner)에 맞춰 써 둔 것입니다.

## 무엇을 만드나

책상 위에 놓인 로봇팔이 흩어진 물건을 종류별 수납장에 집어 넣습니다.

MuJoCo로 시뮬레이션합니다.

팔은 MuJoCo Menagerie의 SO-101이고, 프로그램은 ROS 2 노드로 나눕니다.

학습자가 구상한 여러 단계 가운데 1단계입니다.

## 이 초안이 정한 범위

개발 단계 1만 끝까지 풀어 썼습니다
- 책상 위에 Robot Arm을 배치하여 Pick and Place.

MuJoCo + ROS 2 를 사용합니다.

[docs/architecture.md](docs/architecture.md)에 ROS 2 노드 설계를 서술해 놓았습니다.

설계의 처음 세 스텝을 컨테이너에서 노드 둘(`simulator`, `arm`의 첫 판)을 통해 실행했습니다.

## 폴더

1일차 교안 15쪽의 뼈대를 따랐습니다.

| 폴더 | 들어 있는 것 |
| --- | --- |
| `scenes/` | MuJoCo 장면 XML. `desk_v0.xml`(4일차 Scene v0). 팔은 `.menagerie/`에 받은 SO-101 모델을 붙여 읽습니다 |
| `src/` | 로봇 프로그램. 패키지 `robo_cleaner`(인사말을 찍는 `main()`)와 판정 함수 `judge.py`가 있습니다. `judge.py`는 3일차 교안이 `src/judge.py`로 내라고 해서 패키지 옆에 한 파일로 두었습니다 |
| `tests/` | 테스트. `test_judge.py`(3일차 판정 테스트 9개) |
| `docs/` | 산출물 문서 |
| `logs/` | 실행 기록(05 스테이지부터). 지금은 비어 있습니다 |
| `.menagerie/` | 받은 로봇 모델. 커밋하지 않습니다(`.gitignore`) |

* 프로젝트 이름은 robo-cleaner이고 Python 3.14 이상, MuJoCo 4.0.1 이상, mujoco-menagerie 2026.11.4 이상, numpy 2.5.5 이상을 씁니다.
* 개발 도구는 pytest와 ruff입니다.
* 린트 규칙은 `pyproject.toml`의 `[tool.ruff.lint]`에 있습니다.
* 테스트가 `src/judge.py`를 찾도록 `[tool.pytest.ini_options]`에 `pythonpath = ["src"]`를 두었습니다.

## 문서와 일차

| 일차 | 교안이 내라는 것 | 이 저장소의 파일 |
| --- | --- | --- |
| 1 | docs/charter.md, docs/register.md, 저장소 주소 | [charter.md](docs/charter.md), [register.md](docs/register.md). 저장소 주소는 register.md의 맨 아래 |
| 2 | docs/problem.md | [problem.md](docs/problem.md) |
| 3 | docs/requirements.md, tests/test_judge.py, src/judge.py | [requirements.md](docs/requirements.md), `tests/test_judge.py`, `src/judge.py` |
| 4 | docs/scene.md, scenes/*.xml과 스크린샷, docs/architecture.md | [scene.md](docs/scene.md), `scenes/desk_v0.xml`, `docs/img/scene_v0.png`, [architecture.md](docs/architecture.md) |
| 5 | docs/functions.md, docs/concept.md, docs/env.md, docs/register.md | [functions.md](docs/functions.md), [concept.md](docs/concept.md), [env.md](docs/env.md), register.md |

교안에 없는 문서가 있습니다. [roadmap.md](docs/roadmap.md)는 뒤 단계의 윤곽입니다.

## 문제에서 개념까지 이어지는 줄

문서들은 번호로 이어집니다. 요구사항은 R, 확인 테스트는 T, 인터페이스는 원 번호, 안전 개념은 S, 기능은 F입니다. 한 줄을 고치면 같은 줄의 다른 칸도 봅니다.

| D01 문제 정의서의 말 | D03 요구사항 | 확인 테스트 | D06 인터페이스 | D08 안전 개념 | 기능 | 개념 설계의 기준 |
| --- | --- | --- | --- | --- | --- | --- |
| "종류에 맞는 수납장에" | R-01 | T-01, T-02 | ①, ②, ③, ⑥, ⑧ | | F-01, F-02, F-04, F-06, F-07 | 기준으로 썼습니다 |
| "떨어뜨리지 않고" | R-02 | T-03 | ⑧ | S-02 | F-04, F-05, F-07 | |
| "2분 안에" | R-03 | T-04 | ③, ⑧ | S-04 | F-03, F-05 | 기준으로 썼습니다 |
| (실패해도 episode를 끝냄) | R-04 | T-05 | ④, ⑦ | | F-08 | |
| (안전) | R-05 | T-06 | ⑤, ⑦ | S-01, S-03 | F-09 | 기준으로 썼습니다 |
| (여러 episode의 기록) | R-06 | T-07 | ⑨ | | F-10 | |
| "그대로 둡니다" | R-07 | T-08 | ②, ⑧ | S-05 | F-01, F-02, F-07 | |

(실패해도 episode를 끝냄), (안전), (여러 episode의 기록)은 문제 정의서에 글자 그대로는 없는 것입니다.

개념 설계는 R-01, R-03, R-05로 형태 후보 셋을 비교했고, 책상 위에 고정한 SO-101(관절 5개와 그리퍼)을 골랐습니다.

인터페이스 ①부터 ⑨까지는 architecture.md에서 ROS 2의 토픽, 서비스, 액션으로 이어집니다.

## 처음 한 번

```bash
git clone https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync
uv run robo-cleaner
uv run pytest -q tests
uv run ruff check .
uv run python -m mujoco.viewer --mjcf=scenes/desk_v0.xml
```

`uv sync`부터 `uv run ruff check .`까지는 Windows 11, MuJoCo 4.0.1에서 돌려 보았습니다. 파이썬은 CPython 3.14.10과 3.15.2 두 가지로 했고 출력이 같았습니다.

## 아직 없는 것

- 프로젝트의 제어기가 없습니다. 인식, 상태 기계, 이동은 04 Development 스테이지의 일입니다.
- ROS 2 노드는 둘뿐입니다.
  - `simulator`와 `arm`의 첫 버전이 컨테이너에서 실행됩니다.
    - [docs/architecture.md](docs/architecture.md)의 "처음 세 스텝"
  - `MoveArm` 액션과 인식, 상태 기계, 판정, 기록의 노드는 없습니다.
- D04(요구사항 추적표)와 D05(계획·WBS·위험 목록)는 쓰지 않았습니다. 1일차 교안 3쪽은 둘을 5일차 몫으로 적었지만, 5일차 교안 3쪽과 5일차 교안 8쪽은 위험 목록을 8일차에, 시험 목록과 상세 WBS를 9일차에 둡니다.