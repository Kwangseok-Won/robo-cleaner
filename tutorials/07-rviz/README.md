# 07 · RViz2에서 진자의 자세와 끝점 좌표 확인하기

[자습서 목록](../README.md) · [이전 장 · Gazebo](../06-gazebo/README.md) · [ROS 2 설치와 환경 설정](../ros2.md) · [다음 장 · Gazebo와 ROS 2 연결](../08-bridge/README.md)

[1장의 진자](../01-mujoco/pendulum.xml)를 수직으로 늘어뜨리면 끝점은 바닥에서 15cm 위에 있습니다. 관절을 **+0.5rad**만큼 돌리면 끝점은 어느 방향으로 얼마나 움직일까요? RViz2에서 막대를 기울여 보고, 터미널에서 좌표를 읽어 계산과 비교합니다.

RViz2는 ROS 2로 들어온 데이터를 3차원 화면에 그립니다. [6장](../06-gazebo/README.md)에서는 Gazebo에 **목표 각도**를 보냈습니다. 이번에는 Gazebo를 끈 채 터미널에서 **현재 각도**를 직접 입력합니다. 같은 각도를 계속 보내면 기울어진 막대가 그대로 멈춰 있습니다.

RViz2가 처음이면 [00 · RViz2 처음부터](../00-rviz/README.md)를 먼저 읽으세요. 이 장은 그 과정의 1, 3, 4단원에서 하는 일을 짧게 줄인 글이고, 도형과 클릭과 카메라는 나오지 않습니다. 과정을 마쳤다면 4절에서 각도 하나가 어느 토픽을 거쳐 화면에 그려지는지 한 번에 되짚어 보세요.

## 1. 네 터미널 준비하기

Ubuntu 26.04와 ROS 2 Lyrical을 기준으로 합니다. [설치 안내](../ros2.md)를 마치고 **같은 환경의 Bash 터미널** 네 개를 엽니다. A는 로봇 설명, B는 각도 입력, C는 RViz2, D는 측정을 맡습니다. 화면을 열 수 없는 환경에서는 C를 건너뛰어도 D에서 좌표를 측정할 수 있습니다.

각 터미널을 **저장소 루트**에서 열고 아래 세 줄을 실행하세요. 같은 컴퓨터에서 도메인 번호가 42인 노드끼리 통신하도록 설정합니다. 마지막 줄의 출력은 네 곳 모두 `lyrical 42 LOCALHOST`입니다. 이 장에서는 컴퓨터의 시계를 쓰므로 `use_sim_time`은 기본값 `false`로 둡니다.

```bash
source /opt/ros/lyrical/setup.bash
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
echo "$ROS_DISTRO" "$ROS_DOMAIN_ID" "$ROS_AUTOMATIC_DISCOVERY_RANGE"
```

터미널 D에서 파일과 패키지를 확인합니다. 첫 줄에서 두 파일 이름이 보이고 나머지는 설치 경로가 출력되면 됩니다. 화면 없이 측정만 한다면 마지막 줄은 건너뛰세요.

```bash
ls tutorials/07-rviz/pendulum.{urdf,rviz}
ros2 pkg prefix robot_state_publisher
ros2 pkg prefix tf2_ros
ros2 pkg prefix rviz2
```

## 2. 수직으로 매달린 진자 띄우기

### A · 로봇 모양과 관절 관계 읽기

[pendulum.urdf](pendulum.urdf)는 로봇의 각 부품(링크)과 연결부(관절)를 적은 XML 파일입니다. 아래 명령은 파일 **내용 전체**를 `robot_description` 매개변수로 전달합니다. 따옴표를 그대로 두세요.

```bash
ros2 run robot_state_publisher robot_state_publisher --ros-args \
  -p robot_description:="$(cat tutorials/07-rviz/pendulum.urdf)"
```

`robot_state_publisher`는 관절 각도를 받아 각 링크의 위치와 방향을 계산하는 노드입니다. 실행한 채로 두고 B로 넘어갑니다.

### B · 각도를 0rad로 고정하기

