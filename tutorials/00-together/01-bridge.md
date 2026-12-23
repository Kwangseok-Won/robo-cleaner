# 1 · ROS 2에서 Gazebo의 막대를 밀 수 있을까요?

[입문 과정 목차](README.md) · [앞 과정 · Gazebo 처음부터](../00-gazebo/README.md) · [다음 단원 · 같은 제어기](02-same-controller.md) · [용어 사전](../00-mujoco/words.md)

Gazebo 과정에서는 `gz topic`으로 막대를 밀었습니다. ROS 2 과정의 제어기를 이 막대에 연결하려면 ROS 2에서 보낸 토크가 Gazebo까지 가고, 막대의 각도가 ROS 2까지 와야 합니다. 먼저 Gazebo 과정 끝에서 적은 예상을 확인하고, Gazebo와 ROS 2를 이어 막대를 밉니다. 마지막에는 말하는 쪽과 듣는 쪽을 세어, 친구가 잘못 이은 두 군데를 찾아 고칩니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [bar.sdf](../00-gazebo/bar.sdf) | Gazebo 과정 5단원의 막대가 있는 월드입니다. |
| [bridge.yaml](bridge.yaml) | Gazebo와 ROS 2 사이에서 옮길 토픽 세 개를 적은 파일입니다. |
| [bad_bridge.yaml](bad_bridge.yaml) | 두 군데가 틀린 파일입니다. 7절에서 고칩니다. |

터미널 세 개를 열고, 창으로도 보려면 터미널 4까지 엽니다. 터미널마다 `source tutorials/00-gazebo/gz.sh`를 실행하세요. 창이 없어도 결과는 터미널 3의 숫자로 볼 수 있습니다.

## 1. ROS 2에서 같은 이름의 토픽으로 토크 보내기

서버를 실행합니다. `-r`(run)을 붙이면 시간이 흐르는 채로 시작하므로 ▶를 클릭하지 않아도 됩니다.

**터미널 1**

```bash
gz sim -s -r tutorials/00-gazebo/bar.sdf
```

창으로도 보려면 터미널 4에서 `gz sim -g`를 실행하고 주황색 띠를 두 번 클릭하세요.

서버 안의 모터는 토픽 `/model/bar/joint/pivot/cmd_force`로 토크를 듣습니다(Gazebo 과정 5단원). 이번에는 ROS 2의 명령으로 같은 이름의 토픽에 0.1N·m를 보냅니다. 막대는 0.3467rad까지 올라갈까요?

**터미널 2**

```bash
ros2 topic pub --rate 1 /model/bar/joint/pivot/cmd_force std_msgs/msg/Float64 '{data: 0.1}'
```

보낸 횟수가 1초마다 커집니다. 5초쯤 뒤에 막대의 각도를 물어보세요.

**터미널 3**

```bash
gz model -m bar -l arm
```

끝의 두 줄입니다.

```text
    [0.000000 0.000000 0.000000]
    [0.000000 -0.000000 0.000000]
```

막대는 늘어져 있습니다. 토픽의 이름을 잘못 적었을까요? ROS 2와 Gazebo의 목록을 차례로 보세요.

```bash
ros2 topic list
```

```text
/model/bar/joint/pivot/cmd_force
/parameter_events
/rosout
```

맨 윗줄이 없으면 3초 뒤에 다시 실행하세요.

```bash
gz topic -l
```

Gazebo의 목록에는 이름이 14개 있습니다(창을 열었다면 17개). 그 가운데 방금 토크를 보낸 이름만 ROS 2의 목록에도 있으니, 철자는 맞습니다. 두 곳에서 말하는 쪽과 듣는 쪽은 각각 몇일까요?

```bash
ros2 topic info /model/bar/joint/pivot/cmd_force
```

```text
Type: std_msgs/msg/Float64
Publisher count: 1
Subscription count: 0
```

```bash
gz topic -i -t /model/bar/joint/pivot/cmd_force
```

```text
No publishers on topic [/model/bar/joint/pivot/cmd_force]
Subscribers [Address, Message Type]:
  tcp://127.0.0.1:36683, gz.msgs.Double
```

