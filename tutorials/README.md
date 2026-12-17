# MuJoCo 첫 실습부터 로봇 손끝 제어까지

이 자습서는 혼자 코드를 실행하고 결과를 확인하며 MuJoCo를 익히도록 구성했습니다.

**공 하나를 떨어뜨리는 실험**에서 출발해 **로봇의 손끝을 목표까지 움직이는 프로그램**을 완성합니다. 파이썬의 변수, 함수, 반복문을 읽을 수 있다면 시작할 수 있습니다. 모든 실습은 시뮬레이션에서 진행하며 실제 로봇은 필요 없습니다.

| 순서 | 실습 질문 | 실행하면서 볼 값 |
| --- | --- | --- |
| [01 · MuJoCo 입문](01-mujoco/README.md) | 공은 낙하하는데 책상 위 블록은 왜 가만히 있을까요? | 물체의 높이와 시뮬레이션 시간 |
| [01 실습 · 두 관절 로봇팔](01-control/README.md) | 손끝이 목표에 멈추려면 각도와 토크를 어떻게 명령해야 할까요? | 역기구학, 위치 서보와 모터 PID의 시간별 오차 |
| [02 · MJWarp와 CUDA](02-warp/README.md) | SO-101 책상을 2개, 64개로 늘리면 어떻게 될까요? | 월드 수, 위치 오차, 초당 처리량 |
| [03 · Gymnasium](03-gymnasium/README.md) | 막대가 서 있는데도 에피소드가 끝날 수 있을까요? | 관측, 행동, 보상, 두 종료 신호 |
| [04 · Gymnasium-Robotics](04-robotics/README.md) | 손끝과 목표 사이의 거리로 다음 행동을 정할 수 있을까요? | 목표 좌표, 성공 판정, 첫 성공 시점 |

**모델을 직접 작성하려면** [MJCF 작성법](01-mujoco/mjcf.md), [태그·속성 사전](01-mujoco/reference.md), [URDF 양방향 변환](01-mujoco/urdf.md), [Python API와 라이브러리](01-mujoco/api.md), [VS Code 설정](01-mujoco/editors.md)을 참고하세요.

**로컬 GPU와 클라우드를 함께 쓴다면** [장치와 파일을 연결하는 방법](02-warp/local-cloud.md)에서 결과 JSON을 만들어 전달할 수 있습니다.

## 첫 실행

Linux 또는 WSL 2 터미널에서 [robo-cleaner](https://github.com/Kwangseok-Won/robo-cleaner)의 `main`을 열고 **저장소 루트**에서 실행하세요. Docker 배포 태그 `docker-lyrical-v1`과 그 이미지는 자습서가 추가되기 전 버전입니다. Docker에서 실습하려면 이 버전에서 `bash scripts/docker.sh build`로 이미지를 빌드한 뒤 [컨테이너에서 자습서를 실행하는 방법](../docker/README.md#4-자습서-실행)을 따릅니다. 실습은 Linux에서 검증했습니다.

1. `uv --version`으로 [uv](https://docs.astral.sh/uv/getting-started/installation/)가 있는지 확인하세요. uv가 파이썬과 패키지를 프로젝트별 폴더에 준비합니다. 첫 설치와 로봇 모델 다운로드에는 인터넷이 필요합니다.
2. 아래 명령을 한 줄씩 실행합니다. 첫 줄은 정해진 버전을 설치하고, 둘째 줄은 SO-101을 내려받아 무결성을 검사합니다. 셋째 줄이 첫 실습입니다.

```sh
uv sync --locked
uv run --locked python scripts/fetch_model.py
uv run --locked python tutorials/01-mujoco/step.py
```

공의 높이가 약 0.449 m, 파란 블록이 약 0.415 m로 나오면 [1장](01-mujoco/README.md)에서 계산 과정을 읽어 보세요. Scene을 그림으로 보려면 [기준 이미지](../docs/img/scene_v0.png)를 열거나 Linux에서 다음 명령으로 새 그림을 만드세요.

```sh
MUJOCO_GL=egl uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png
```

## 다음 장 준비

```sh
uv sync --project tutorials --locked
uv sync --project tutorials/04-robotics --locked
```

| 실습 | uv가 선택하는 디렉터리 | 주요 버전 |
| --- | --- | --- |
| 01, 두 관절 제어 실습, 원본 Scene 검사 | 저장소 루트 | Python 3.15, MuJoCo 4.1.0 |
| 01의 URDF 변환, 02, 03 | `tutorials/` | Python 3.14, MuJoCo 4.1.0, MJWarp 4.1.0, Warp 1.20.1, Gymnasium 1.4.0, mjcf-to-urdf 0.1.1 |
| 04 | `tutorials/04-robotics/` | Python 3.13, MuJoCo 3.3.7, Gymnasium 1.4.0, Gymnasium-Robotics 1.4.2 |

`--project`가 각 장의 가상 환경을 고릅니다. `--locked`는 설치 중 잠금 파일이 바뀌어야 하면 중단합니다. 4장은 [FetchReach 초기화 호환성 문제](04-robotics/README.md) 때문에 별도로 구성했습니다. 프로젝트 루트의 패키지 버전은 그대로 유지됩니다.

## 결과를 한 번에 확인하기

```sh
sh tutorials/check.sh
```

`PASS 01`, `PASS model`, `PASS control`, `PASS 02`, `PASS 03`, `PASS 04`가 보이면 CPU 실습이 끝난 것입니다. 1장과 2장을 실행할 때는 스크립트가 SO-101 모델을 확인하고, 없으면 내려받습니다. 특정 장만 다시 확인할 때는 `sh tutorials/check.sh 03`처럼 번호를 붙이세요. **GPU 검사는 별도**입니다. [2장의 장치 조건](02-warp/README.md)을 확인한 뒤 `sh tutorials/check.sh cuda`를 실행하세요. GPU가 없을 때는 오류로 끝납니다.

1–2장의 책상 실습은 이 저장소의 SO-101 Scene을 쓰고 3–4장은 Gymnasium이 제공하는 별도 환경을 사용합니다. 마지막 장의 Fetch 로봇은 오차에 비례해 움직입니다. 이 예제의 성공은 SO-101의 물건 정리 테스트나 강화학습 훈련 결과를 뜻하지 않습니다.

내용을 수정하거나 다른 에이전트에게 넘길 때는 [작업 분담과 검증 방법](HANDOFF.md)을 참고하세요.
