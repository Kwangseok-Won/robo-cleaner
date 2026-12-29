# MuJoCo · Gazebo · RViz2 자습서

코드를 실행하기 전에 결과를 예상해 보고, 출력과 비교하며 혼자 실습합니다.

**공 하나를 떨어뜨리는 실험**에서 출발해 **로봇의 손끝을 목표까지 움직이는 프로그램**을 완성합니다. 이어서 20cm 진자를 MuJoCo에서 제어하고 Gazebo에서 움직인 뒤 RViz2로 자세를 확인합니다. 파이썬의 변수, 함수, 반복문을 읽을 수 있다면 시작할 수 있습니다. **MuJoCo가 처음이라면** [00 · MuJoCo 처음부터](00-mujoco/README.md)로 시작하세요. XML과 물리를 몰라도 따라 할 수 있는 열세 단원입니다. 모든 실습은 시뮬레이션에서 진행하며 실제 로봇은 필요 없습니다.

| 순서 | 실습 질문 | 실행하면서 볼 값 |
| --- | --- | --- |
| [00 · MuJoCo 처음부터](00-mujoco/README.md) | 공중에 놓은 공이 왜 떨어지지 않을까요? | Scene 파일, 공의 높이, 관절각과 토크 |
| [01 · MuJoCo 입문](01-mujoco/README.md) | 공은 낙하하는데 책상 위 블록은 왜 가만히 있을까요? | 물체의 높이와 시뮬레이션 시간 |
| [01 실습 · 두 관절 로봇팔](01-control/README.md) | 손끝이 목표에 멈추려면 각도와 토크를 어떻게 명령해야 할까요? | 역기구학, 위치 서보와 모터 PID의 시간별 오차 |
| [02 · MJWarp와 CUDA](02-warp/README.md) | SO-101 책상을 2개, 64개로 늘리면 어떻게 될까요? | 월드 수, 위치 오차, 초당 처리량 |
| [03 · Gymnasium](03-gymnasium/README.md) | 막대가 서 있는데도 에피소드가 끝날 수 있을까요? | 관측, 행동, 보상, 두 종료 신호 |
| [04 · Gymnasium-Robotics](04-robotics/README.md) | 손끝과 목표 사이의 거리로 다음 행동을 정할 수 있을까요? | 목표 좌표, 성공 판정, 첫 성공 시점 |
| [05 · MuJoCo 동역학](05-dynamics/README.md) | 관절이 0.9rad까지 돌아가면 그 자세를 유지할 수도 있을까요? | 센서 갱신 시점, 토크 한계, 중력 보상 전후의 오차 |
| [05 선택 실습 · SO-101 카메라](05-camera/README.md) | 블록 윗면을 책상 높이로 계산하면 몇 mm 어긋날까요? | 픽셀과 월드 좌표, 높이 오차와 가려짐 |
| [00 · ROS 2 처음부터](00-ros2/README.md) | 제어기를 끄면 막대는 어떻게 될까요? | 토픽과 노드, 명령이 끊긴 뒤의 토크, 끝점의 위치 |
| [00 · RViz2 처음부터](00-rviz/README.md) | 메시지를 보냈는데 왜 아무것도 보이지 않을까요? | 표시 항목과 기준 프레임, 토크 화살표, 카메라 사진과 Point Cloud |
| [00 · Gazebo 처음부터](00-gazebo/README.md) | 떠 있던 공을 Gazebo로 옮기면 왜 떨어질까요? | 월드 파일, 서버와 창, 막대의 각도와 토크 |
| [00 · MuJoCo, ROS 2, Gazebo 함께 쓰기](00-together/README.md) | 두 시뮬레이터의 막대는 똑같이 움직일까요? | 브리지, 같은 시각의 두 각도, 제어기의 이득 |
| [06 · Gazebo](06-gazebo/README.md) | 목표 각도를 바꾸고 250스텝만 진행하면 어디까지 갈까요? | SDF, 시뮬레이션 시계, 실제 관절각 |
| [07 · RViz2](07-rviz/README.md) | 각도를 0.5rad로 바꾸면 끝점이 어느 쪽으로 움직일까요? | URDF, 관절 상태, 좌표계 변환(TF) |
| [08 · Gazebo와 RViz2 연결](08-bridge/README.md) | 보낸 각도와 화면에 보이는 자세가 일치할까요? | 명령, 관절각, 시계, 끝점 좌표 |