ROS 2에는 말하는 쪽만 있고 Gazebo에는 듣는 쪽만 있습니다. Gazebo는 ROS 2 없이도 쓰는 프로그램이라 메시지를 주고받는 방법이 따로 있습니다. 종류가 다른 무전기 두 대는 똑같이 7번에 맞춰도 서로의 말이 들리지 않습니다. **이름이 같아도 ROS 2의 토픽과 Gazebo의 토픽은 서로 다른 토픽입니다.**

터미널 2의 프로그램을 `Ctrl+C`로 끝내세요.

## 2. 막대의 각도를 ROS 2로 옮기기

한 사람이 두 무전기를 양손에 들고, 한쪽에서 들은 말을 다른 쪽에 되풀이하면 말이 전해집니다. Gazebo와 ROS 2 사이에서 이 일을 하는 프로그램이 **브리지**(bridge, 다리)입니다.

막대의 각도부터 옮깁니다. 각도가 0이면 빈 값과 구별하기 어려우므로, Gazebo의 명령으로 막대를 세워 둡니다.

**터미널 3**

```bash
gz topic -t /model/bar/joint/pivot/cmd_force -m gz.msgs.Double -p 'data: 0.1'
```

이제 브리지를 실행합니다. `ros2 run` 뒤는 패키지와 프로그램의 이름이고(ROS 2 과정 6단원), 작은따옴표 안은 옮길 토픽입니다.

**터미널 2**

```bash
ros2 run ros_gz_bridge parameter_bridge '/world/lab/model/bar/joint_state@sensor_msgs/msg/JointState[gz.msgs.Model'
```

| 적은 것 | 뜻 |
| --- | --- |
| `/world/...` | 각도를 알리는 Gazebo의 토픽입니다. ROS 2에서도 같은 이름을 씁니다. |
| `@sensor_...` | ROS 2의 메시지 형식입니다. |
| `[gz.msgs...` | Gazebo의 메시지 형식입니다. |

대괄호는 방향을 나타냅니다. `[`는 오른쪽, 즉 Gazebo의 형식 쪽으로 열려 있고, 브리지는 열린 쪽에서 듣습니다. 그래서 `[`는 Gazebo에서 ROS 2로, `]`는 ROS 2에서 Gazebo로 옮깁니다. 브리지는 말을 옮기면서 메시지 형식도 바꿉니다.

터미널 2에는 한 줄이 나옵니다.

```text
[INFO] [1797989008.971084595] [ros_gz_bridge]: Creating GZ->ROS Bridge: [/world/lab/model/bar/joint_state (gz.msgs.Model) -> /world/lab/model/bar/joint_state (sensor_msgs/msg/JointState)] (Lazy 0)
```

`Creating`부터 읽으세요. 화살표의 왼쪽이 듣는 토픽, 오른쪽이 말하는 토픽입니다. 끝의 `(Lazy 0)`은 건너뜁니다.

모터는 지금 0.1N·m로 밀고 있습니다. ROS 2에서 메시지 하나를 들으면 `position`과 `effort`에 무엇이 적혀 있을까요?

**터미널 3**

```bash
ros2 topic echo /world/lab/model/bar/joint_state sensor_msgs/msg/JointState --once
```

`header` 아래만 옮겼습니다.

```text
name:
- pivot
position:
- 0.34669289161623096
velocity:
- -1.7566666319449537e-15
effort:
- 0.0
---
```

`position`이 0.3467로 반올림되면 맞습니다. Gazebo의 각도가 ROS 2로 건너왔습니다. 모터가 밀고 있는데도 `effort`는 0.0입니다. Gazebo의 `joint_state`에는 토크가 없으니(Gazebo 과정 8단원), 앞으로도 여기에서 토크를 읽지 마세요.

## 3. 파일에 적은 토픽 세 개 옮기기

이제 토크를 반대쪽으로 옮기고, 각도는 ROS 2 과정의 제어기가 듣는 `/joint_states`로 알리려고 합니다. 이렇게 적을 것이 늘면 명령 대신 파일에 적습니다. [bridge.yaml](bridge.yaml)을 여세요. ROS 2 과정 7단원의 launch 파일처럼 YAML이고, `-`마다 토픽이 하나씩 시작됩니다. 첫째는 각도입니다.

