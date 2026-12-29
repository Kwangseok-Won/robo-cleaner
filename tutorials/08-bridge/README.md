# 08 · Gazebo에서 움직인 진자를 RViz2로 확인하기

[목차](../README.md) · [설치와 환경 설정](../ros2.md) · [브리지 설정](bridge.yaml) · [실행 스크립트](run.sh) · [자동 검사](check.py)

[7장](../07-rviz/README.md)에서는 각도를 직접 입력하자 RViz2에서 진자의 자세가 바로 바뀌었습니다.
이번에는 **목표**를 보내고, [6장](../06-gazebo/README.md)의 Gazebo가 계산한 **현재 각도**를 받아 그립니다.
+0.5rad에서 −0.5rad로 갈 때 중간에 끝점이 얼마나 내려오는지 확인해 봅시다.

브리지가 처음이면 [00 · MuJoCo, ROS 2, Gazebo 함께 쓰기](../00-together/README.md#단원)의 1단원을 먼저 읽으세요.
그 과정에서는 목표 각도 대신 토크를 보내고, ROS 2 입문 과정의 제어기로 같은 막대를 움직입니다.

## 1. 화면 없이 세 각도 확인하기

[ROS 2 준비](../ros2.md)를 마친 뒤 6장과 7장에서 켜 둔 서버와 발행자를 각각 `Ctrl+C`로 끝냅니다.
저장소 루트에서 다음 명령을 실행하세요. ROS 2를 처음 접한다면 우선 출력의 `pivot`과 `tip`만 봅니다.

```bash
bash tutorials/08-bridge/run.sh --check
```

```text
goal=+0.5 pivot=+0.5000 tip=(-0.09589, +0.00000, +0.17448) t=0.738s
goal=-0.5 pivot=-0.5000 tip=(+0.09589, +0.00000, +0.17448) t=1.838s
goal=+0.0 pivot=+0.0000 tip=(-0.00000, +0.00000, +0.15000) t=2.438s
PASS bridge
```

위 숫자는 한 번 실행한 예입니다. 노드가 서로를 찾는 시간에 따라 `t`와 마지막 자릿수는 달라집니다.
`-0.00000`은 아주 작은 음수를 반올림한 값입니다. 이 검사는 Gazebo 서버와 ROS 2 노드를 직접 띄워
검사한 뒤 종료합니다. `PASS bridge` 다음에 나오는 `signal_handler` 메시지는 종료 과정에서 나옵니다.

[검사 코드](check.py)는 각 목표마다 다음 세 가지를 확인합니다.

1. `/joint_states`에서 이름이 `pivot`인 관절의 각도가 목표와 0.002rad 이내로 일치합니다.
2. 관절각이 허용 범위에 들어온 뒤 시뮬레이션 시간으로 0.1초가 지나도 범위를 벗어나지 않는지 확인합니다.
   그 시각 이후의 TF에서 `base` 기준 `tip` 좌표를 구합니다. [5장의 식](../05-dynamics/README.md)으로
   예측한 위치와의 거리가 0.5mm 미만입니다.
3. TF의 시각이 해당 목표의 검사를 시작할 때보다 새롭고, Gazebo에서 받은 시계가 그 시각까지 진행했습니다.
   시계가 멈춰도 한 목표에 실제 시간 30초까지만 기다립니다.

이 검사에서는 RViz2 창을 열지 않습니다. 화면과 좌표를 함께 보고 싶다면 다음 순서로 진행하세요.

## 2. 두 터미널에서 직접 조종하기

**터미널 A**에서 실행합니다. Gazebo는 서버만 켜고 화면은 RViz2 하나만 엽니다.
회색 받침대 아래에 파란 막대가 수직으로 매달리고 **Global Status**가 **Ok**로 바뀔 때까지 기다리세요.
막대가 보이지 않으면 [RViz2 과정 2단원](../00-rviz/02-not-visible.md#5-안-보일-때-보는-순서-정하기)의 순서로 까닭을 찾습니다.
이 창에는 **Start view**가 없으니, 시점을 잃었다면 A에서 `Ctrl+C`를 누르고 다시 실행하세요.

```bash
bash tutorials/08-bridge/run.sh
```

**터미널 B**에 ROS 2 환경을 불러옵니다. `ROS_DOMAIN_ID`는 A의 출력과 맞춥니다.
A에서 따로 지정하지 않았다면 42입니다.

```bash
source /opt/ros/lyrical/setup.bash
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
ros2 topic echo /clock --once
ros2 topic info /joint_states
```

`clock`의 초와 나노초가 나오고 `Publisher count: 1`이면 목표를 보냅니다. `Unknown topic`이나
`does not appear to be published yet`이 나오거나 발행자 수가 0이면 5초쯤 뒤 같은 명령을 다시 실행하세요.
발행자 수가 2 이상이면 5절을 확인합니다. 명령이 답 없이 기다리기만 할 때도 `Ctrl+C`로 멈추고 5절을 확인하세요.

아래 명령의 `--once`는 구독자를 찾으면 메시지를 한 번 보내고 끝냅니다. `--keep-alive 1`은 브리지가
메시지를 받도록 종료를 1초 늦춥니다.

```bash
ros2 topic pub --once --keep-alive 1 /pendulum/cmd_pos std_msgs/msg/Float64 '{data: 0.5}'
```

막대가 움직이지 않으면 같은 명령을 한 번 더 보내세요. 그래도 그대로면 5절을 확인하세요.
막대가 멈추면 아래 두 명령을 실행합니다. 첫째 명령은 실제 각도를 한 번 읽습니다.
둘째 명령은 `base`에서 본 `tip`의 자세를 계속 출력합니다.

```bash
ros2 topic echo /joint_states --once
ros2 run tf2_ros tf2_echo base tip -p 4 --ros-args -p use_sim_time:=true
```

`name`의 `pivot`과 같은 순서에 있는 `position`이 약 0.5입니다.
`effort`는 제어기가 막대를 붙들고 있어도 0.0입니다. Gazebo가 이 필드에 토크를 적지 않기 때문입니다.
`Translation`은 `[-0.0959, 0.0000, 0.1745]`m에 가깝습니다.
`-p 4`는 소수 네 자리까지 표시합니다. `--ros-args` 뒤의 `-p`는 ROS 매개변수를 설정합니다.
좌표를 확인한 뒤 B에서 `Ctrl+C`로 조회만 멈춥니다.

| [Gazebo에서 본 +0.5rad](../06-gazebo/README.md) | [RViz2에서 본 +0.5rad](../07-rviz/README.md) |
| --- | --- |
| ![Gazebo에서 아래로 늘어진 막대가 왼쪽으로 기운 모습](../06-gazebo/pendulum.png) | ![같은 각도에서 RViz2가 표시한 막대와 좌표축](../07-rviz/pendulum.png) |

두 그림은 각 장에서 같은 각도로 맞춘 화면입니다. 시점이 서로 다릅니다.
자세를 비교할 때는 각도와 `base` 기준 끝점 좌표를 사용합니다.

**예측해 보기** · 반대편으로 보낼 때 x와 z 중 어느 값의 부호가 바뀔까요?

```bash
ros2 topic pub --once --keep-alive 1 /pendulum/cmd_pos std_msgs/msg/Float64 '{data: -0.5}'
```

1rad/s로 1rad를 이동하므로 시뮬레이션 시간으로 약 1초가 걸립니다. 중간에 수직이 되면서
높이가 0.1745m에서 0.1500m로 내려갔다가 다시 올라갑니다. 도착했을 때는 x만 +0.0959m로
바뀝니다. 중간을 놓쳤다면 [6장의 250스텝 실험](../06-gazebo/README.md)으로 확인할 수 있습니다.
실습을 마치면 RViz2 창을 닫거나 A에서 `Ctrl+C`를 누릅니다. 창을 닫을 때 저장할지 물으면
[7장](../07-rviz/README.md)에서처럼 저장하지 않고 닫으세요. 화면을 건드리지 않았어도 물을 때가 있습니다.

## 3. 브리지가 바꾸는 세 가지 메시지

Gazebo Transport와 ROS 2는 메시지를 주고받는 방식이 다릅니다. 같은 토픽 이름을 써도 서로의
메시지를 바로 읽을 수 없습니다. 브리지(bridge)가 한쪽의 메시지를 읽고 다른 쪽 형식으로 바꿔 발행합니다.
이름과 방향이 틀린 브리지 파일을 고쳐 보는 실습은 [함께 쓰기 1단원](../00-together/README.md#단원)에 있습니다.

| 용도 | ROS 2 토픽과 형식 | 방향 | Gazebo 토픽과 형식 |
| --- | --- | :---: | --- |
| 목표 각도 | `/pendulum/cmd_pos` · `std_msgs/msg/Float64` | → | `/pendulum/cmd_pos` · `gz.msgs.Double` |
| 현재 관절 상태 | `/joint_states` · `sensor_msgs/msg/JointState` | ← | `/pendulum/joint_state` · `gz.msgs.Model` |
| 시뮬레이션 시각 | `/clock` · `rosgraph_msgs/msg/Clock` | ← | `/clock` · `gz.msgs.Clock` |

[bridge.yaml](bridge.yaml)의 첫 묶음에서 `direction: ROS_TO_GZ`를 찾으세요. ROS 2에서
입력한 `data: 0.5`가 Gazebo 제어기에 도착합니다. 다음 두 묶음은 `GZ_TO_ROS`입니다.
Gazebo에서 보낸 `joint`의 이름과 `axis1.position`을 ROS 2의 `name`과 `position`에서 찾을 수 있습니다.
토픽 이름도 여기서 바꿉니다. `qos_profile: CLOCK`은 시계용 통신 설정입니다.

```text
ROS 2 /pendulum/cmd_pos → bridge → Gazebo → pivot
                                              │
                             ROS 2 ← bridge ← /pendulum/joint_state
                               │
                   /joint_states + URDF
                               ↓
                     robot_state_publisher
                               ↓
                      /tf + /tf_static → RViz2
```

`robot_state_publisher`는 [URDF](../07-rviz/pendulum.urdf)의 치수와 각도를 합쳐 각 링크의
좌표 변환을 계산합니다. RViz2는 `/robot_description`에서 모양을 읽고 TF로 위치를 정합니다.
`use_sim_time:=true`를 설정하면 노드가 Gazebo의 `/clock`을 사용합니다. Gazebo에서
일시정지를 누르면 컴퓨터 시계는 흘러도 이 시계는 멈춥니다.

## 4. 자동 실행을 풀어서 한 단계씩 확인하기

2절과 달리 B는 브리지이고 명령은 E에서 입력합니다. launch 파일로 함께 실행하는 방법은 [함께 쓰기 2단원](../00-together/README.md#단원)에 있습니다.

2절의 A를 종료한 뒤 진행합니다. 터미널을 다섯 개 열고 모두 [3절의 환경 설정](../ros2.md#3-새-터미널마다-준비하기)을
마칩니다. 각 터미널은 저장소 루트에서 시작합니다. 아래 네 명령은 하나씩 실행한 채로 둡니다.

**A · 시뮬레이션** · [SDF](../06-gazebo/pendulum.sdf)를 읽습니다. `-s`를 빼면 Gazebo 화면도 열립니다.
창 안이 계속 비어 있으면 [6장의 표](../06-gazebo/README.md#막혔을-때)를 확인하세요.

```bash
gz sim -s -r "$PWD/tutorials/06-gazebo/pendulum.sdf"
```

**B · 브리지** · 위 표의 각 행에 해당하는 연결 메시지가 세 개 나오는지 봅니다.

```bash
ros2 run ros_gz_bridge parameter_bridge --ros-args \
  -p config_file:="$PWD/tutorials/08-bridge/bridge.yaml"
```

**C · 좌표 계산** · Gazebo의 시계와 관절 상태를 사용합니다.

```bash
ros2 run robot_state_publisher robot_state_publisher --ros-args \
  -p robot_description:="$(cat tutorials/07-rviz/pendulum.urdf)" \
  -p use_sim_time:=true
```

**D · 화면 표시** · 화면이 없으면 이 단계만 건너뜁니다. WSL 2에서는 `export QT_QPA_PLATFORM=xcb`부터 실행합니다.

```bash
rviz2 -d tutorials/07-rviz/pendulum.rviz --ros-args -p use_sim_time:=true
```

**E · 관찰** · 2절처럼 각도를 보내거나 아래 검사로 세 목표를 차례로 보냅니다.
한 번에 한 곳에서만 명령하세요. `--check`를 붙인 실행 스크립트는 독립된 서버를 새로 띄우므로
이미 실행 중인 서버를 살펴볼 때는 아래 파이썬 파일을 직접 실행합니다.

```bash
/usr/bin/python3 tutorials/08-bridge/check.py
```

**원인 찾기 연습** · 4절의 B만 `Ctrl+C`로 중지하고 E에서 `gz topic -e -t /pendulum/joint_state -n 1`과
`ros2 topic info /joint_states`를 비교해 보세요. Gazebo는 계속 관절 상태를 보냅니다.
ROS 2에서는 잠시 뒤 발행자 수가 0이 됩니다. B를 다시 실행하고 E에서 2절의 명령으로 0.5rad를 보내 복구를 확인합니다.
마치면 D의 창을 닫고 C, B, A의 순서로 각 터미널에서 `Ctrl+C`를 누릅니다.

## 5. 어디까지 전달됐는지 찾기

| 증상 | 확인할 내용 |
| --- | --- |
| `/clock`을 기다리거나 `clock_ns=0`으로 끝납니다. | `gz topic -i -t /clock`의 `Publishers`에 `gz.msgs.Clock`이 있는지 봅니다. `gz topic -l`에는 서버가 없어도 브리지가 구독하는 `/clock`이 나옵니다. 서버를 하나만 실행하고 `-r`로 시간을 진행합니다. 다른 시계 발행자가 먼저 있으면 Gazebo가 `/world/lab/clock`만 만들 수 있습니다. |
| 목표를 보내도 기다리기만 합니다. | `ros2 topic info /pendulum/cmd_pos`의 구독자 수와 B의 연결 방향을 봅니다. A와 B의 `GZ_PARTITION`, B와 E의 `ROS_DOMAIN_ID`를 맞춥니다. |
| `pivot=None`이거나 각도가 번갈아 바뀝니다. 또는 목표를 보내도 RViz2의 막대가 그대로입니다. | `ros2 topic info /joint_states --verbose`에서 발행자가 브리지 하나인지 확인하세요. 첫 조회에는 일부만 나올 수 있으니 5초쯤 뒤 한 번 더 봅니다. 7장의 각도 입력이 남아 있으면 종료합니다. 이미 종료했더라도 C를 다시 시작하고 D도 닫았다가 다시 여세요. C가 7장에서 받은 컴퓨터 시각을 기억해 그보다 이른 시뮬레이션 시각의 관절각을 건너뛰기 때문입니다. `run.sh`로 실행했다면 종료하고 다시 실행하세요. |
| A를 다시 시작한 뒤 RViz2의 끝점이 흰색으로 바뀌고 `RobotModel`에 오류가 표시됩니다. | 시뮬레이션 시각이 0부터 다시 흐르면 RViz2가 받아 둔 좌표 변환을 지웁니다. C는 `tip`의 변환을 시작할 때 한 번만 보냅니다. D를 닫았다가 다시 여세요. |
| `tip=None`이고 관절각만 맞습니다. | C의 `robot_description`에 `tip`이 있는지, `ros2 topic echo /tf --once`에 `arm`이 있는지 봅니다. C의 `use_sim_time`도 확인하세요. `/tf`에 응답이 없으면 `pivot=None` 행처럼 C와 D를 다시 시작합니다. |
| TF는 맞는데 화면이 비어 있습니다. | [7장의 표시 설정](../07-rviz/README.md)에서 Fixed Frame을 `base`로 맞추고 `RobotModel`과 `TF`를 켭니다. 그래도 비어 있으면 저장하지 않고 닫은 뒤 7장 2절의 `git restore` 명령으로 설정 파일을 되돌리고 다시 여세요. |

**다시 5장으로** · Gazebo에서 0.9rad로 보낸 뒤 [5장의 모터 한계 실험](../05-dynamics/README.md)과 비교해 보세요.
Gazebo는 SDF에 지정한 5N·m 한도 안에서 각속도를 명령합니다. URDF의 `effort="0.2"`는 RViz2에서
자세를 그릴 때 적용되지 않습니다. MuJoCo 실습에서는 MJCF의 모터가 토크를 0.2N·m로 제한합니다.
같은 크기의 막대라도 사용할 수 있는 토크가 달라 0.9rad에서 멈출 수 있는지에 차이가 납니다.

공식 자료 · [ros_gz_bridge의 메시지 대응표와 YAML 설정](https://github.com/gazebosim/ros_gz/blob/lyrical/ros_gz_bridge/README.md) · [robot_state_publisher](https://github.com/ros/robot_state_publisher/tree/lyrical)
