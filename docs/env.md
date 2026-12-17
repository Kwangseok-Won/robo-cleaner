# 개발 환경 명세: 책상 정리 로봇팔

03 Design · 개발 작성 · 검토 미정 · 상태 작성 · v0.2

양식은 5일차 교안 22쪽의 예시문을 따랐습니다. 예시문의 머리말은 아래와 같습니다.

> 03 Design · 과정에서 정한 환경 · 모든 설계·개발은 이 환경을 기준으로 한다

교안은 이 문서에 과정에서 준 표를 그대로 넣으라고 합니다(5일차 교안 11쪽). 5일차 교안 22쪽의 표가 그 표인지는 아직 확인하지 못했습니다. 그 쪽 맨 아래의 꼬리말이 "숫자는 설명용 가상의 값"이라고 적어서 예시문으로 읽었습니다. 그래서 "5일차 교안 22쪽의 예시문" 열에는 예시문을, "이 저장소" 열에는 이 저장소의 값을 나란히 적었습니다. 과정의 표를 확인하면 예시문 열을 그 표의 값으로 바꾸고, 이 저장소 열을 그에 맞춥니다.

| 항목 | 5일차 교안 22쪽의 예시문 | 이 저장소 |
| --- | --- | --- |
| 운영 체제 | Windows (강의실 PC) | Windows 11에서 돌려 보았습니다([README의 "처음 한 번"](../README.md#처음-한-번)).<br />Linux에서는 `--locked`를 붙인 [AGENTS.md](../AGENTS.md)의 명령으로 검사합니다 |
| 파이썬 환경 | uv, 강의 예제(vol3)와 같은 pyproject | uv. Python 3.15입니다(`.python-version`).<br />`pyproject.toml`은 3.15 이상을 적습니다. 강의 예제(vol3)의 `pyproject.toml`과 다릅니다(아래 "두 열이 다른 까닭") |
| 시뮬레이터 | MuJoCo 3.17.0 (ROS 는 쓰지 않는다) | MuJoCo 4.1.0입니다(`uv.lock`).<br />ROS 2 Lyrical을 씁니다. 예시문과 다릅니다 |
| 주요 라이브러리 | numpy 2.5.4, matplotlib 3.11.2, scipy 1.18.1 | numpy 2.5.5, mujoco-menagerie 2026.11.4입니다(`uv.lock`).<br />matplotlib과 scipy는 프로젝트의 uv 환경에 없습니다.<br />Docker 이미지에서 ROS 2가 쓰는 Python 3.14에는 numpy와 scipy가 들어 있습니다([docker/Dockerfile](../docker/Dockerfile), [docker/README.md](../docker/README.md)).<br />개발 도구는 pytest 9.2.0과 ruff 0.17.6입니다 |
| 모델 파일 | MJCF (MuJoCo 3.17 문법) | MJCF. `scenes/desk_v0.xml`이 SO-101 모델(`robotstudio_so101`의 `so101.xml`)을 붙여 읽습니다.<br />이 Scene은 MuJoCo 4.1.0에서 검사했습니다(`scripts/check_scene.py`) |
| 코드 작성 | [과정에서 정한 AI 코딩 에이전트] | AI 코딩 에이전트. 작업 지침은 [AGENTS.md](../AGENTS.md)에 있습니다 |
| 저장소 | GitHub, 팀마다 하나 | https://github.com/Kwangseok-Won/robo-cleaner |

## 예시문과 다른 선택: ROS 2

5일차 교안 22쪽의 예시문은 시뮬레이터 줄에 "ROS 는 쓰지 않는다"고 적습니다. 이 프로젝트는 ROS 2를 씁니다.

5일차 교안 22쪽은 예시문의 표가 "세 팀 공통"이라고 적습니다. ROS 2를 쓰는 것에는 강사의 동의를 받았습니다. 2026-12-01에 확인한 내용입니다.

- ROS 2 없이 도는 코어(core), 테스트, 확인 코드는 예시문과 같은 방식(uv)으로 돕니다.
- ROS 2 노드(node)는 설계 단계입니다([D06 시스템 구조](architecture.md)).
- ROS 2의 실행 환경은 Docker 이미지로 준비합니다([docker/README.md](../docker/README.md)). 이미지 안에서 ROS 2 Lyrical은 Ubuntu의 Python 3.14를 쓰고, 프로젝트는 별도의 Python 3.15 환경을 씁니다.
- 지금 이미지에서 ROS 2의 파이썬 라이브러리 `rclpy`는 Ubuntu의 Python 3.14에만 있습니다. MuJoCo는 uv가 만든 환경(프로젝트와 자습서의 환경)에만 있습니다. D06의 `simulator` 노드는 ROS 2 노드이면서 `mj_step`을 부릅니다. 그래서 한 프로그램에서 둘을 함께 써야 합니다. D06이 `objects`에 쓰려는 `vision_msgs`도 이 이미지에는 없습니다. 노드를 만들기 전에 D06의 설계와 이 이미지의 차이를 어떻게 풀지 정합니다.

## 두 열이 다른 까닭

- 5일차 교안 22쪽은 쪽 맨 아래의 꼬리말에 "숫자는 설명용 가상의 값"이라고 적습니다.
- 그 숫자는 [교재 원고 1장](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/01-what-is-a-robot.md)이 예제를 돌린 버전(MuJoCo 3.17.0, numpy 2.5.4, matplotlib 3.11.2, scipy 1.18.1)과 같습니다. 원고의 파이썬은 3.12.10입니다.
- 예시문의 파이썬 환경 줄에 있는 강의 예제(vol3)는 교재의 예제 폴더(`examples/vol3`)로 읽었습니다. 그 폴더의 [`pyproject.toml`](https://github.com/Kwangseok-Won/python-book/blob/main/examples/vol3/pyproject.toml)도 이 네 버전을 그대로 고정합니다. 그 파이썬은 3.12입니다. 이 저장소의 `pyproject.toml`은 그것과 다릅니다.
- 4일차 교안 15쪽은 확인 코드를 MuJoCo 4.0.1에서 돌렸다고 적습니다.
- 이 저장소의 `pyproject.toml`은 MuJoCo 4.1.0 이상, numpy 2.5.5 이상, mujoco-menagerie 2026.11.4 이상을 적습니다. `uv.lock`이 잠근 버전은 MuJoCo 4.1.0, numpy 2.5.5, mujoco-menagerie 2026.11.4입니다.
- mujoco-menagerie는 로봇 모델을 처음 쓸 때 내려받는 패키지입니다. `scripts/fetch_model.py`가 SO-101 모델을 `.menagerie/`에 받습니다. 그리고 받은 파일을 내려받을 때 기록해 둔 해시값(digest)과 견줍니다.

## 자습서의 환경

[자습서](../tutorials/README.md)는 별도의 uv 프로젝트 둘을 더 씁니다. 버전은 [자습서 목차의 "다음 장 준비"](../tutorials/README.md#다음-장-준비)에 있습니다.

프로젝트의 코드와 테스트는 위 표의 환경만 씁니다.

## 검토

교안의 검토 방법입니다(5일차 교안 11쪽).

> 버전 숫자가 같은가

이 검토는 과정에서 준 표와 이 문서의 버전 숫자를 견주는 일로 봅니다. 과정의 표를 아직 확인하지 못해서 이 검토는 하지 못했습니다. 5일차 교안 22쪽은 제목에 "세 팀 공통"이라고 적고, 쪽 맨 아래의 꼬리말에 "숫자는 설명용 가상의 값"이라고 적습니다. 그 쪽의 표를 과정에서 준 표로 볼지는 강사에게 묻습니다.

그때까지는 PC마다 아래 명령을 돌려 뒤의 두 숫자가 이 문서의 숫자와 같은지 봅니다.

```bash
uv run --locked python -c "import sys, mujoco, numpy; print(sys.version.split()[0], mujoco.__version__, numpy.__version__)"
```

뒤의 두 숫자는 `uv.lock`이 잠근 값이므로 `4.1.0 2.5.5`입니다. 첫 숫자는 그 PC에 설치된 Python의 버전이고 3.15로 시작합니다. `.python-version`은 3.15까지만 정하므로 그 뒤의 숫자는 PC마다 다를 수 있습니다. README의 기록은 CPython 3.15.2입니다.

## 설계 초기에 적어 두는 이유

5일차 교안 22쪽의 설명입니다.

> 모델 파일 문법, 함수의 입력·출력 형식, 테스트 실행 방법이 모두 이 환경을 따른다. 에이전트에게 일을 맡길 때도 이 표를 함께 준다.