```yaml
# Gazebo tells the angle of the bar, ROS 2 hears it.
- gz_topic_name: /world/lab/model/bar/joint_state
  gz_type_name: gz.msgs.Model
  ros_topic_name: /joint_states
  ros_type_name: sensor_msgs/msg/JointState
  direction: GZ_TO_ROS
```

`gz_`로 시작하는 두 줄은 Gazebo의, `ros_`로 시작하는 두 줄은 ROS 2의 토픽과 형식이고, `direction`은 방향입니다. Gazebo의 토픽은 서버가 쓰는 이름 그대로 적어야 하지만, ROS 2의 토픽에는 새 이름을 붙여도 됩니다. 둘째는 토크입니다.

```yaml
# ROS 2 tells a torque in N·m, Gazebo pushes the bar with it.
- ros_topic_name: /torque
  ros_type_name: std_msgs/msg/Float64
  gz_topic_name: /model/bar/joint/pivot/cmd_force
  gz_type_name: gz.msgs.Double
  direction: ROS_TO_GZ
```

브리지는 `/torque`로 들은 숫자를, 모터가 듣는 `cmd_force`로 말합니다. 셋째는 시뮬레이션 시간을 ROS 2로 옮기는 `/clock`이고, 2단원에서 씁니다.

이 파일로 실행하면 터미널 2에 몇 줄이 나오고, 화살표는 저마다 어느 쪽을 가리킬까요? 2절의 브리지를 `Ctrl+C`로 끝내고 실행하세요. `config_file`은 파일을 알려 주는 매개변수입니다(ROS 2 과정 4단원).

**터미널 2**

```bash
ros2 run ros_gz_bridge parameter_bridge --ros-args -p config_file:=tutorials/00-together/bridge.yaml
```

줄마다 `Creating`부터 옮겼습니다.

```text
Creating GZ->ROS Bridge: [/world/lab/model/bar/joint_state (gz.msgs.Model) -> /joint_states (sensor_msgs/msg/JointState)] (Lazy 0)
Creating ROS->GZ Bridge: [/torque (std_msgs/msg/Float64) -> /model/bar/joint/pivot/cmd_force (gz.msgs.Double)] (Lazy 0)
Creating GZ->ROS Bridge: [/clock (gz.msgs.Clock) -> /clock (rosgraph_msgs/msg/Clock)] (Lazy 0)
```

토픽이 셋이라 세 줄이고, 둘째 줄의 화살표만 `ROS->GZ`입니다. 브리지를 실행할 때마다 줄의 수와 화살표를 파일과 비교하세요.

```mermaid
flowchart TB
    server["터미널 1<br />Gazebo의 서버"] -->|"joint_state<br />각도"| bridge["터미널 2<br />브리지"]
    bridge -->|"cmd_force<br />토크"| server
    bridge -->|"/joint_states<br />각도"| mine["터미널 3<br />내 ROS 2 프로그램"]
    mine -->|"/torque<br />토크"| bridge
```

## 4. ROS 2에서 막대 밀기

막대는 아직 0.1N·m로 0.3467rad에 서 있습니다. ROS 2에서 절반인 0.05N·m를 보내면 막대는 더 올라갈까요, 내려올까요? 몇 rad에 설지도 적으세요.

**터미널 3**

```bash
ros2 topic pub --rate 1 /torque std_msgs/msg/Float64 '{data: 0.05}'
```

5초쯤 뒤에 `Ctrl+C`로 끝내고 각도를 들으세요.

```bash
ros2 topic echo /joint_states sensor_msgs/msg/JointState --once
```

`position`만 옮겼습니다.

```text
position:
- 0.17072277754931864
```

`position`이 0.1707로 반올림되면 맞습니다. 막대는 내려왔습니다.

![Gazebo의 창. ROS 2에서 보낸 0.05N·m를 받은 막대가 왼쪽으로 0.1707rad 기울어 서 있습니다. 붉은 점선은 0.1N·m로 서 있던 자리, 0.3467rad입니다.](img/bridge-push.png)

모터는 토크를 더하지 않고 마지막에 받은 토크로만 밀며, 보내던 프로그램이 끝나도 그 토크를 기억합니다(Gazebo 과정 5단원). 여기서 버티는 토크 0.2943 × sin(0.1707)은 0.05N·m입니다. 터미널 2에 새로 나온 `Passing message from ROS` 줄은 첫 메시지를 Gazebo로 넘겼다는 뜻입니다.