**모델을 직접 작성하려면** [MJCF 작성법](01-mujoco/mjcf.md), [태그·속성 사전](01-mujoco/reference.md), [URDF 양방향 변환](01-mujoco/urdf.md), [Python API와 라이브러리](01-mujoco/api.md), [VS Code 설정](01-mujoco/editors.md)을 참고하세요.

**로컬 GPU와 클라우드를 함께 쓴다면** [장치와 파일을 연결하는 방법](02-warp/local-cloud.md)에서 결과 JSON을 만들어 전달할 수 있습니다.

**파이썬 설치 전에도** [진자 계산기](05-dynamics/pendulum.html)를 내려받아 브라우저로 열면 각도에 따른 위치와 토크를 확인할 수 있습니다.

**전에 4장까지 마쳤다면** [5장](05-dynamics/README.md)부터 시작하세요. 1장의 [진자](01-mujoco/pendulum.xml)를 그대로 씁니다. ROS 2와 다른 시뮬레이터를 써 본 적이 있고 Gazebo와 RViz2를 짧게 훑을 때는 [ROS 2 준비](ros2.md)를 마치고 6장이나 7장으로 바로 가세요. 하나씩 천천히 익히려면 아래의 입문 과정 3과 4를 읽으세요. 8장은 6장과 7장에서 만든 파일을 연결합니다.

**모두 처음이라면** 입문 과정 다섯 개를 차례로 읽으세요. 앞 과정에서 쓴 막대와 프로그램을 다음 과정에서도 씁니다. 1–5장은 첫 과정을 마치면 언제든 읽을 수 있고, 6–8장은 다섯 과정을 마친 뒤에 읽으세요.

1. [00 · MuJoCo 처음부터](00-mujoco/README.md) · 공과 막대를 파일에 적고 움직이는 열세 단원
2. [00 · ROS 2 처음부터](00-ros2/README.md) · MuJoCo의 막대를 노드로 나누어 보는 일곱 단원
3. [00 · RViz2 처음부터](00-rviz/README.md) · 토픽으로 들은 것을 창에 그리고, 보이지 않는 까닭을 찾는 열 단원
4. [00 · Gazebo 처음부터](00-gazebo/README.md) · 공과 막대를 Gazebo의 파일로 옮기는 여덟 단원
5. [00 · MuJoCo, ROS 2, Gazebo 함께 쓰기](00-together/README.md) · 제어기 하나로 두 시뮬레이터의 막대를 움직이는 일곱 단원

## 자습서 브랜치 받기

기존 작업 폴더는 그대로 두고 Linux 또는 WSL 2에서 실습할 별도 폴더를 만듭니다. 처음 한 번만 실행하세요.

```bash
git clone --branch tutorials/robot-simulation https://github.com/Kwangseok-Won/robo-cleaner.git robo-cleaner-tutorials
cd robo-cleaner-tutorials
git status -sb
```

첫 줄에 `tutorials/robot-simulation...origin/tutorials/robot-simulation`이 보이면 준비됐습니다.
이후 명령은 이 폴더의 **저장소 루트**에서 실행합니다. 다음에 같은 브랜치의 변경을 받으려면
`git status -sb`에서 작업 파일 변경이 없는지 확인하고 `git pull --ff-only`를 실행합니다.

## 첫 실행

