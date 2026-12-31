# 개발 환경 명세: 책상 정리 로봇팔

03 Design · 10일차 개정 · 15일차 · 개발 작성 · 개인 검토 · 상태 작성 · v0.22

양식은 5일차 교안 22쪽의 예시문을 따랐습니다.

![5일차 교안 22쪽의 예시문](../static/day5-page22.png "5일차 교안 22쪽의 예시문")

예시문의 머리말은 아래와 같습니다.

> 03 Design · 과정에서 정한 환경 · 모든 설계·개발은 이 환경을 기준으로 한다

교안은 이 문서에 과정에서 준 표를 그대로 넣으라고 합니다(5일차 교안 11쪽).

![5일차 교안 11쪽의 예시문](../static/day5-page11.png "5일차 교안 11쪽의 예시문")

| 항목 | 이 저장소 |
| --- | --- |
| 운영 체제 | v1.0은 Linux에서 [설치하고](../README.md#처음-한-번) 평가했습니다. Windows 11에서는 [11일차의 코드](integration.md#전체-테스트에서-재현된-문제)까지 돌려 보았습니다.<br />Linux에서는 `--locked`를 붙인 [AGENTS.md](../AGENTS.md)의 명령으로 검사합니다 |
| 파이썬 환경 | uv. Python 3.15입니다(`.python-version`).<br />`pyproject.toml`은 3.15 이상을 적습니다.<br />강의 예제(vol3)의 `pyproject.toml`과 다릅니다. |
| 시뮬레이터 | MuJoCo 4.1.0입니다(`uv.lock`).<br />ROS 2 Lyrical을 씁니다. |
| 주요 라이브러리 | numpy 2.5.5, opencv-python-headless 5.1.0.95입니다(`uv.lock`).<br />MuJoCo와 이 두 라이브러리는 `pyproject.toml`에도 정확한 버전으로 적습니다(10일차 교안 15쪽). 시뮬레이션의 수치가 버전에 따라 달라질 수 있습니다.<br />OpenCV는 10일차에 더했습니다. 마커를 읽고 사진에서 물건을 찾는 데 씁니다.<br />matplotlib과 scipy는 프로젝트의 uv 환경에 없습니다.<br />Docker 이미지에서 ROS 2가 쓰는 Python 3.14에는 numpy와 scipy가 들어 있습니다([docker/Dockerfile](../docker/Dockerfile), [docker/README.md](../docker/README.md)).<br />개발 도구는 pytest 9.2.0, ruff 0.17.8, [Playwright](https://playwright.dev/python/docs/intro) 1.66.1과 pytest-playwright 0.10.0입니다. 시뮬레이션에는 쓰지 않으므로 `dev` 그룹에 둡니다. Playwright는 [로봇과 실행 로그 화면을 함께 돌리는 테스트](../tests/integration/test_live_log.py)에 씁니다. 처음 한 번 `uv run --locked playwright install chromium`으로 브라우저를 받습니다. markdown-it-py 4.4.0은 [설치 가이드를 인쇄](../scripts/print_installation.py)할 때, openpyxl 3.1.5는 [카메라 조합표](bin_views.md#과제와-광량별-카메라-배치)를 읽고 쓸 때 씁니다 |
| 모델 파일 | MJCF. SO-101 모델은 [`models/robotstudio_so101/`](../models/README.md)에, [실험별 작업 환경](scene.md#실험별-배치)은 `scenes/`에 있습니다. [table.xml](../scenes/table.xml)은 공통 탁자와 바닥입니다.<br />둘을 합친 Scene은 MuJoCo 4.1.0에서 검사했습니다(`scripts/check_scene.py`) |
| 웹 비교 화면 | Node.js 20 이상입니다. 자동 검사는 24.22.3으로 합니다.<br />MuJoCo WebAssembly, Three.js, Observable Plot, D3와 Playwright는 [package.json](../web/compare/package.json)에 정확한 버전으로 적습니다 |
| [에피소드를 파일로 만드는 스크립트](monitoring.md#한-에피소드를-파일-하나로-만들기) | viser 1.1.1, mjviser 0.0.17과 MuJoCo 4.1.0입니다. 버전은 [스크립트](../scripts/draw_episode.py)의 첫머리에 적고, 받을 날짜도 12월 30일로 고정했습니다. uv가 실행할 때 환경을 따로 만듭니다. `uv.lock`에는 없습니다 |
| [웹 화면](web_pages.md) | Node.js 20.19 이상이나 22.12 이상입니다. 자동 검사는 24.22.3으로 합니다.<br />React, React Three Fiber, react-three-rapier, Three.js, Floating UI, D3, CodeMirror, Monaco Editor, xterm.js, Vite와 Playwright는 [package.json](../web/pages/package.json)에 정확한 버전으로 적습니다.<br />MuJoCo WebAssembly 4.1.0은 개발 서버에서만 쓰므로 `devDependencies`에 둡니다. 로봇의 MuJoCo와 버전이 같아야 저장한 모델을 읽습니다 |
| 코드 작성 | AI 코딩 에이전트. 작업 지침은 [AGENTS.md](../AGENTS.md)에 있습니다 |
| 저장소 | https://github.com/Kwangseok-Won/robo-cleaner |

## ROS 2

- ROS 2 없이 도는 코어(core), 테스트, 확인 코드는 예시문과 같은 방식(uv)으로 돕니다.
- [판정 서비스 실험](architecture.md#판정-서비스-실험)은 ROS 2의 `task`, `episode_judge`, `logger` 세 노드로 종료 요청과 결과를 주고받습니다.
- ROS 2의 실행 환경은 Docker 이미지로 준비합니다([docker/README.md](../docker/README.md)).
  - 이미지 안에서 ROS 2 Lyrical은 Ubuntu의 Python 3.14를 쓰고, 프로젝트는 별도의 Python 3.15 환경을 씁니다.
  - [Dockerfile](../docker/Dockerfile)은 `colcon`으로 [JudgeEpisode.srv](../ros2/robo_cleaner_interfaces/srv/JudgeEpisode.srv)를 빌드하고 설치 결과만 `/opt/robo-cleaner/interfaces`에 복사합니다. 컨테이너 시작 시 ROS 2와 이 패키지의 환경 설정을 순서대로 불러옵니다.
  - WSL에서 저장소 루트로 이동해 `bash scripts/docker.sh build` 후 `bash scripts/docker.sh judge`를 실행합니다. [실행 안내](../docker/README.md#ros-2-판정-서비스-검증)
- 지금 이미지에서 ROS 2의 파이썬 라이브러리 [`rclpy`](https://index.ros.org/p/rclpy/#rolling)는 Ubuntu의 Python 3.14에만 있습니다.
  - MuJoCo는 uv가 만든 프로젝트의 Python 3.15 환경에만 있습니다.
  - D06의 `simulator` 노드는 ROS 2 노드이면서 `mj_step`을 부릅니다. 그래서 한 프로그램에서 둘을 함께 써야 합니다.
  - D06의 `perception` 노드도 ROS 2 노드이면서 OpenCV를 씁니다. OpenCV도 프로젝트의 Python 3.15 환경에만 있습니다.
  - D06이 `objects`에 쓰려는 `vision_msgs`도 이 이미지에는 없습니다.
  - 이번 실험은 두 Python 프로세스를 파이프로 연결합니다. `simulator`·`perception`을 포함한 전체 노드의 실행 환경은 W07에서 정합니다.

## 검토

교안의 검토 방법입니다.

> 버전 숫자가 같은가

이 검토는 과정에서 준 표와 이 문서의 버전 숫자를 견주는 일로 봅니다.

과정의 표를 확인할 때까지는 PC마다 아래 명령을 돌려 뒤의 두 숫자가 이 문서의 숫자와 같은지 봅니다.

```bash
uv run --locked python -c "import sys, mujoco, numpy; print(sys.version.split()[0], mujoco.__version__, numpy.__version__)"
```

- 뒤의 두 숫자는 `uv.lock`이 잠근 값이므로 `4.1.0 2.5.5`입니다.
- 첫 숫자는 그 PC에 설치된 Python의 버전이고 3.15로 시작합니다.
  - `.python-version`은 3.15까지만 정하므로 그 뒤의 숫자는 PC마다 다를 수 있습니다.
  - README의 기록은 CPython 3.15.2입니다.

## 설계 초기에 적어 두는 이유

5일차 교안 22쪽의 설명입니다.

> 모델 파일 문법, 함수의 입력·출력 형식, 테스트 실행 방법이 모두 이 환경을 따른다. 에이전트에게 일을 맡길 때도 이 표를 함께 준다.

![5일차 교안 22쪽](../static/day5-page22.png "5일차 교안 22쪽")