**ROS 2에서도 Gazebo의 막대를 밀 수 있습니다. 브리지가 ROS 2의 토픽에서 들은 토크를, 모터가 듣는 Gazebo의 토픽으로 옮겨 말하면 됩니다.**

연결을 시험할 때는 이렇게 앞에서와 다른 값을 보내세요. 0.1을 다시 보내면 막대가 그대로라서 토크가 건너갔는지 알 수 없습니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하고 1절의 서버와 3절의 브리지를 실행하세요.

## 5. Gazebo를 끝내고 말하는 쪽 세기

ROS 2 과정 7단원에서는 시뮬레이터를 끝내자 `/joint_states`로 말하는 쪽이 0이 되었습니다. 이번에도 그럴까요? 예상한 뒤 창이 열려 있으면 닫고, 터미널 1에서 `Ctrl+C`를 누르세요. 브리지는 그대로 둡니다.

**터미널 3**

```bash
ros2 topic info /joint_states
```

```text
Type: sensor_msgs/msg/JointState
Publisher count: 1
Subscription count: 0
```

이번에는 1입니다. `/joint_states`로 말하던 것은 처음부터 브리지였습니다. 무전기를 든 사람은 건너편이 조용해져도 자리를 지킵니다. 터미널 2에도 끊겼다는 말이 없습니다. 끊긴 곳은 `gz topic`으로 세어야 보입니다.

```bash
gz topic -i -t /world/lab/model/bar/joint_state
```

```text
No publishers on topic [/world/lab/model/bar/joint_state]
Subscribers [Address, Message Type]:
  tcp://127.0.0.1:39859, gz.msgs.Model
```

말하던 서버가 없고, 듣는 브리지만 남았습니다. **브리지가 있으면 Gazebo가 끝나도 ROS 2에서 센 수는 그대로입니다.**

## 6. 네 숫자로 끊긴 곳 찾기

그래서 양쪽에서 두 숫자씩, 메시지가 지나는 차례대로 **네 숫자**를 셉니다.

| 자리 | 각도가 지날 때 | 토크가 지날 때 |
| --- | --- | --- |
| ① 말함 | Gazebo · 서버 | ROS 2 · 내 프로그램 |
| ② 들음 | Gazebo · 브리지 | ROS 2 · 브리지 |
| ③ 말함 | ROS 2 · 브리지 | Gazebo · 브리지 |
| ④ 들음 | ROS 2 · 내 프로그램 | Gazebo · 모터 |

![각도가 지나는 길의 네 숫자. 이어졌을 때는 1, 1, 1, 0이고 Gazebo를 끝낸 뒤에는 0, 1, 1, 0입니다. ROS 2에서 센 ③과 ④는 똑같습니다.](img/bridge-four-numbers.png)

①부터 읽어 0이 처음 나오는 자리가 끊긴 곳입니다. 1절의 토크는 1, 0, 0, 1이었으니 ②의 브리지에서 끊겼습니다. 서버나 모터의 자리이면 터미널 1을 보고, 브리지의 자리이면 브리지가 적은 줄과 파일에 적은 이름, 방향을 봅니다. 내 프로그램의 자리는 아직 실행하지 않았다면 0이어도 됩니다.

터미널 1에서 서버만 다시 실행하고, 3초 뒤에 각도의 네 숫자를 세어 보세요. 첫 명령에 ①과 ②가, 둘째 명령에 ③과 ④가 나옵니다.

**터미널 3**

```bash
gz topic -i -t /world/lab/model/bar/joint_state
```

```bash
ros2 topic info /joint_states
```

토크도 같은 차례로 셉니다. 지금은 토크를 보내는 프로그램이 없습니다. 어느 자리가 0일까요?

```bash
ros2 topic info /torque
```

```bash
gz topic -i -t /model/bar/joint/pivot/cmd_force
```

각도는 1, 1, 1, 0이고 토크는 0, 1, 1, 1입니다. 두 0은 모두 내 프로그램의 자리입니다.