1–5장의 CPU 실습은 아래 순서로 준비합니다. Docker를 쓴다면 이 브랜치에서 [이미지를 빌드해 실행하는 방법](../docker/README.md#4-자습서-실행)을 따르세요. 배포 태그 `docker-lyrical-v1`의 이미지는 자습서가 추가되기 전 버전입니다.

1. `uv --version`으로 [uv](https://docs.astral.sh/uv/getting-started/installation/)가 있는지 확인하세요. uv가 파이썬과 패키지를 내려받아 준비합니다. 첫 설치와 로봇 모델 다운로드에는 인터넷이 필요합니다.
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
| 00, 01, 두 관절 제어 실습, 원본 Scene 검사, 05와 카메라 | 저장소 루트 | Python 3.15, MuJoCo 4.1.0 |
| 01의 URDF 변환, 02, 03 | `tutorials/` | Python 3.14, MuJoCo 4.1.0, MJWarp 4.1.0, Warp 1.20.1, Gymnasium 1.4.0, mjcf-to-urdf 0.1.1 |
| 04 | `tutorials/04-robotics/` | Python 3.13, MuJoCo 3.3.7, Gymnasium 1.4.0, Gymnasium-Robotics 1.4.2 |

`--project`가 각 장의 가상 환경을 고릅니다. `--locked`는 설치 중 잠금 파일이 바뀌어야 하면 중단합니다. 4장은 [FetchReach 초기화 호환성 문제](04-robotics/README.md) 때문에 별도로 구성했습니다. 프로젝트 루트의 패키지 버전은 그대로 유지됩니다.

## 결과를 한 번에 확인하기

```sh
sh tutorials/check.sh
```

`PASS 00`, `PASS 01`, `PASS model`, `PASS control`, `PASS 02`, `PASS 03`, `PASS 04`, `PASS 05`, `PASS camera`가 보이면 CPU 실습이 끝난 것입니다. 0장과 1장, 2장, 5장 카메라 실습을 실행할 때는 스크립트가 SO-101 모델을 확인하고, 없으면 내려받습니다. 특정 장만 다시 확인할 때는 `sh tutorials/check.sh 03`처럼 번호를 붙이세요. **GPU 검사는 별도**입니다. [2장의 장치 조건](02-warp/README.md)을 확인한 뒤 `sh tutorials/check.sh cuda`를 실행하세요. GPU가 없을 때는 오류로 끝납니다.

1–2장의 책상 실습은 이 저장소의 SO-101 Scene을 쓰고 3–4장은 Gymnasium이 제공하는 별도 환경을 사용합니다. 4장의 Fetch 로봇은 오차에 비례해 움직입니다. 이 예제의 성공은 SO-101의 물건 정리 테스트나 강화학습 훈련 결과를 뜻하지 않습니다.

ROS 2 입문 과정은 [ROS 2 준비](ros2.md) 후나 Docker 컨테이너에서 `bash tutorials/00-ros2/run.sh --check`로 확인합니다. 마지막 줄이 `PASS nodes`이면 됩니다.

Gazebo 입문 과정은 [ROS 2 준비](ros2.md) 후 `bash tutorials/00-gazebo/run.sh --check`로 확인합니다. 마지막 줄이 `PASS gazebo`이면 됩니다. RViz2 입문 과정은 `bash tutorials/00-rviz/run.sh --check`로 확인하고, 마지막 줄은 `PASS rviz`입니다. 창은 검사하지 않습니다. 세 프로그램을 함께 쓰는 과정은 `bash tutorials/00-together/run.sh --check`로 확인하고, 마지막 줄은 `PASS together`입니다.

6–8장은 [ROS 2 준비](ros2.md) 후 `bash tutorials/08-bridge/run.sh --check`로 확인합니다.
화면 없이 Gazebo와 ROS 2를 연결하고 세 목표에서 관절각과 끝점 좌표를 검사합니다.
[RViz2 화면](07-rviz/README.md)은 별도로 열어 확인합니다.

내용을 수정하거나 다른 에이전트에게 넘길 때는 [작업 분담과 검증 방법](HANDOFF.md)을 참고하세요.
