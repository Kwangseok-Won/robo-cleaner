# 00 · MuJoCo, ROS 2, Gazebo 함께 쓰기

[자습서 목차](../README.md) · [Gazebo 처음부터](../00-gazebo/README.md) · [1단원](01-bridge.md) · [답하는 간격 페이지](gains.html) · [용어 사전](../00-mujoco/words.md)

세 도구를 이어서 막대 하나를 움직이는 과정입니다. Gazebo의 막대가 로봇을 대신하고, ROS 2가 각도와 토크를 나르고, MuJoCo로는 제어기를 미리 시험하고 토크를 계산합니다. ROS 2 과정에서 쓴 제어기를 한 글자도 고치지 않고 Gazebo에 연결하는 데서 시작해, 무게를 모르는 짐을 든 막대를 목표 각도에 세우고, 마지막에는 두 시뮬레이터의 막대를 창 하나에 겹쳐 그립니다.

```mermaid
flowchart TB
    gazebo["Gazebo<br />막대를 움직임"]
    bridge["브리지<br />양쪽의 토픽을 이음"]
    controller["제어기<br />토크를 정함"]
    mujoco["MuJoCo<br />버티는 토크를 계산함"]
    motor["모터 노드<br />토크만 꺼내 전하고<br />명령이 끊기면 모터를 끔"]
    gazebo -->|각도| bridge
    bridge -->|각도| controller
    mujoco -.->|버티는 토크| controller
    controller -->|명령| motor
    motor -->|토크| bridge
    bridge -->|토크| gazebo
```

점선은 토픽을 거치지 않는다는 뜻입니다. 5단원부터는 제어기가 자기 프로그램 안에서 MuJoCo로 이 토크를 계산합니다. 막대를 보여 주는 창은 각도도 토크도 전하지 않으므로 그림에서 뺐습니다.

## 두 시뮬레이터를 함께 쓰는 까닭

같은 스텝에 같은 토크를 주면, 두 시뮬레이터는 이 과정의 막대를 운동 범위의 끝에 닿을 때까지 똑같이 움직입니다. 그런데도 함께 쓰는 까닭은 다음과 같습니다.