살펴보는 순서(Gazebo 과정 6단원)의 1단계에서는 이제 브리지가 적은 줄과 화살표도 읽고, 3단계에서는 네 숫자를 셉니다. 다음 단원부터 브리지의 줄은 터미널 1에 나옵니다. 시간이 멈춰 있으면 네 숫자가 모두 맞아도 막대는 움직이지 않으니, 2단계도 빠뜨리지 마세요.

## 7. 친구의 파일에서 틀린 두 군데 찾기

친구가 베껴 적은 파일로 브리지를 실행했습니다. 오류는 없는데 `/joint_states`로 각도가 들리지 않고, `/torque`로 토크를 보내도 막대가 움직이지 않습니다. 복사본으로 같은 상태를 만든 뒤, `bridge.yaml`과 비교하지 말고 네 숫자로 틀린 두 군데를 찾아 고치세요. 서버는 두고 3절의 브리지만 먼저 끝냅니다.

**터미널 3**

```bash
cp tutorials/00-together/bad_bridge.yaml logs/bridge.yaml
```

**터미널 2**

```bash
ros2 run ros_gz_bridge parameter_bridge --ros-args -p config_file:=logs/bridge.yaml
```

브리지는 시작할 때만 파일을 불러오므로, 고치면 저장하고 다시 실행합니다. `/torque`로 `-0.05`를 보내고 5초쯤 뒤에 `/joint_states`의 `position`이 −0.1707로 반올림되면 다 고친 것입니다.

<details>
<summary>풀이</summary>

토크를 보내던 프로그램을 끝내고 세면 이렇습니다.

| | ① | ② | ③ | ④ |
| --- | --- | --- | --- | --- |
| 각도 | 1 | 0 | 1 | 0 |
| 토크 | 1 | 0 | 0 | 2 |

두 줄 모두 ②가 0입니다. 브리지가 들어야 할 토픽을 듣지 않습니다.

**각도** · `gz topic -l`에는 이름이 비슷한 `/world/lab/model/bar/joint_states`가 하나 더 있습니다. 브리지가 이 이름의 토픽을 듣고 있습니다. 3번째 줄에서 끝의 `s`를 지웁니다.

**토크** · 보내던 프로그램을 끝냈는데도 ①이 1이고, ④는 2입니다. 브리지가 `/torque`로 말하고 `cmd_force`를 듣고 있으니 방향이 거꾸로입니다. 13번째 줄을 고칩니다.

```yaml
  direction: ROS_TO_GZ
```

터미널 2의 화살표 세 개가 모두 `GZ->ROS`인 것으로도 알 수 있습니다.

</details>

