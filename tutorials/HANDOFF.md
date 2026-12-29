# 여러 에이전트가 한 장씩 이어 쓰는 법

작업 단위는 **디렉터리 하나**입니다. 예제와 설명을 함께 바꾸고 장별 명령으로 결과를 확인합니다. 같은 저장소에서 모델과 기준 Scene을 공유하므로 복사본마다 서로 다른 버전을 관리할 필요가 없습니다.

## 작업 시작

자습서 기준 브랜치는 `tutorials/robot-simulation`입니다. [별도 폴더](README.md#자습서-브랜치-받기)에서
`git fetch origin` 후 `git status -sb`와 `git rev-parse HEAD origin/tutorials/robot-simulation`으로
기준을 확인합니다. 이 자습서를 이어 쓸 때는 해당 브랜치를 기준으로 담당 장별 작업 브랜치를 만듭니다.
PR의 대상 브랜치도 `tutorials/robot-simulation`으로 지정합니다.
공통 목차와 실행 스크립트는 마지막에 합칩니다. 프로젝트 `main`은 그대로 둡니다.

`main`에는 `tutorials/`가 없습니다. `main`을 자습서 브랜치에 병합하면 자습서 파일이 지워지므로
필요한 변경만 골라 가져옵니다. `README.md`나 `docker/README.md`처럼 이 브랜치에서도 고친 파일은
통째로 바꾸지 말고 차이를 보고 합칩니다.

1. 기준 브랜치와 PR 대상은 위 내용을, 나머지는 [루트 지침](../AGENTS.md)을 따릅니다. [CLAUDE.md](../CLAUDE.md)도 같은 지침을 가리킵니다. 인계받은 커밋이 있다면 `git rev-parse HEAD`, `git status -sb`와 대조하세요.
2. 주제에 해당하는 한 행을 고릅니다. 담당 장의 README와 실행 파일, 관련 공식 문서 절만 먼저 읽습니다. 잠금 파일 전체, 설치 로그, 노트북 출력은 대화에 붙이지 않습니다.
3. 한 장은 한 사람이 편집하고 다른 에이전트가 예제를 실행해 수치와 설명을 대조합니다. 공통 파일과 환경 변경은 통합 담당 한 명이 처리합니다. 동시에 다른 브랜치에서 작업할 때는 루트 지침을 따르고, 같은 파일을 동시에 수정하지 않습니다.

| 담당 경로 | 실행 파일 | 루트에서 검사 | 리뷰 기준 |
| --- | --- | --- | --- |
| `00-mujoco/` | 단원별 XML과 파이썬, `lab.html` | `sh tutorials/check.sh 00` | 단원에 적은 출력, 모든 XML의 컴파일, 실험실과 파일의 Scene 일치 |
| `00-ros2/` | 노드 프로그램, `pendulum.launch.yaml`, `topics.html` | `bash tutorials/00-ros2/run.sh --check` | 두 목표의 각도와 끝점 좌표, 명령이 끊긴 뒤의 토크, launch로 시작한 프로그램의 종료 |
| `00-gazebo/` | 월드 파일(`*.sdf`), `gz.sh`, `parts.html` | `bash tutorials/00-gazebo/run.sh --check` | 단원에 적은 높이와 각도, 일부러 틀리게 적은 월드의 증상, 종료 후 프로세스 정리. `bar.sdf`를 고치면 몇 줄만 다른 `bar_goal.sdf`, `bar_sensor.sdf`, `broken.sdf`도 함께 고침 |
| `00-together/` | `bridge.yaml`, `motor.py`, 두 시뮬레이터를 비교하는 프로그램, launch 파일, 두 막대를 그리는 설정 파일, `gains.html` | `bash tutorials/00-together/run.sh --check` | 같은 스텝에서 두 시뮬레이터의 각도, 명령이 끊긴 뒤의 토크, 짐을 단 막대의 각도. `other_bar.sdf`와 `robot.sdf`는 `00-gazebo/bar.sdf`와 몇 줄만 다름 |
| `00-rviz/` | 메시지를 보내는 프로그램, `desk.xml`, 설정 파일(`*.rviz`), launch 파일, `frames.html`, `pixel.html` | `bash tutorials/00-rviz/run.sh --check` | 단원에 적은 좌표와 메시지, 설정 파일에 적힌 토픽과 프레임의 이름. 창은 따로 열어 봄. `07-rviz/pendulum.urdf`와 `pendulum.rviz`를 고치면 `00-ros2/`, `00-rviz/`, `00-together/`, `08-bridge/`의 창도 함께 확인 |
| `01-mujoco/` | `step.py` | `sh tutorials/check.sh 01` | 0.1초 후 공과 블록의 높이 |
| `01-mujoco/` 모델링 | `swing.py`, `inspect_scene.py`, `convert.py` | `sh tutorials/check.sh model` | 진자 좌표, 접촉력, URDF 왕복 결과 |
| `01-control/` | `track.py`, 세 XML, `replay.html` | `sh tutorials/check.sh control` | 2,001개 목표점 복원, 서보와 PD 일치, PID 최종 오차 |
| `02-warp/` | `batch.py` | `sh tutorials/check.sh 02` | 모든 월드의 시계, 블록 오차, 오버플로 |
| `02-warp/` GPU 검증 | 같은 파일 | `sh tutorials/check.sh cuda` | 실제 장치, 그래프, 드라이버 및 처리량 기록 |
| `03-gymnasium/` | `rollout.py` | `sh tutorials/check.sh 03` | 시간 제한과 각도 초과를 각각 재현 |
| `04-robotics/` | `reach.py` | `sh tutorials/check.sh 04` | 무제어와 비례 제어, 거리·보상·성공 신호 대조 |
| `05-dynamics/` | `lab.py`, `pendulum.html` | `sh tutorials/check.sh 05` | 0.5rad를 유지하는 토크, 0.9rad 목표에서의 포화, 그림의 끝점 |
| `05-camera/` | `project.py` | `sh tutorials/check.sh camera` | 책상과 블록 윗면에서 복원한 좌표, 두 자세의 첫 교차점 |
| `06-gazebo/` | `pendulum.sdf` | `gz sdf -k tutorials/06-gazebo/pendulum.sdf` | 서버 실행 후 방향을 바꾸고 250스텝씩 두 번 이동 |
| `07-rviz/` | `pendulum.urdf`, `pendulum.rviz` | [각도와 TF 확인](07-rviz/README.md) | 격자, 로봇과 TF 표시, `arm`과 `base` 기준의 차이 |
| `08-bridge/` | `bridge.yaml`, `run.sh`, `check.py` | `bash tutorials/08-bridge/run.sh --check` | 세 목표, Gazebo 시각과 TF, 종료 후 프로세스 정리 |

진자 치수를 고칠 때는 [MJCF](01-mujoco/pendulum.xml), [SDF](06-gazebo/pendulum.sdf), [URDF](07-rviz/pendulum.urdf)와
[각도 계산기](05-dynamics/pendulum.html)를 함께 고칩니다. 검사 코드 [swing.py](01-mujoco/swing.py), [lab.py](05-dynamics/lab.py),
[check.py](08-bridge/check.py)에도 같은 치수가 숫자로 들어 있습니다. 입문 과정에서는 `00-mujoco/`의 `bar.xml`, `bar_motor.xml`,
`servo.xml`, `strong_motor.xml`, `two_things.xml`, `tip.py`, `00-gazebo/`와 `00-together/`의 SDF 파일, `00-rviz/`의 `arrow.py`,
`drawing.py`, `goal.py`, `00-together/slow_motion.py`와 대화형 페이지에 있습니다. 입문 과정의 검사는 어긋난 곳을 대부분 찾아 주지만
`strong_motor.xml`의 회전축 높이처럼 찾지 못하는 곳도 있습니다. 막대 길이 0.2m, 그 절반인 0.1m, 회전축 높이 0.35m를
찾아 맞추고 다음 세 가지는 따로 확인합니다.

- `08-bridge/run.sh --check`는 끝점을 URDF로 계산하므로 SDF의 치수가 틀려도 통과합니다. SDF는 MJCF와 직접 대조하세요.
  막대 길이를 바꿨다면 `arm`의 관성 `ixx`와 `iyy`도 [6장의 식](06-gazebo/README.md#4-월드-파일을-위에서부터-읽기)으로 다시 계산합니다.
- 각도 계산기의 그림은 1m를 900픽셀로 그립니다. 그림의 막대와 회전축, 글에 적힌 값도 함께 맞춥니다.
- `swing.py`와 `lab.py`는 토크 한계 0.2N·m와 제어 시간 3초에 맞춘 검사입니다. 막대 길이가 14–23cm를 벗어나면
  치수를 모두 맞춰도 실패할 수 있습니다.

각 장의 표와 계산도 다시 확인합니다. 양의 각도에서 x가 음수인지, 수직에서 z가 회전축 높이에서 막대 길이를
뺀 값인지 봅니다. 지금은 0.15m입니다. 제어 방식과 토크 한계는 장마다 다릅니다. 5장 카메라 실습은 별도의 SO-101 Scene을 사용합니다.

## 짧게 인계하기

아래 예시처럼 다음 사람이 재현할 정보만 보냅니다. 실패했다면 첫 오류와 실패한 명령을 포함합니다. 공유 PR이 있을 때는 [저장소의 인계 양식](../AGENTS.md)을 사용합니다.

```text
작업 기준  <브랜치> / <전체 SHA> / <PR 또는 미공유 변경 경로>
대상       tutorials/02-warp/{README.md,batch.py} · D07의 ready Scene
검증       sh tutorials/check.sh 02 · CPU 2월드 × 20스텝 · 최종 오차 약 0.245 mm
미검증     CUDA 장치 없음
다음 작업  GPU에서 sh tutorials/check.sh cuda 실행, 장치와 그래프 사용 여부 확인
```

## 통합 전 확인

```sh
uv run --locked pytest -q tests
uv run --locked ruff check .
uv run --locked python scripts/fetch_model.py
uv run --locked python scripts/check_scene.py
sh tutorials/check.sh
```

[ROS 2 설치](ros2.md)를 마친 Bash에서는 다음 명령도 확인합니다. `PASS gazebo`, `PASS together`, `PASS rviz`, `PASS bridge`가 나와도
[Gazebo](06-gazebo/README.md)와 [RViz2](00-rviz/README.md)의 창은 따로 열어 봅니다.
표시 설정을 바꾸면 해당 장의 스크린샷도 갱신합니다.

```bash
source /opt/ros/lyrical/setup.bash
gz sdf -k tutorials/06-gazebo/pendulum.sdf
bash tutorials/00-gazebo/run.sh --check
bash tutorials/00-together/run.sh --check
bash tutorials/00-rviz/run.sh --check
bash tutorials/08-bridge/run.sh --check
```

입문 과정의 **막혔을 때** 표를 고쳤다면 그 상태를 직접 만들고, 적힌 대로 고친 다음, 단원의 다음 단계가 되는지까지 봅니다. 자동 검사는 여기까지 확인하지 않습니다.

Scene 검사는 첫 줄 `5 0.5`와 31개 PASS를 확인합니다. GPU에서는 CUDA 검사를 따로 실행합니다. 패키지 버전이나 환경 ID가 바뀌면 해당 장의 실제 출력과 공식 문서를 다시 대조하세요. CPU 실습, GPU 측정, ROS 2 연동, 프로젝트의 T-01–T-08은 별도 결과로 남깁니다.
