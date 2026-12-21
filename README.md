# robo-cleaner: 책상 정리 로봇팔

MuJoCo에서 SO-101이 [빨강 블록 한 개를 집어 옮기는 실험](docs/mechanism.md)을 확인했습니다. 1–9일차 [산출물 목록](docs/register.md)과 [개발 기록](dev_log.md)에 실험과 설계의 진행 상황을 정리했습니다.

## 문서와 일차

표에서 각 일차에 만든 자료와 보완한 자료를 찾을 수 있습니다. 링크는 9일차까지의 변경을 반영한 문서로 연결됩니다. 기준이 바뀐 이유는 [개발 기록](dev_log.md)에 적었습니다.

| 일차 | 해당 일차의 산출물 | 이 저장소의 파일 |
| --- | --- | --- |
| 1 | docs/charter.md<br />docs/register.md<br />저장소 주소 | [charter.md](docs/charter.md)<br />[register.md](docs/register.md)<br />[Repository 주소](docs/register.md#repository) |
| 2 | docs/problem.md | [problem.md](docs/problem.md) |
| 3 | docs/requirements.md<br />tests/test_judge.py<br />src/judge.py | [requirements.md](docs/requirements.md)<br />[test_judge.py](tests/test_judge.py)<br />[judge.py](src/judge.py) |
| 4 | Scene과 스크린샷, 시스템 구조, 안전 개념 | [Scene 구성표](docs/scene.md), [desk_v0.xml](scenes/desk_v0.xml), [전체 그림](docs/img/scene_v0.png), [위 카메라 영상](docs/img/scene_v0_top.png)<br />[시스템 구조](docs/architecture.md), [안전 개념](docs/architecture.md#d08-안전-개념) |
| 5 | 기능 분해, 개념 설계, 개발 환경, 산출물 목록 | [기능 분해서](docs/functions.md), [기능 블록도](docs/img/function_blocks.svg), [개념 설계서](docs/concept.md), [개발 환경 명세](docs/env.md), [산출물 목록](docs/register.md) |
| 6 | 기구 설계, 모델과 확인 그림, 배치 조건, 개발 기록 | [기구 설계와 집기 실험](docs/mechanism.md), [모델 받기](docs/scene.md#모델-받기), [도달 확인 그림](docs/img/reach.png), [Scene 구성표](docs/scene.md), [개발 기록](dev_log.md) |
| 7 | 구동·전원, 센서, 부품표, 구동과 촬영 조건 | [구동과 전원 검토](docs/drive.md), [센서 설계](docs/sensors.md), [부품표](docs/bom.md), [Scene 구성표](docs/scene.md#구동과-촬영-조건), [대기 자세에서 본 블록](docs/img/scene_v0_top.png) |
| 8 | 동작 설계, 안전 개념 개정, 위험 목록 | [상태 전이와 시간](docs/behavior.md), [위험과 대책](docs/risk.md), [프로젝트 위험 목록](docs/plan.md) |
| 9 | 시스템 구조 개정, 테스트 목록, 개발 계획, 산출물 목록 | [시스템 구조](docs/architecture.md), [모듈과 함수](docs/software.md), [테스트와 추적표](docs/tests.md), [작업 순서와 완료 기준](docs/wbs.md), [산출물 목록](docs/register.md) |

### 교안과 파일 구성이 다른 곳

- 5일차 교안 21쪽의 예에서는 기능 블록도를 `docs/functions.png`로 저장합니다. 이 저장소에서는 [docs/img/function_blocks.svg](docs/img/function_blocks.svg)로 저장했습니다.
- 6일차에는 [Scene XML](scenes/desk_v0.xml)에서 SO-101을 불러옵니다. 교안의 `models/`에 해당하는 파일은 [설치 코드](scripts/fetch_model.py)로 `.menagerie/models/`에 받습니다. 이 제출 방식은 과정에 확인해야 합니다.
- 7일차에는 고정 배치와 XML을 유지하고 D07에 구동과 촬영 조건을 적었습니다. 4일차에 그린 위 카메라 영상에서 대기 자세의 시야를 볼 수 있습니다.
- 9일차에 정한 모듈 이름과 일정은 개발 계획입니다. 3일차 [판정 함수](src/judge.py)와 [부분 실험](docs/tests.md)은 실행할 수 있습니다. [아직 없는 것](#아직-없는-것)에 구현과 테스트가 남은 항목을 적었습니다.

[장기 구상](docs/roadmap.md)은 교안 밖의 아이디어입니다. Docker와 로컬 동기화 도구는 개발 환경을 갖추는 데 씁니다.

## Docker로 시작하기

WSL2 또는 Linux에서 Docker를 실행합니다. 저장소 루트에서 ROS 2 Lyrical, Python 3.15, MuJoCo와 SO-101 모델을 담은 이미지를 빌드합니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
bash scripts/docker.sh
```

검사가 끝나면 `PASS ROS 2 + MuJoCo`가 표시됩니다. 마지막 명령은 컨테이너의 셸을 엽니다.
[설치와 오프라인 실행 방법](docker/README.md)에서 Scene 그림 저장과 문제 해결 방법을 확인할 수 있습니다.
[배포한 v1 이미지](https://github.com/Kwangseok-Won/robo-cleaner/releases/tag/docker-lyrical-v1)는 `docker-lyrical-v1` 태그에서만 사용합니다.

## 무엇을 만드나

책상 위에 놓인 로봇팔이 흩어진 물건을 종류별 수납장에 집어 넣습니다.

MuJoCo로 시뮬레이션합니다.

팔은 [MuJoCo Menagerie의 SO-101](https://github.com/google-deepmind/mujoco_menagerie/tree/main/robotstudio_so101) 이고, 프로그램은 ROS 2 노드로 나눕니다.

구상한 여러 단계 가운데 1단계입니다.

## 1단계 범위

개발 단계 1만 끝까지 풀어 썼습니다
- 책상 위에 Robot Arm을 배치하여 Pick and Place.

MuJoCo + ROS 2 를 사용합니다.

[docs/architecture.md](docs/architecture.md) 에 ROS 2 노드 설계를 서술해 놓았습니다.

## 폴더

1일차 교안 15쪽의 뼈대를 따랐습니다.

![1일차 교안 15쪽](static/day1-page15.png)

| 폴더 | 들어 있는 것 |
| --- | --- |
| [scenes/](scenes/) | MuJoCo Scene XML<br />[desk_v0.xml](scenes/desk_v0.xml) (4일차 Scene v0)<br />팔은 `.menagerie/`에 받은 SO-101 모델을 붙여 읽습니다. |
| [src/](src/) | [robo_cleaner](src/robo_cleaner/) 패키지와 [judge.py](src/judge.py) 가 있습니다.<br />3일차 교안의 제출 경로에 맞춰 판정 함수는 패키지 옆에 두었습니다. |
| [tests/](tests/) | [test_judge.py](tests/test_judge.py) 에 3일차 판정 테스트가 9개 있습니다. [test_sync_main.py](tests/test_sync_main.py) 는 임시 저장소에서 로컬 동기화를 확인합니다. |
| [docs/](docs/) | [일차별 산출물](docs/register.md) |
| [docs/img/](docs/img/) | [Scene v0](docs/img/scene_v0.png), [위 카메라 영상](docs/img/scene_v0_top.png), [기능 블록도](docs/img/function_blocks.svg) |
| [static/](static/) | [팀 차터](docs/charter.md#참고한-교안), [산출물 목록](docs/register.md#참고한-교안), [문제 정의](docs/problem.md#참고한-교안), [요구사항](docs/requirements.md#참고한-교안), [Scene 구성표](docs/scene.md#참고한-교안) 에서 참고한 교안 그림 |
| [logs/](logs/) | 05 스테이지부터 실행 기록을 남깁니다. |
| [scripts/](scripts/) | 확인 도구 및 코드<ul><li>[fetch_model.py](scripts/fetch_model.py) Scene에서 읽을 SO-101 모델을 `.menagerie/`에 받습니다.</li><li>[check_scene.py](scripts/check_scene.py) 4일차 교안 15쪽의 확인 코드를 확장했습니다.<br />Scene을 [구성표](docs/scene.md) 와 견줍니다.</li><li>[render_scene.py](scripts/render_scene.py) [Scene 그림](docs/img/) 을 그립니다.</li><li>[check_reach.py](scripts/check_reach.py) 손끝이 목표 21곳에 닿는지 확인합니다.</li><li>[check_jaw_clearance.py](scripts/check_jaw_clearance.py) 턱 방향에 따른 카메라 받침과 위팔의 간섭을 확인합니다.</li><li>[pick_poc.py](scripts/pick_poc.py) 위치를 아는 빨강 블록 하나를 집어 옮깁니다.</li><li>[check_drive.py](scripts/check_drive.py) 목표 21곳의 정적 토크와 수평 자세의 토크를 비교합니다.</li><li>[check_sensors.py](scripts/check_sensors.py) 준비 자세와 대기 자세에서 각 블록의 윗면이 얼마나 보이는지 비교합니다.</li><li>[docker.sh](scripts/docker.sh) `robo-cleaner:lyrical` 이미지를 빌드하고 저장소를 `/src`에 연결합니다.<br />실행 중에는 네트워크를 끊습니다.</li><li>[sync_main.py](scripts/sync_main.py) [Windows 예약 작업](#windows에서-병합된-변경-자동으로-받기) 또는 로컬 Codex로 병합된 변경을 받습니다.</li></ul> |
| `.menagerie/` | 받은 로봇 모델은 [.gitignore](.gitignore) 로 제외합니다. |

* [pyproject.toml](pyproject.toml) 에서 Python 3.15 이상, MuJoCo 4.1.0 이상, mujoco-menagerie 2026.11.4 이상, [NumPy](https://numpy.org/) 2.5.5 이상을 지정했습니다.
* 개발 도구는 [pytest](https://pytest.org/) 와 [Ruff](https://docs.astral.sh/ruff/) 입니다.
* lint 규칙은 `[tool.ruff.lint]`에 있습니다.
* 테스트가 [src/judge.py](src/judge.py) 를 찾도록 `[tool.pytest.ini_options]`에 `pythonpath = ["src"]`를 두었습니다.

## 문제에서 개념까지 이어지는 줄

문서들은 번호로 이어집니다. 요구사항은 R, 확인 테스트는 T, 인터페이스는 원 번호, 안전 개념은 S, 기능은 F입니다. 같은 S 번호라도 D08은 안전 항목, D04는 상태 전이 테스트를 가리킵니다. 한 줄을 고치면 같은 줄의 다른 칸도 봅니다.

| D01 문제 정의서의 말 | D03 요구사항 | 확인 테스트 | D06 인터페이스 | D08 안전 개념 | 기능 | 개념 설계의 기준 |
| --- | --- | --- | --- | --- | --- | --- |
| "종류에 맞는 수납장에" | R-01 | T-01, T-02 | ①, ②, ③, ⑥, ⑧ | | F-01, F-02, F-04, F-06, F-07 | 기준으로 썼습니다 |
| "떨어뜨리지 않고" | R-02 | T-03 | ⑧ | S-02 | F-04, F-05, F-07 | |
| "2분 안에" | R-03 | T-04 | ③, ⑧ | S-04 | F-03, F-05, F-07 | 기준으로 썼습니다 |
| (실패해도 에피소드를 끝냄) | R-04 | T-05 | ④, ⑦, ⑨ | | F-08 | |
| (안전) | R-05 | T-06 | ③, ④, ⑤, ⑦, ⑧ | S-01, S-03 | F-09 | 기준으로 썼습니다 |
| (여러 에피소드의 기록) | R-06 | T-07 | ⑧, ⑨ | | F-10 | |
| "그대로 둡니다" | R-07 | T-08 | ②, ③, ⑧, ⑨ | S-05 | F-01, F-02, F-07 | |

(실패해도 에피소드를 끝냄), (안전), (여러 에피소드의 기록)은 문제 정의서에 글자 그대로는 없는 것입니다.

개념 설계는 R-01, R-03, R-05로 형태 후보 셋을 비교했고, 책상 위에 고정한 SO-101(관절 5개와 그리퍼)을 골랐습니다.

인터페이스 ①부터 ⑨까지는 [architecture.md](docs/architecture.md) 에서 ROS 2의 토픽, 서비스, 액션으로 이어집니다.

## 처음 한 번

```bash
git clone https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync
uv run robo-cleaner
uv run pytest -q tests
uv run ruff check .
uv run python scripts/fetch_model.py
uv run python scripts/check_scene.py
uv run python -m mujoco.viewer --mjcf=scenes/desk_v0.xml
```

`uv sync`부터 `uv run python scripts/check_scene.py`까지는 Windows 11, CPython 3.15.2, MuJoCo 4.1.0에서 돌려 보았습니다. `check_scene.py`는 `5 0.5`와 PASS 31줄을 찍었습니다.

* [출력값 `5 0.5`](docs/scene.md#확인-코드-기대값) 는 블록 5개와 질량의 합 0.5kg을 뜻합니다.

Scene을 준비했다면 6–7일차 실험을 화면 없이 실행할 수 있습니다. [테스트 목록](docs/tests.md)에 각 명령으로 확인하는 범위를 적었습니다.

```bash
uv run --locked python scripts/check_reach.py
uv run --locked python scripts/check_jaw_clearance.py
uv run --locked python scripts/pick_poc.py
uv run --locked python scripts/check_drive.py
uv run --locked python scripts/check_sensors.py
```

## Scene 그림

[Scene v0](docs/img/scene_v0.png) 와 [위 카메라 영상](docs/img/scene_v0_top.png) 은 [scripts/render_scene.py](scripts/render_scene.py) 로 그렸습니다. 아래 명령은 두 그림을 다시 그려 덮어씁니다.

```bash
uv run python scripts/render_scene.py
uv run python scripts/render_scene.py --key standby --camera top --width 640 --height 480 --out docs/img/scene_v0_top.png
```

다시 그리면 같은 Scene이라도 화소 값이 조금 달라질 수 있습니다.

## 아직 없는 것

- 카메라로 물건을 찾아 네 대상을 차례로 옮기는 제어기는 아직 없습니다. 한 블록 실험은 위치를 미리 알고 시작합니다.
- ROS 2 노드는 없습니다.
  - 노드는 [docs/architecture.md](docs/architecture.md)에 설계만 있습니다.
- 과정의 개발 환경 표를 아직 확인하지 못했습니다. [docs/env.md](docs/env.md)에는 5일차 교안 22쪽의 예시문과 이 저장소의 값을 나란히 적었습니다.
- [요구사항 테스트](docs/requirements.md#테스트) T-01–T-08은 미실시입니다.

## 다른 에이전트와 이어서 작업하기

Codex는 [AGENTS.md](AGENTS.md)를 읽고, Claude Code는 [CLAUDE.md](CLAUDE.md)에서 같은 지침을 불러옵니다. 다른 도구에서도 저장소 루트의 `AGENTS.md`를 먼저 읽으면 됩니다.

진행 중인 작업은 브랜치에 커밋해 GitHub에 올리고 PR 본문이나 댓글에 [인수인계 양식](AGENTS.md#인수인계)을 남깁니다. 다음 에이전트에게 PR 주소와 커밋 SHA를 전달합니다. 병합 후에는 최신 `main`에서 이어갑니다.

### Windows에서 병합된 변경 자동으로 받기

Windows 작업 스케줄러에 한 번 등록하면 **로그인 중 5분마다** GitHub의 `main`을 확인합니다. 노트북이 꺼져 있거나 오프라인이면 다시 연결된 뒤 다음 실행에서 받습니다. Codex와 VS Code를 닫아도 됩니다.

Git for Windows와 uv가 필요합니다. 이 저장소를 HTTPS로 복제한 폴더에서 `main`이 `origin/main`을 추적하는지 확인합니다. [동기화 코드](scripts/sync_main.py)를 검토한 뒤 그 폴더의 PowerShell에서 한 번 실행합니다.

```powershell
uv run --no-project --no-config --isolated --python 3.15 python -I -S scripts/sync_main.py --install-task
```

설치한 폴더 하나에만 적용합니다. 등록 직후 한 번 실행하고, 이후에는 `.git/robo-cleaner-scheduled.py`에 저장한 사본을 현재 사용자 권한으로 실행합니다. 원격에서 새 코드를 받아도 이 사본은 바뀌지 않습니다.

| 작업 중인 상태 | 처리 |
| --- | --- |
| `main`에서 원격과 다른 파일을 편집하고 아직 스테이징하지 않음 | 저장한 편집을 유지한 채 앞으로만 갱신합니다(fast-forward). |
| 같은 파일을 양쪽에서 변경했거나 새 파일이 로컬 경로와 겹침 | 파일을 덮어쓰지 않습니다. 겹침이 해소되면 다음 실행에서 다시 시도합니다. |
| 스테이징한 변경, 로컬 전용 커밋, 진행 중인 병합 또는 다른 브랜치 | 작업 중인 파일과 커밋을 유지합니다. 다시 갱신할 수 있을 때까지 기다립니다. |

로컬에서 자동으로 커밋하거나 push하지 않습니다. 편집기에서 아직 저장하지 않은 내용은 Git이 볼 수 없습니다. 오래 편집할 때는 작업 브랜치를 사용하세요.

- **결과 확인**은 `Get-Content .git/robo-cleaner-sync.log`로 합니다. 마지막 실행 시각과 결과 한 줄이 남습니다. `Local sync skipped`가 계속 나오면 `git status -sb`와 `git log --oneline origin/main..HEAD`로 보류 사유를 확인합니다.
- **일시 중지·재개**는 작업 스케줄러 라이브러리에서 `robo-cleaner-main-sync`를 찾아 사용 안 함 또는 사용을 선택합니다.
- **제거**하려면 해당 작업을 삭제한 뒤 `.git/robo-cleaner-scheduled.py`와 `.git/robo-cleaner-sync.log`만 지웁니다. 설치 코드를 바꾸거나 Python 또는 Git 설치 경로를 바꾼 경우에도 제거한 뒤 다시 등록합니다.

### 로컬 Codex를 열 때만 받기

Windows 예약 작업을 쓴다면 이 설정은 생략합니다. 이미 아래 훅을 사용한다면 Codex CLI의 `/hooks`에서 이 저장소의 동기화 훅을 꺼도 됩니다.

클라우드 환경을 게시하면 새 클라우드 작업에서 그 설정을 쓸 수 있습니다. 노트북의 작업 폴더는 GitHub의 `main`을 통해 갱신합니다. 대화 내역과 커밋하지 않은 파일은 전송하지 않습니다.

1. Git, uv, Python 3.15가 있는 노트북에서 편집한 파일을 저장합니다. HTTPS로 복제한 저장소 루트를 VS Code의 로컬 Codex나 Codex CLI에서 엽니다.
2. 아래 문장을 한 번 보냅니다.

   > 기존 작업을 보존하면서 main을 origin/main까지 fast-forward로만 갱신해 줘. 새 AGENTS.md를 다시 읽고 로컬 동기화를 설정한 뒤 LF와 Git 상태를 확인해 줘.

3. 다음 실행 때 Codex CLI의 `/hooks`에서 이 저장소의 [SessionStart 명령](.codex/hooks.json)을 확인하고 신뢰할지 선택합니다. [Codex 훅 안내](https://developers.openai.com/codex/hooks/)에 따라 명령이 바뀌면 다시 검토합니다. 같은 메뉴에서 끌 수 있습니다.

훅을 허용하면 로컬 세션을 시작하거나 재개할 때 병합된 커밋을 받습니다. 훅을 지원하지 않는 VS Code 확장에서는 로컬 Codex에 ‘작업 전에 동기화해 줘’라고 요청하면 [설치한 사본](AGENTS.md#로컬-동기화)을 사용합니다. 편집한 추적 파일, 로컬 전용 커밋, 새 파일과 겹치는 경로가 있으면 갱신을 건너뜁니다. 작업 브랜치도 그대로 둡니다.

텍스트는 Git과 편집기에서 LF로 저장합니다. 처음 설정할 때 기존 CRLF 파일은 줄바꿈을 바꾼 결과가 Git에 저장된 내용과 같을 때만 변환합니다. PNG와 미추적 파일은 변환 대상에서 제외합니다.