마쳤으면 터미널 2와 1의 프로그램을 끝내고 창도 닫으세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 브리지(bridge) | 한쪽의 토픽에서 들은 메시지를 다른 쪽의 형식으로 바꿔, 그쪽의 토픽으로 말해 주는 프로그램 | 터미널 2 |
| `gz sim -r` | 시간이 흐르는 채로 시작하라는 표시 | 1절의 서버 |
| `@`, `[`, `]` | 브리지에 토픽을 한 줄로 적을 때 쓰는 표시. `@` 뒤는 ROS 2의 형식이고, `[`는 ROS 2로, `]`는 Gazebo로 옮김 | 2절의 명령 |
| `config_file` | 옮길 토픽을 적은 파일을 브리지에 알려 주는 매개변수 | 3절의 명령 |
| `direction` | 그 파일에 적는 방향. `GZ_TO_ROS`와 `ROS_TO_GZ` | 3절의 두 토픽 |
| 네 숫자 | 메시지가 지나는 차례대로 센 말하는 쪽과 듣는 쪽의 수. 0이 처음 나오는 자리가 끊긴 곳 | 6절의 표 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 브리지를 실행하는 명령을 입력했는데 터미널 2에 `Creating` 줄이 새로 나오지 않습니다. | 앞의 프로그램이 아직 실행 중이라 새로 입력한 줄은 실행되지 않았습니다. `Ctrl+C`로 끝내고 다시 입력하세요. |
| 2절의 `position`이 0.0이고 `header`의 `sec`도 0입니다. | 서버를 `-r` 없이 실행해 시간이 멈춰 있습니다. 시간을 흐르게 하고(Gazebo 과정 2단원) 5초 뒤에 다시 들으세요. |
| 2절의 `position`이 0.0인데 `sec`는 0이 아닙니다. | 막대가 늘어져 있습니다. 2절의 첫 명령으로 0.1을 보내고 5초 뒤에 다시 들으세요. |
| 2절에서 화살표가 `ROS->GZ`이고 `ros2 topic echo`는 기다리기만 합니다. | `[` 대신 `]`를 적어 방향이 거꾸로입니다. |
| 2절의 브리지를 끝냈는데도 3절에서 터미널 2에 아무것도 나오지 않습니다. | `config_file`의 철자가 다릅니다. 브리지는 모르는 매개변수를 받아도 알려 주지 않습니다. |
| 4절에서 토크를 보내도 `position`이 0.3467에서 바뀌지 않습니다. | 토크가 건너가지 않았습니다. 보낸 토픽의 철자를 `/torque`와 비교하세요. |
| 4절의 막대가 0.7472rad에 섭니다. | 0.05 대신 0.5를 보냈습니다. 0.5N·m는 모터의 한계 0.2에서 잘립니다. |
| 각도가 글과 조금 다르고, 다시 들으면 또 다릅니다. | 막대가 아직 흔들리는 중입니다. 몇 초 뒤에 다시 들으세요. |
| `ros2 topic echo`가 아무것도 적지 않고 기다립니다. | `Ctrl+C`로 끝내고 6절처럼 네 숫자를 세어 보세요. 서버나 브리지가 끝나 있을 때가 많습니다. |
| 목록에 이름이 모자라거나 센 수가 글과 다릅니다. | 프로그램을 막 실행했거나 끝냈습니다. 3초 뒤에 같은 명령을 한 번 더 실행하세요. 드물게는 ROS 2가 끝낸 프로그램까지 20초쯤 더 셉니다. |
| `Unknown topic '/joint_states'`가 나옵니다. | 이 토픽으로 말하는 쪽도 듣는 쪽도 없습니다. 5절에서 서버 대신 터미널 2의 브리지를 끝냈다면 3절의 명령으로 다시 실행하세요. |
| 7절에서 고쳤는데 네 숫자가 그대로입니다. | 저장하지 않았거나, 브리지를 다시 실행하지 않았거나, 원래 `bad_bridge.yaml`로 실행했습니다. |
| 7절에서 고친 뒤 터미널 2에 네 줄이 나옵니다. | `direction`의 철자가 다릅니다. 방향이 적혀 있지 않은 토픽은 양쪽으로 모두 옮깁니다. |
| 7절에서 `yaml-cpp: error at line`이 나오고 브리지가 끝납니다. | `line` 뒤의 수가 줄 번호입니다. 그 줄이나 그 위의 토픽에서 줄 앞의 빈칸 수가 다르거나 `:` 뒤에 빈칸이 없습니다. |
| `Failed to create a bridge for topic`이 나옵니다. | 형식의 철자가 틀렸거나 작은따옴표 안에 빈칸이 있습니다. |
| `Could not parse config: failed to open file`이 1초마다 나옵니다. | 대괄호 안에 적힌 파일이 없습니다. 이름이 틀렸거나 저장소 루트가 아닌 폴더에서 실행했습니다. |
| 긴 도움말이 나오고 `Process exited with failure 255`로 끝납니다. | `--ros-args`가 빠졌습니다. |
| 창이 닫히고 터미널 4에 `Segmentation fault`가 나옵니다. | 창을 열어 둔 채 서버만 다시 실행했습니다. 서버가 실행 중이면 `gz sim -g`로 창만 다시 여세요. |
| 터미널 1에 `Another world of the same name is running`이 나오고, 각도를 들을 때마다 전혀 다른 수가 섞여 나옵니다. | 앞에서 실행한 서버가 남아 있습니다. 두 서버를 모두 끝내고 하나만 다시 실행하세요. 남은 서버를 찾는 방법은 Gazebo 과정 2단원의 같은 표에 있습니다. |
| `gz: command not found`, `ros2: command not found` | 이 터미널에서 `gz.sh`를 실행하지 않았습니다. |

## 확인하고 넘어가기