```bash
ros2 topic pub --rate 10 /joint_states sensor_msgs/msg/JointState \
  '{header: {stamp: now}, name: [pivot], position: [0.0]}'
```

토픽은 노드가 메시지를 주고받는 통로입니다. 지금은 `/joint_states`에 `JointState` 메시지를 초당 10번 보냅니다. `name[0]`인 `pivot`의 각도가 `position[0]`에 들어갑니다. 회전 관절의 단위는 rad입니다. `stamp: now`는 메시지마다 현재 시각을 새로 찍습니다. 뒤늦게 화면이나 측정 도구를 열어도 자세를 받을 수 있도록 **계속 실행**해 두세요.

### C · 화면 열기

WSL 2에서는 C에서 `export QT_QPA_PLATFORM=xcb`부터 실행하세요. 까닭은 [화면을 열 수 있는지 확인하기](../ros2.md#4-화면을-열-수-있는지-확인하기)에 있습니다.

```bash
rviz2 -d tutorials/07-rviz/pendulum.rviz
```

[`-d`로 불러온 설정 파일](pendulum.rviz)에 표시 항목과 시점을 저장해 두었습니다. 격자 위쪽의 회색 받침대 앞에 파란 막대가 수직으로 매달리고, 아래 끝에 주황색 구가 보이는지 확인하세요. 왼쪽 **Displays**에서 다음 항목의 체크를 하나씩 껐다 켜면 각각 무엇을 그리는지 알 수 있습니다.

| 항목 | 화면에서 찾을 것 |
| --- | --- |
| Grid | 한 칸이 0.05m인 격자입니다. 높이 0m를 나타냅니다. |
| RobotModel | URDF의 `visual`에 정의한 받침대, 막대, 끝점입니다. |
| TF | 각 좌표계의 원점과 축입니다. 빨강은 +X, 초록은 +Y, 파랑은 +Z입니다. |

위쪽에서 **Move Camera**를 선택하고 마우스 왼쪽 버튼으로 끌어 시점을 돌려 보세요. 가운데 버튼으로 끌면 중심이 이동하고 휠을 굴리면 확대·축소됩니다. 막대를 놓쳤다면 저장하지 않고 창을 닫은 뒤 위의 `-d` 명령으로 다시 여세요. 이 창에는 RViz2 과정에서 클릭하던 **Start view**가 없습니다. 시점이 바뀌어도 격자 한가운데의 `base` 축을 보면 방향을 알 수 있습니다.

창을 닫을 때 `Save changes to tutorials/07-rviz/pendulum.rviz?`라고 물으면 **Discard**를 누르세요. GNOME 데스크톱에서는 **Close without Saving**으로 표시됩니다. 기본 단추인 **Save**를 누르면 지금의 시점과 표시 항목이 설정 파일에 저장됩니다. 이미 눌렀다면 `git restore tutorials/07-rviz/pendulum.rviz`로 되돌립니다.

### D · 끝점 위치 읽기

```bash
ros2 run tf2_ros tf2_echo base tip -p 4
```

`base`를 기준으로 본 `tip`의 위치와 방향을 초당 한 번 출력합니다. `-p 4`는 소수 넷째 자리까지 표시합니다. 처음에 `Waiting for transform`이 잠시 보일 수 있습니다. **Translation** 행이 아래처럼 나오면 0rad에서 끝점의 높이가 0.15m입니다. D도 실행해 둡니다.

```text
- Translation: [0.0000, 0.0000, 0.1500]
```

## 3. 각도를 바꾸고 좌표 예측하기

**B에서만** `Ctrl+C`를 눌러 기존 발행을 멈춥니다. 이어서 아래 명령을 실행하세요. 같은 관절에 여러 발행자가 값을 보내면 막대가 두 자세 사이를 오갈 수 있습니다.

```bash
ros2 topic pub --rate 10 /joint_states sensor_msgs/msg/JointState \
  '{header: {stamp: now}, name: [pivot], position: [0.5]}'
```

C에서 주황색 끝점이 `base`의 빨간 축을 거슬러 움직이고 높이가 조금 올라갑니다. D에서 두 행을 찾아보세요. 첫 행의 세 수는 순서대로 x, y, z이고, 둘째 행의 가운데 수는 Y축 회전각입니다. `-0.0000`도 0으로 읽습니다.

```text
- Translation: [-0.0959, 0.0000, 0.1745]
- Rotation: in RPY (radian) [0.0000, 0.5000, 0.0000]
```

![RViz2에서 좌표축을 켜고 0.5rad를 보낸 결과. 격자 위의 base보다 tip이 왼쪽에 있습니다.](pendulum.png)

왼쪽의 **Global Status**가 **Ok**인지 확인하세요. 사진처럼 끝점과 축이 겹치면 **TF**만 잠시 꺼 보세요.

왜 x가 음수일까요? [URDF](pendulum.urdf)의 `pivot`은 바닥에서 0.35m 위에 있고 회전축은 `0 1 0`, 즉 +Y입니다. 오른손 엄지를 +Y로 향하게 하고 손가락을 감으면 아래쪽(−Z)을 향하던 막대가 −X 쪽으로 돕니다. 길이 0.2m의 막대를 각도 `q`만큼 돌렸을 때 끝점의 좌표는 다음과 같습니다.

```text
x = -0.2 × sin(q)
y = 0
z = 0.35 - 0.2 × cos(q)
```

**직접 확인해 보기** · B에서 다시 `Ctrl+C`를 누르고 위쪽 화살표로 방금 실행한 명령을 불러오세요. `[0.5]`를 `[-0.5]`로 바꾸고 Enter를 누르기 전에 어느 값의 부호가 바뀔지 예측합니다. D의 결과를 아래 표와 대조하세요.

| `pivot` (rad) | x (m) | y (m) | z (m) |
| ---: | ---: | ---: | ---: |
| 0.0 | 0.0000 | 0.0000 | 0.1500 |
| +0.5 | −0.0959 | 0.0000 | 0.1745 |
| −0.5 | +0.0959 | 0.0000 | 0.1745 |

두 방향 모두 끝점이 약 2.45cm 올라갑니다. 각도를 바꾸어도 회전 중심에서 끝점까지의 거리는 `sqrt(x² + (z − 0.35)²) ≈ 0.2m`입니다.

### 마우스로 각도 바꾸기

B의 발행 명령을 `Ctrl+C`로 멈추고 다음 명령을 실행하세요. A와 C는 그대로 둡니다.

```bash
ros2 run joint_state_publisher_gui joint_state_publisher_gui tutorials/07-rviz/pendulum.urdf
```

새 창의 `pivot` 슬라이더를 움직이면 B에서 보내던 각도를 이 창이 대신 보냅니다.
오른쪽으로 움직여 각도가 양수가 될 때 C의 끝점이 어느 방향으로 움직이는지 보세요.
**Center**를 누르면 0rad로 돌아가고 끝점 높이가 다시 0.15m가 됩니다.
창을 닫으면 발행도 멈춥니다. 다음 절에서는 이 창을 열어 두거나 창을 닫고 B의 원래 명령을 다시 실행하세요.

## 4. 각도 하나가 화면에 도착하는 경로 따라가기

링크마다 붙인 좌표계를 **프레임**이라고 합니다. TF는 프레임 사이의 상대 위치와 방향을 나타내는 변환입니다. `tf2`는 이 변환들을 시각별로 관리하고 이어 붙여 두 프레임 사이의 관계를 구합니다.

```text
base ─── pivot (revolute) ───▶ arm ─── tip_fixed (fixed) ───▶ tip
            /tf                            /tf_static
```

- `base`의 원점은 바닥에 있습니다. 회색 받침대의 중심은 이 좌표계의 `(0, 0.041, 0.35)`m에 있습니다.
- `arm`의 원점은 회전 중심입니다. 막대의 중심은 여기서 막대 방향으로 0.1m 떨어져 있습니다.
- `tip`의 원점은 주황색 구의 중심입니다. [MJCF](../01-mujoco/pendulum.xml)의 측정점 `site`를 RViz2에서도 찾도록 고정 관절과 링크를 추가했습니다. [1장의 변환 결과](../01-mujoco/urdf.md)에는 이 측정점이 빠집니다.

**D에서만** `Ctrl+C`로 `tf2_echo`를 멈추고 아래 명령을 한 줄씩 실행합니다. A와 B는 계속 켜 둡니다. `Unknown topic`이나 `does not appear to be published yet`이 나오거나 발행자·구독자 수가 0이면 5초쯤 뒤 같은 명령을 다시 실행하세요.

```bash
ros2 topic info /joint_states --verbose
ros2 topic echo /joint_states --once
ros2 topic echo /robot_description --once --qos-durability transient_local --qos-reliability reliable
ros2 topic echo /tf --once
ros2 topic echo /tf_static --once --qos-durability transient_local --qos-reliability reliable
```

| 확인할 토픽 | 보낼 때와 받을 때 살펴볼 내용 |
| --- | --- |
| `/joint_states` | 발행자 수가 1이고 구독자에 `robot_state_publisher`가 있습니다. `name`과 `position`에서 B의 값을 찾습니다. |
| `/robot_description` | A가 시작할 때 매개변수로 받은 URDF를 같은 이름의 토픽으로 보냅니다. `data`에 XML 앞부분이 보입니다. |
| `/tf` | A가 관절 상태로 계산한 `base` → `arm` 변환입니다. 회전 중심의 높이는 0.35m로 일정하고 `rotation`이 각도에 따라 바뀝니다. |
| `/tf_static` | A가 보내는 `arm` → `tip` 변환입니다. `arm` 기준으로 `translation.z`는 항상 −0.2m입니다. |

`--once`는 메시지를 한 번 받고 끝냅니다. `/robot_description`과 `/tf_static`은 값이 바뀌지 않는 동안 다시 보낼 필요가 없습니다. 그래서 통신 설정(QoS)에 `transient_local`을 지정해 발행자가 보관 중인 값을 뒤늦게 구독해도 받습니다. `reliable`은 전해지지 않은 메시지를 다시 보내 달라는 설정입니다. 양쪽의 설정이 어긋나면 생기는 일은 [RViz2 과정 8단원](../00-rviz/08-picture.md)에서 봅니다. RViz2의 **RobotModel**은 설명 토픽에서 모양을 읽고 TF를 이용해 각 링크를 화면의 기준 좌표계인 **Fixed Frame**에 배치합니다.

## 5. 두 가지 연습

### 기준을 바꿔 측정하기

D에서 다음을 실행한 채 B에서 각도를 한 번 더 바꿔 보세요. URDF에 적힌 관절 범위인 −1rad부터 +1rad까지 중에서 고르세요. 이 실습에서 각도 입력은 즉시 자세에 반영됩니다. URDF의 속도 한계 2rad/s는 [1장의 예제](../01-mujoco/urdf.md)와 같은 가정이며, RViz2가 막대의 속도를 제어하지는 않습니다.

```bash
ros2 run tf2_ros tf2_echo arm tip -p 4
```

막대가 움직여도 `Translation`은 `[0.0000, 0.0000, -0.2000]`입니다. 기준 좌표계가 막대와 함께 돌기 때문입니다. D에서 `Ctrl+C` 후 `ros2 run tf2_ros tf2_echo base tip -p 4`로 다시 측정하면 x와 z가 앞의 식을 따릅니다.

### 빈 화면에서 표시 항목 구성하기

C에서 기존 RViz2를 닫고 `rviz2`만 실행합니다. 이전 설정이 남아 있으면 아래 항목 중 빠진 것만 추가하세요.

1. 왼쪽 **Displays → Global Options → Fixed Frame**에 `base`를 입력합니다. 이 진자의 프레임 목록에는 `map`이 없습니다.
2. **Add → By display type**에서 **Grid**를 골라 **OK**를 누릅니다. **Plane**을 `XY`, **Cell Size**를 `0.05`로 설정합니다.
3. 같은 방법으로 **RobotModel**을 추가합니다. **Description Source**를 `Topic`, **Description Topic**을 `/robot_description`으로 지정합니다. 토픽 옆 삼각형을 펼쳐 **Durability Policy**가 `Volatile`로 보이면 `Transient Local`로 바꿉니다.
4. **TF**를 추가하고 **Show Names**와 **Show Axes**를 켭니다. **Show Arrows**는 끄고 **Marker Scale**을 `0.25`로 줄이면 작은 진자도 잘 보입니다.
5. **Views → Current View**에서 `Orbit`을 선택합니다. **Distance**를 `0.8`, **Focal Point**의 Z를 `0.19`로 바꾸고 시점을 돌려 보세요. **File → Save Config As**로 자신의 설정을 다른 파일에 저장하면 다음에 `rviz2 -d`로 다시 열 수 있습니다.

## 6. 막힐 때 확인할 곳

| 증상 | 확인 순서 |
| --- | --- |
| `ros2` 또는 패키지를 못 찾습니다. | 해당 터미널에서 1절의 `source`를 실행합니다. 설치 경로가 없으면 [설치 안내](../ros2.md)에서 패키지를 확인합니다. |
| `cat`에서 파일을 못 찾거나 `robot_description`이 비었다고 나옵니다. | A에서 저장소 루트로 이동해 1절의 `ls`부터 다시 확인합니다. |
| `Fixed Frame` 오류가 계속됩니다. | C에서 `base`의 철자를 확인하고 D에서 `ros2 topic echo /tf --once`를 실행합니다. 응답이 없으면 A와 B의 실행 여부, 도메인 번호, `pivot` 철자와 `stamp: now`를 확인합니다. 이 오류를 읽는 방법은 [RViz2 과정 3단원](../00-rviz/03-fixed-frame.md#3-없는-이름을-적고-오류-읽기)에 있습니다. |
| 축은 보이는데 막대가 보이지 않습니다. | **RobotModel → Visual Enabled**를 켭니다. 4절의 `/robot_description` 출력과 5절의 토픽 설정을 비교합니다. |
| 각도가 바뀌지 않거나 튑니다. | D에서 `ros2 topic info /joint_states --verbose`로 발행자가 한 개인지 확인합니다. 이전 실습에서 켜 둔 관절 발행기가 있으면 해당 터미널에서 종료합니다. |
| 창을 열 수 없거나 화면이 비어 있습니다. | WSL 2에서 `Unable to create the rendering window`가 나오면 C에서 `export QT_QPA_PLATFORM=xcb`를 실행하고 다시 엽니다. 그 밖에는 데스크톱이나 컨테이너의 GUI 연결을 확인합니다. 창은 열리지만 진자를 놓쳤다면 C를 저장하지 않고 닫은 뒤 2절의 `-d` 명령으로 시점까지 되돌립니다. 다시 열어도 진자가 없으면 창을 닫고 2절의 `git restore` 명령으로 설정 파일을 되돌린 뒤 다시 엽니다. |

**마치기** · 세 각도에서 끝점 좌표를 확인하고 `arm` 기준 거리와 `base` 기준 높이의 차이를 설명할 수 있으면 됩니다. D와 B에서 실행 중인 명령을 `Ctrl+C`로 멈추고 C의 창을 닫은 뒤 A도 종료하세요.

[8장](../08-bridge/README.md)에서는 Gazebo의 위치 제어기가 목표 각도에 맞춰 각속도를 명령합니다. 브리지가 Gazebo에서 읽은 현재 각도를 `/joint_states`에 보내면 이 장의 URDF와 RViz 설정으로 움직임을 확인할 수 있습니다.

**공식 자료** · [RViz 사용자 안내서](https://docs.ros.org/en/lyrical/Developer-Tools/Visualization/RViz/RViz-User-Guide/RViz-User-Guide.html) · [robot_state_publisher](https://github.com/ros/robot_state_publisher/tree/lyrical) · [JointState 메시지](https://github.com/ros2/common_interfaces/blob/lyrical/sensor_msgs/msg/JointState.msg) · [tf2 입문](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/Working-with-interfaces/Introduction-To-Tf2/Introduction-To-Tf2.html)