- **한곳에서만 되는 제어기인지 확인합니다.** [Unitree의 공개 코드](https://github.com/unitreerobotics/unitree_rl_gym)는 훈련한 제어기를 실제 로봇에 옮기기 전에 다른 시뮬레이터에서 실행해 보는 단계를 둡니다.
- **같은 프로그램을 두 곳에서 실행합니다.** 로봇팔로 케이블을 꽂는 대회 [AI for Industry Challenge](https://github.com/intrinsic-dev/aic)는 2026년의 예선에서 ROS 2로 만든 프로그램을 Gazebo로 채점했고, 같은 프로그램을 MuJoCo에서 실행하는 방법도 안내합니다.
- **로봇을 움직이는 프로그램 안에서 계산합니다.** [I2RT 로봇팔을 움직이는 공개 프로그램](https://github.com/i2rt-robotics/i2rt)은 팔이 처지지 않게 하는 토크를 MuJoCo로 계산합니다. 이 과정의 5단원이 같은 방법을 씁니다.

## 준비

[Gazebo 처음부터](../00-gazebo/README.md)를 마친 사람을 위해 썼습니다. 준비도 Gazebo 과정과 같습니다. 7단원에는 [RViz2 처음부터](../00-rviz/README.md)의 1–7단원도 필요합니다. 새 터미널을 열 때마다 저장소 루트에서 아래 한 줄을 입력합니다.

```bash
source tutorials/00-gazebo/gz.sh
```

저장소의 Docker 이미지에는 Gazebo가 없어서, 위의 명령을 실행하면 `Gazebo is not installed here`가 나옵니다. Docker만 쓸 수 있다면 `source tutorials/00-ros2/ros.sh`로 준비하고, 4단원의 실험을 ROS 2 과정의 `simulator.py`로 해 보세요. 바꿔 입력할 명령은 4단원의 **막혔을 때**에 있습니다.

프로그램이 모두 동작하는지 창 없이 검사하려면 다음을 실행합니다. 1분 30초에서 2분쯤 걸리고, 마지막 줄이 `PASS together`이면 됩니다.

```bash
bash tutorials/00-together/run.sh --check
```

## 단원

| 단원 | 질문 | 마치면 할 수 있는 일 |
| --- | --- | --- |
| 1 | [ROS 2에서 Gazebo의 막대를 밀 수 있을까요?](01-bridge.md) | Gazebo와 ROS 2의 토픽을 잇고, 끊긴 곳을 네 숫자로 찾기 |
| 2 | [제어기는 시뮬레이터가 바뀐 것을 알아차릴까요?](02-same-controller.md) | 제어기를 고치지 않고 다른 시뮬레이터에 연결하기 |
| 3 | [두 시뮬레이터의 막대를 함께 밀면 똑같이 움직일까요?](03-two-bars.md) | 두 시뮬레이터의 각도를 같은 시각끼리 비교하고, 서로 다르게 나온 까닭 찾기 |
| 4 | [MuJoCo에서 멈추던 막대가 왜 Gazebo에서는 계속 흔들릴까요?](04-try-gains.md) | 제어기의 이득을 MuJoCo에서 먼저 시험하기 |
| 5 | [막대 끝에 달린 짐은 몇 kg일까요?](05-unknown-load.md) | 버티는 토크를 MuJoCo로 계산하고, 남는 오차로 짐의 질량 재기 |
| 6 | [낱말 하나로 시뮬레이터를 바꿀 수 있을까요?](06-one-command.md) | 전체를 명령 하나로 실행하고, 시뮬레이터를 바꾸고, 한 걸음씩 진행하기 |
| 7 | [두 막대를 겹쳐 그리면 차이가 보일까요?](07-one-window.md) | 두 시뮬레이터의 막대를 RViz2의 창 하나에 그리고, 작은 차이를 크게 키워 보기 |

순서대로 읽으세요. 한 단원은 30–45분 분량입니다. 터미널의 역할은 ROS 2 과정과 같습니다. Gazebo 과정에서 터미널 2에 열던 창은 이제 터미널 4에, 보고 싶을 때만 엽니다.

| 터미널 | 1단원 | 2–5단원 | 6단원 | 7단원 |
| --- | --- | --- | --- | --- |
| 1 | Gazebo의 서버 | 시뮬레이터(대개 launch 파일로 다른 프로그램과 함께) | 시뮬레이터와 제어기 모두 | 두 시뮬레이터와 RViz2 |
| 2 | 보내는 프로그램, 브리지 | 제어기나 비교하는 프로그램 | 두 번째 시뮬레이터(5절) | 비교하는 프로그램 |
| 3 | 살펴보고 미는 곳 | 살펴보고 부탁하는 곳 | 살펴보고 부탁하는 곳 | 막대를 미는 곳(2절) |
| 4 | Gazebo의 창 | Gazebo의 창 | Gazebo의 창 | 쓰지 않음 |

Gazebo의 창(`gz sim -g`)은 언제든 열고 닫을 수 있습니다. 다만 서버를 다시 실행할 때는 창부터 닫으세요.

한 단원을 마치면 실행 중인 프로그램을 `Ctrl+C`로 모두 끝내세요. 남은 프로그램이 있으면 그 값이 다음 단원의 값과 섞입니다.

## 다음에 읽을 장

7단원 끝의 표에서 하고 싶은 일을 고르세요. 같은 막대로 더 실습하려면 [06 · Gazebo](../06-gazebo/README.md), [07 · RViz2](../07-rviz/README.md), [08 · Gazebo와 RViz2 연결](../08-bridge/README.md)을 읽으세요. MuJoCo 과정을 11단원까지만 했다면 [12단원](../00-mujoco/12-sensors.md)과 [13단원](../00-mujoco/13-robot-arm.md)이 남아 있습니다. 이 저장소의 로봇팔 프로그램을 노드로 어떻게 나눌지는 [시스템 설계의 ROS 2 절](https://github.com/Kwangseok-Won/robo-cleaner/blob/main/docs/architecture.md#ros-2-설계)에 있습니다.