1. `ros2 topic info /joint_states`의 `Publisher count`가 1입니다. Gazebo가 실행 중이라고 말할 수 있을까요?
2. 막대가 0.1707rad에 서 있을 때 터미널 2의 브리지를 끝냅니다. 막대는 떨어질까요? `/joint_states`로는 무엇이 들릴까요? (Gazebo 과정 5단원)
3. 서버를 `-r` 없이 실행하고 `/torque`로 0.05를 보냅니다. 네 숫자와 막대의 각도는 어떻게 될까요? (Gazebo 과정 2단원)
4. `bridge.yaml`의 복사본에 `cmd_force`를 `cmd_forse`로 잘못 적었습니다. 토크를 보내는 동안 세면 네 숫자에서 0은 어느 자리에 나올까요?
5. 1절의 `ros2 topic pub` 명령을 한 글자도 고치지 않고 막대를 0.3467rad까지 올리려고 합니다. 2절의 브리지 명령에서 작은따옴표 안을 어떻게 바꿔 적을까요?

<details>
<summary>답</summary>

1. 없습니다. 그 하나는 브리지이고, Gazebo가 끝나도 남아 있습니다. `gz topic -i`로 ①까지 세어야 합니다.
2. 그대로 서 있습니다. 토크를 기억하는 것은 서버 안의 모터입니다. `/joint_states`로는 아무것도 들리지 않습니다. 말하던 브리지가 없기 때문입니다.
3. 네 숫자는 이어졌을 때와 같은데 각도는 0입니다. 시간이 멈춰 있기 때문입니다. 시간을 흐르게 하면 모터가 받아 둔 토크로 밀어 막대가 0.1707rad에 섭니다.
4. ③입니다. 브리지는 `/torque`를 듣지만 `cmd_forse`로 말하므로, `cmd_force`로 말하는 쪽이 없습니다.
5. `'/model/bar/joint/pivot/cmd_force@std_msgs/msg/Float64]gz.msgs.Double'`로 적습니다. 두 형식은 1절에서 양쪽을 셀 때 나왔습니다. ROS 2에서 Gazebo로 옮기므로 `]`를 적습니다.

</details>

이제 Gazebo와 ROS 2의 토픽을 잇고, 조용할 때 끊긴 곳을 찾을 수 있습니다. 다음 단원에서는 손으로 보내던 토크를 ROS 2 과정의 제어기에 맡깁니다. 이 단원에서는 토크를 보내던 프로그램을 끝내도 막대가 그대로 서 있었습니다. 제어기를 꺼도 서 있을까요? 예상을 적어 두세요. [다음 단원](02-same-controller.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**파란 차를 ROS 2에서 움직이기** · Gazebo 과정 8단원의 차는 `/model/vehicle_blue/cmd_vel`로 속도를 들었습니다. 이번에는 ROS 2에서 0.4m/s를 보내 차를 움직여 보세요.

**터미널 1**

```bash
gz sim -s -r diff_drive.sdf
```

브리지에 적을 이름과 Gazebo의 형식은 `gz topic -i`로 알 수 있습니다. 짝이 되는 ROS 2의 형식은 브리지와 함께 설치된 `bridge_types`에 묻습니다.

**터미널 3**

```bash
ros2 run ros_gz_bridge bridge_types --get-gz-to-ros gz.msgs.Twist
```

```text
geometry_msgs/msg/Twist
```

2절의 명령을 고쳐 터미널 2에서 실행하고, 터미널 3에서 `'{linear: {x: 0.4}}'`를 보내세요. `gz model -m vehicle_blue -p`를 두 번 실행해 x가 커지면 맞습니다.

<details>
<summary>풀이</summary>

ROS 2에서 Gazebo로 옮기므로 `]`를 적습니다.

**터미널 2**

```bash
ros2 run ros_gz_bridge parameter_bridge '/model/vehicle_blue/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist'
```

**터미널 3**

```bash
ros2 topic pub --rate 1 /model/vehicle_blue/cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.4}}'
```

보내는 프로그램을 끝내도 차는 계속 갑니다. `x: 0.0`을 보내면 멈춥니다.

</details>

다 봤으면 터미널 2와 1의 프로그램을 끝내세요.

**공식 문서의 예제 읽기** · [공식 문서](https://gazebosim.org/docs/jetty/ros2_integration/)의 첫 예제는 대괄호 자리에도 `@`를 적습니다. 양쪽으로 모두 옮기라는 뜻입니다. 이 과정에서는 토픽마다 한쪽으로만 옮깁니다.
