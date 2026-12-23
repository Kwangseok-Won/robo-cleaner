# 2 · 제어기는 시뮬레이터가 바뀐 것을 알아차릴까요?

[입문 과정 목차](README.md) · [앞 단원 · 브리지](01-bridge.md) · [다음 단원 · 두 막대 비교하기](03-two-bars.md) · [용어 사전](../00-mujoco/words.md)

ROS 2 과정에서 MuJoCo의 막대를 세우던 제어기를 한 글자도 고치지 않고 Gazebo의 막대에 연결합니다. 막대는 전과 같은 각도에 설까요? 제어기를 실행해 둔 채 시뮬레이터만 바꾸면 제어기가 알아차릴까요? 두 질문에 답한 다음에는 제어기를 끄고 막대를 지켜봅니다. 마지막에는 월드 파일의 한 줄을 고쳐, 닿지 못하던 목표에 막대를 세웁니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [gazebo.launch.yaml](gazebo.launch.yaml) | Gazebo의 서버와 브리지, `motor.py`를 명령 하나로 실행합니다. |
| [motor.py](motor.py) | 제어기의 명령에서 토크를 꺼내 Gazebo의 모터에 전합니다. |
| [controller.py](../00-ros2/controller.py), [simulator.py](../00-ros2/simulator.py) | ROS 2 과정에서 쓴 제어기와 시뮬레이터입니다. |

터미널 세 개를 열고, 창으로도 보려면 터미널 4까지 엽니다. 터미널마다 `source tutorials/00-gazebo/gz.sh`를 실행하세요. 창이 없어도 결과는 터미널 1의 숫자로 볼 수 있습니다.

## 1. 서버와 브리지를 명령 하나로 실행하기

1단원에서는 서버와 브리지가 터미널을 하나씩 썼습니다. 이번에는 제어기도 실행해야 하므로, 서버와 브리지를 launch 파일로 묶어 실행합니다(ROS 2 과정 7단원). [gazebo.launch.yaml](gazebo.launch.yaml)에 서버는 이렇게 적혀 있습니다.

```yaml
  # The server moves the bar. When it ends, everything ends.
  - executable:
      name: gazebo
      cmd: gz sim -s -r $(var world)
      output: screen
      on_exit: shutdown
```

`cmd`는 1단원에서 입력한 명령입니다. `$(var world)`에는 월드 파일의 이름이 들어가고, 따로 적지 않으면 `bar.sdf`입니다. `on_exit: shutdown`은 서버가 끝나면 나머지도 모두 끝내라는 뜻입니다. 그 아래에는 1단원의 `bridge.yaml`을 불러오는 브리지와, 4절에서 읽을 `motor.py`가 적혀 있습니다.

**터미널 1**

```bash
ros2 launch tutorials/00-together/gazebo.launch.yaml
```

실행 기록에 관한 두 줄은 뺐고, 브리지의 긴 줄은 `...`로 줄였습니다.

```text
[INFO] [gazebo-1]: process started with pid [155]
[INFO] [parameter_bridge-2]: process started with pid [156]
[INFO] [motor-3]: process started with pid [157]
...
[motor-3] waiting for the angle of the bar
[motor-3] t=0.27 s  angle=+0.0000 rad  asked=+0.0000 N·m
...
[motor-3] t=1.25 s  angle=+0.0000 rad  asked=+0.0000 N·m
[motor-3] t=2.25 s  angle=+0.0000 rad  asked=+0.0000 N·m
```

1초에 한 줄씩 적는 것은 `motor.py`입니다. `t`는 Gazebo의 시뮬레이션 시간, `angle`은 막대의 각도, `asked`는 Gazebo에 부탁한(asked) 토크입니다. `waiting`이 든 줄은 아직 각도를 듣지 못했다는 뜻이고, 시작할 때 몇 번 나올 수 있습니다. `t`가 커지면 다음으로 넘어가세요.

창으로 보려면 터미널 4에서 `gz sim -g`를 실행하고 주황색 띠를 두 번 클릭합니다.

## 2. 고치지 않은 제어기 연결하기

제어기는 `/joint_states`로 각도를 듣고 `/joint_command`로 토크를 보냅니다. 처음 설정은 목표 0.5rad, 비례 이득 0.8이고, 이 설정으로 막대를 민 적이 두 번 있습니다.

- ROS 2 과정 4단원에서 MuJoCo의 막대는 0.3677rad에 섰습니다.
- Gazebo 과정 7단원에서 Gazebo의 막대는 0.3677rad를 지나 계속 올라갔습니다.

이번에는 어느 쪽과 같을까요? 골라 적고 실행하세요.

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py
```

제어기는 아무것도 적지 않으니 터미널 1을 보세요.

```text
[motor-3] t=6.23 s  angle=+0.4745 rad  asked=+0.0204 N·m
[motor-3] t=7.23 s  angle=+0.3466 rad  asked=+0.1228 N·m
[motor-3] t=8.23 s  angle=+0.3703 rad  asked=+0.1037 N·m
[motor-3] t=9.23 s  angle=+0.3678 rad  asked=+0.1057 N·m
[motor-3] t=10.23 s  angle=+0.3676 rad  asked=+0.1059 N·m
[motor-3] t=11.23 s  angle=+0.3678 rad  asked=+0.1057 N·m
[motor-3] t=12.21 s  angle=+0.3677 rad  asked=+0.1058 N·m
[motor-3] t=13.21 s  angle=+0.3677 rad  asked=+0.1058 N·m
```

+0.3677과 +0.1058이 되풀이되면 다음으로 넘어가세요. 그 앞의 숫자는 실행할 때마다 다릅니다.

ROS 2 과정에서 본 두 수입니다. 토크를 정하는 규칙이 같고, 막대의 질량과 길이도 같기 때문입니다. Gazebo 과정 7단원에서 막대를 더 올린 것은 월드에 넣은 제어기의 적분 이득이었습니다. `bar.sdf`에는 그런 제어기가 없습니다.

이어서 제동 토크와 버티는 토크를 켭니다. MuJoCo의 막대로 구한 0.2943을 그대로 쓰면 막대는 어디에 설까요?

**터미널 3**

```bash
ros2 param set /controller kd 0.08 gravity 0.2943
```

`Node not found`가 나오면 3초 뒤에 한 번 더 실행하세요. 막대가 +0.5000rad에 서고 `asked`가 +0.1411이면 맞습니다.

## 3. 제어기를 실행해 둔 채 시뮬레이터 바꾸기

터미널 2는 건드리지 않고 시뮬레이터만 바꿉니다. 창이 열려 있으면 닫고, 터미널 1에서 `Ctrl+C`를 누르세요. 서버와 브리지, `motor.py`가 함께 끝납니다. 이어서 ROS 2 과정의 시뮬레이터를 실행하면 제어기는 오류를 낼까요, 끝날까요, MuJoCo의 막대를 세울까요?

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator.py
```

```text
t=0.0 s  angle=+0.5000 rad  torque=+0.0000 N·m
t=1.0 s  angle=+0.0820 rad  torque=+0.2000 N·m
t=2.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
t=3.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

+0.5000과 +0.1411이 되풀이되면 맞습니다. 막대는 시뮬레이터와 제어기가 서로를 찾을 때까지 떨어집니다. 빨리 찾으면 떨어지는 것이 보이지 않고, 늦게 찾으면 몇 초 늘어져 있다가 올라옵니다. 터미널 2는 조용하고, 제어기도 설정도 건드리지 않았습니다.

**제어기에는 토픽으로 오는 숫자만 보이므로, 시뮬레이터가 바뀌어도 알아차리지 못합니다.** 그 숫자를 누가 계산했는지는 메시지에 적혀 있지 않습니다.

![MuJoCo의 막대와 Gazebo의 막대. 색과 바닥은 다르지만 똑같이 기울어 있고, 제어기가 들은 각도 0.5000rad와 보낸 토크 0.1411N·m도 같습니다.](img/same-controller-bars.png)

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 4절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하고 1절과 2절의 세 명령을 실행하세요.

## 4. 제어기와 모터 사이의 프로그램 읽기

남은 절에서는 Gazebo의 막대를 씁니다. 3절의 시뮬레이터가 아직 실행 중이면 `Ctrl+C`로 끝내고 1절의 launch 명령을 실행하세요. 막대가 0.5rad에 서면 창도 다시 열어 보세요.

제어기는 `/joint_command`로 말하는데, 1단원에서 모터까지 간 것은 `/torque`로 보낸 토크였습니다. 누가 두 토픽을 이었을까요? 하나씩 들어 보세요.

**터미널 3**

```bash
ros2 topic echo /joint_command sensor_msgs/msg/JointState --once
```

`header` 아래만 옮겼습니다. `A message was lost!!!`가 먼저 나오면 이어서 나온 메시지를 읽으세요.

```text
name:
- pivot
position: []
velocity: []
effort:
- 0.14109493601121695
---
```

```bash
ros2 topic echo /torque std_msgs/msg/Float64 --once
```

```text
data: 0.14109493601121695
---
```

두 수가 모두 0.1411로 반올림되면 맞습니다. 토크는 같은데 형식이 다릅니다. 제어기의 명령은 관절이 여럿일 때도 쓰는 형식이라 이름과 토크를 목록으로 적지만, Gazebo의 모터는 숫자 하나만 받습니다. 브리지는 형식을 바꿔 적을 뿐, 목록에서 숫자를 꺼내지는 못합니다. 그래서 제어기와 브리지 사이에 `motor.py`를 두었고, 앞으로 **모터 노드**라고 부르겠습니다.

```mermaid
flowchart TB
    controller["터미널 2<br />제어기"] -->|"/joint_command<br />이름과 토크의 목록"| motor["터미널 1<br />모터 노드"]
    motor -->|"/torque<br />숫자 하나"| bridge["터미널 1<br />브리지"]
    bridge -->|"토크"| server["터미널 1<br />Gazebo의 서버"]
    server -->|"각도"| bridge
    bridge -->|"/joint_states<br />각도"| controller
```

[motor.py](motor.py)의 함수 `receive`는 명령이 올 때마다 불립니다. 그 안의 두 줄이 목록의 첫째 값을 꺼내 `/torque`로 보냅니다.

```python
    torque.data = command.effort[0]
    torque_publisher.publish(torque)
```

제어기를 고치지 않아도 되었던 것은, 제어기가 쓰는 각도와 각속도와 토크를 Gazebo 쪽도 `simulator.py`와 똑같이 말하고 듣기 때문입니다. 말하는 쪽과 듣는 쪽이 똑같이 정해 두어야 하는 것을 **약속**이라고 부르겠습니다.

| 약속 | 이 막대에서 정한 것 | 어긋나면 |
| --- | --- | --- |
| 이름 | `/joint_states`, `/joint_command` | 서로 듣지 못합니다. |
| 형식 | `JointState` | 메시지가 전해지지 않습니다. |
| 단위 | rad, rad/s, N·m | 오류 없이 엉뚱한 토크로 밉니다. |
| 부호 | 처음 화면에서 왼쪽이 + | 오류 없이 반대쪽으로 밉니다. |
| 0rad인 자세 | 막대가 똑바로 늘어진 자세 | 오류 없이 다른 자리에 섭니다. |

이름과 형식은 `ros2 topic info`로 확인할 수 있습니다. 단위와 부호, 0rad인 자세는 ROS 2가 모르므로 사람이 막대를 보고 확인합니다.

이제 `/torque`로 말하는 쪽은 모터 노드입니다. 그래서 제어기가 연결되지 않아도 1단원의 네 숫자에는 0이 나오지 않습니다. 막대가 늘어져 있으면 `ros2 topic info /joint_command`로 제어기부터 세어 보세요.

## 5. 제어기를 끄고 막대 지켜보기

Gazebo의 모터는 마지막 토크를 언제까지나 기억했고(Gazebo 과정 5단원), ROS 2 과정의 시뮬레이터는 명령이 0.5초 끊기면 모터를 껐습니다. 지금 제어기를 끄면 막대는 어느 쪽처럼 될까요? 1단원 끝에서 적은 예상을 다시 보고, 터미널 2에서 `Ctrl+C`를 누른 뒤 터미널 1을 보세요.

```text
[motor-3] t=13.25 s  angle=+0.5000 rad  asked=+0.1411 N·m
[motor-3] t=14.25 s  angle=-0.0636 rad  asked=+0.0000 N·m
[motor-3] t=15.25 s  angle=-0.0194 rad  asked=+0.0000 N·m
[motor-3] t=16.25 s  angle=+0.0015 rad  asked=+0.0000 N·m
[motor-3] t=17.25 s  angle=+0.0001 rad  asked=+0.0000 N·m
```

`asked`가 0이 되고 막대가 늘어지면 맞습니다. 떨어지는 동안의 각도는 끈 순간에 따라 다릅니다.

Gazebo의 모터는 바뀌지 않았습니다. 토크 0을 보내 모터를 끈 것은 모터 노드입니다.

```python
    time_limit.reset()  # start the 0.5 s again


# When no command has come for 0.5 s: switch the motor off.
def motor_off():
    torque.data = 0.0
    torque_publisher.publish(torque)
```

첫 줄은 `receive`의 끝줄입니다. 명령이 올 때마다 타이머 `time_limit`이 0.5초를 처음부터 다시 세고, 0.5초가 지나면 `motor_off`를 불러 토크 0을 보냅니다. ROS 2 과정 4단원의 시간 제한이 여기서는 모터 노드에 있습니다.

![시간에 따른 막대의 각도와 모터 노드가 보낸 토크. 제어기를 끈 뒤 0.5초 동안은 그대로이고, 0.5초에 토크가 0이 되면서 막대가 떨어집니다.](img/same-controller-fall.png)

launch 파일은 모터 노드를 `use_sim_time:=true`로 실행합니다. 그래서 모터 노드는 브리지가 옮겨 준 `/clock`, 즉 Gazebo의 시간으로 0.5초를 세고, 창에서 시간을 멈춰도 모터를 끄지 않습니다. `/clock`이 없는 실제 로봇에서는 이 설정을 뺍니다. 그대로 두면 모터 노드의 시계가 0에 멈춰 있어, 제어기가 끝나도 모터가 꺼지지 않습니다.

**모터 노드의 시간 제한은 제어기의 명령이 끊겼을 때만 도움이 됩니다.** 모터 노드나 브리지가 끝나면 토크 0이 Gazebo에 가지 않아 막대가 계속 서 있습니다. 그래서 시간 제한은 토크가 지나는 길에서 모터에 가까울수록 좋습니다. 실제 모터에는 시간 제한이 없거나 꺼져 있기도 하니, 로봇을 움직이기 전에 확인하세요(예는 맨 끝에 있습니다).

## 6. 토크가 없는 명령 보내기

시간 제한을 맡은 프로그램이 틀린 메시지 하나에 끝나면 안 됩니다. 토크 대신 각도를 적은 명령을 보내면 모터 노드가 끝날까요, 막대가 0.5rad로 갈까요?

**터미널 3**

```bash
ros2 topic pub --once /joint_command sensor_msgs/msg/JointState '{name: [pivot], position: [0.5]}'
```

`--once`는 듣는 쪽을 찾아 한 번만 보내고 끝내라는 뜻입니다. 터미널 1에는 이렇게 나옵니다.

```text
[motor-3] ignored: a command needs one effort
[motor-3] t=23.19 s  angle=+0.0000 rad  asked=+0.0000 N·m
```

막대는 그대로이고, 모터 노드는 명령을 무시했다고(ignored) 적은 뒤 계속 일합니다. `receive`가 토크의 개수부터 보기 때문입니다.

```python
    if len(command.effort) != 1:
        print("ignored: a command needs one effort", flush=True)
        return
```

`if`는 조건이 맞을 때만 그 아래에 들여 쓴 줄을 실행합니다. `len(command.effort)`는 토크의 개수이고 `!=`는 같지 않다는 뜻이므로, 개수가 하나가 아니면 `return`이 함수를 끝냅니다.

## 7. 막대를 0.9rad에 세우기

목표를 0.9rad로 정해 제어기를 다시 실행합니다. 2절에서 켠 설정은 제어기와 함께 사라졌으므로 명령에 적습니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py --ros-args -p kd:=0.08 -p gravity:=0.2943 -p goal:=0.9
```

1. 막대는 어디에 설까요? 예상한 뒤 터미널 1에서 확인하세요.
2. 제어기는 그대로 두고, `bar.sdf`의 복사본에서 한 줄만 고쳐 막대를 0.9rad에 세우세요. 고칠 값은 먼저 계산하세요. 복사본은 launch 명령 끝에 한 칸 띄고 `world:=logs/bar.sdf`를 적어 실행합니다. 터미널 1에 +0.9000이 되풀이되면 맞습니다.
3. 같은 제어기를 `simulator.py`에 연결하면 막대는 0.7472rad에 섭니다. 어느 시뮬레이터가 맞을까요?

<details>
<summary>풀이</summary>

1번에서 막대는 +0.7472rad에 섭니다. `asked`는 +0.3222이지만 모터는 `<effort>`에 적힌 0.2N·m까지만 냅니다.

2번의 0.9rad에서 버티는 토크는 0.2943 × sin(0.9) = 0.2305N·m이므로, 한계가 이보다 커야 합니다.

**터미널 3**

```bash
cp tutorials/00-gazebo/bar.sdf logs/bar.sdf
```

`logs/bar.sdf`의 55번째 줄에 넉넉하게 5를 적고 저장합니다.

```xml
            <effort>5</effort>
```

창을 닫고 터미널 1의 프로그램을 끝낸 뒤 복사본으로 실행합니다.

**터미널 1**

```bash
ros2 launch tutorials/00-together/gazebo.launch.yaml world:=logs/bar.sdf
```

```text
[motor-3] t=3.21 s  angle=+0.9000 rad  asked=+0.2305 N·m
```

3번의 두 시뮬레이터는 모두 파일에 적힌 한계대로 맞게 계산했습니다. 실제 막대가 어디에 설지는 실제 모터의 한계가 정하므로, 제품 설명서에서 찾거나 재서 알아낸 값을 `simulator.py`가 불러오는 [pendulum.xml](../01-mujoco/pendulum.xml)과 Gazebo의 `bar.sdf`에 똑같이 적습니다.

</details>

마쳤으면 실행 중인 프로그램을 모두 끝내고 창도 닫으세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| `on_exit: shutdown` | launch 파일에서, 이 프로그램이 끝나면 나머지도 모두 끝내라는 설정 | 1절의 `gazebo` |
| `asked` | Gazebo에 부탁한 토크. 모터가 실제로 낸 토크와 다를 수 있음 | 7절의 +0.3222 |
| 모터 노드(`motor.py`) | 제어기의 명령에서 토크를 꺼내 Gazebo의 모터에 보내고, 명령이 끊기면 0을 보내는 노드 | 터미널 1의 `motor-3` |
| 약속 | 말하는 쪽과 듣는 쪽이 똑같이 정해 둔 이름, 형식, 단위, 부호, 0rad인 자세 | 4절의 표 |
| `if`, `len(...)`, `!=` | 조건이 맞을 때만 실행하게 하는 표시, 목록에 든 값의 개수, 같지 않다는 조건 | 6절의 세 줄 |
| `world:=` | 이 launch 파일에 다른 월드를 알려 주는 표시 | 7절의 복사본 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 2절에서 10초가 지나도 막대가 늘어져 있고 `asked`가 +0.0000입니다. 오류는 없습니다. | 제어기의 명령이 오지 않습니다. 1단원처럼 `ros2 topic info /joint_command`로 세어 말하는 쪽이 0이면, 터미널 2에서 `gz.sh`를 실행하지 않아 도메인 번호가 다른 것입니다. `source`부터 하고 제어기를 다시 실행하세요. |
| 2절의 막대가 10초가 지나도 조금씩 흔들립니다. | 고장이 아닙니다. 컴퓨터가 바쁘면 토크가 늦게 도착해 막대가 천천히 멈춥니다. 30초쯤 더 기다리세요. 까닭은 4단원의 마지막 확인 문제에서 봅니다. |
| 2절에서 설정을 켰는데 막대가 +0.3677rad에 그대로 있습니다. 3절의 막대도 +0.3677rad에 섭니다. | 설정이 바뀌지 않았습니다. 터미널 3에 `Node not found`가 나왔을 것입니다. 2절의 명령을 다시 실행하세요. |
| 3절에서 시뮬레이터를 실행하는 명령을 입력했는데 터미널 1에 `[motor-3]`으로 시작하는 줄이 계속 나옵니다. | launch가 아직 실행 중이라 새로 입력한 줄은 실행되지 않았습니다. `Ctrl+C`로 끝내고 다시 입력하세요. |
| 4절에서 `/torque`를 들어도 아무것도 나오지 않습니다. 6절의 명령을 보내면 터미널 1의 프로그램이 `IndexError`로 끝납니다. | 터미널 1에서 아직 3절의 `simulator.py`가 실행 중입니다. 끝내고 1절의 launch 명령을 실행하세요. |
| 창이 닫히고 터미널 4에 `Segmentation fault`가 나옵니다. | 창을 열어 둔 채 서버만 다시 실행했습니다. 서버가 실행 중이면 `gz sim -g`로 창만 다시 여세요. |
| 터미널 1에 `Another world of the same name is running`이 나오고 `t`가 두 시각 사이를 오갑니다. | 앞에서 실행한 서버가 남아 있습니다. 두 서버를 모두 끝내고 하나만 다시 실행하세요. 남은 서버를 찾는 방법은 Gazebo 과정 2단원의 같은 표에 있습니다. |
| 오류는 없는데 `t`가 두 시각 사이를 오갑니다. | 3절의 `simulator.py`가 다른 터미널에서 아직 실행 중입니다. `ros2 topic info /joint_states`의 `Publisher count`가 2입니다. 그 프로그램을 끝내세요. |
| 터미널 1의 `t`가 커지지 않습니다. 제어기를 꺼도 막대가 서 있습니다. | 시간이 멈춰 있어서 모터 노드의 0.5초도 지나지 않습니다. 창에서 ▶를 클릭하세요. |
| 1단원처럼 `/torque`로 토크를 보내면 막대가 잠깐 올라갔다가 내려옵니다. | 명령이 없으면 모터 노드가 0.5초마다 토크 0을 보냅니다. 이제부터 토크는 `/joint_command`로 보내세요. |
| 7절에서 막대가 +0.3677rad에 섭니다. | 제어기를 실행하는 명령에서 `--ros-args`가 빠졌습니다. 그러면 뒤에 적은 설정이 오류 없이 모두 무시됩니다. |
| 7절에서 막대가 +0.6712rad에 섭니다. | `gravity`가 0입니다. 제어기를 실행하는 명령에서 `-p gravity:=0.2943`이 빠졌는지 보세요. |
| 7절에서 한계를 고쳤는데 막대가 여전히 +0.7472rad에 섭니다. | 복사본을 저장하지 않았거나, launch를 다시 실행하지 않았거나, 명령에서 `world:=logs/bar.sdf`가 빠졌습니다. launch는 `wrld:=`처럼 철자가 틀려도 알려 주지 않고 원래 월드를 실행합니다. |
| 7절에서 막대가 +0.8998rad나 +0.8971rad에 섭니다. | 한계에 0.2305나 0.23을 적었습니다. 0.9rad에서 버티는 토크는 0.23053N·m이므로 조금 모자랍니다. 더 큰 수를 적으세요. |
| `malformed launch argument` | `world=`처럼 `:`이 빠졌거나 `:=` 뒤에 빈칸이 있습니다. `world:=logs/bar.sdf`로 붙여 적으세요. |
| `Unable to find or download file logs/bar.sdf`가 나오고 모두 끝납니다. | 복사본이 없거나 이름이 다릅니다. 뒤에 나오는 긴 `Traceback`은 함께 끝난 모터 노드의 것이니 읽지 않아도 됩니다. |
| `Error parsing XML`이 나오고 모두 끝납니다. | 고친 줄의 태그가 맞지 않습니다. `Line number` 뒤의 수는 그 줄이나, 그 줄을 감싼 태그가 시작하는 줄의 번호입니다. |
| 긴 오류가 `is not a valid package name`으로 끝납니다. | 다른 폴더에서 실행했거나 launch 파일의 이름이 틀렸습니다. 저장소 루트에서 다시 실행하세요. |
| `ros2: command not found`, `No module named 'rclpy'` | 이 터미널에서 `gz.sh`를 실행하지 않았습니다. |

## 확인하고 넘어가기

1. 친구가 `bar.sdf`의 복사본에서 관절의 축 `0 1 0`을 `0 -1 0`으로 고쳤습니다. 제어기로 이 막대를 0.5rad에 세우면 터미널 1의 각도와 창의 막대는 저마다 어떻게 보일까요?
2. 어떤 제어기는 `/joint_states`의 `effort`를 보고 모터가 힘에 부치는지 판단합니다. 이 제어기를 `simulator.py`에서 Gazebo로 옮기면 무엇이 달라질까요? (1단원)
3. 제어기가 막대를 0.5rad에 세워 둔 동안 브리지만 끝났습니다. 이어서 제어기도 끄면 막대는 떨어질까요?
4. 제어기를 끄고, ROS 2 과정 3단원처럼 `/joint_command`로 0.1N·m를 1초에 열 번 보냅니다. 막대는 어디에 설까요? 보내던 프로그램을 끝내면요?
5. 고장 난 제어기가 토크 없는 명령만 1초에 50번 보냅니다. 모터는 꺼질까요?

<details>
<summary>답</summary>

1. 터미널 1에는 똑같이 +0.5000rad가 나오지만, 창의 막대는 오른쪽에 섭니다. 축을 뒤집으면 각도와 토크의 부호가 함께 뒤집혀서 제어기에는 같은 숫자가 옵니다. 부호의 약속이 깨졌는데 아무도 알려 주지 않습니다.
2. Gazebo에서는 `effort`가 늘 0.0이라 모터가 쉬고 있다고 잘못 판단합니다. 오류는 나오지 않습니다. `controller.py`를 그대로 쓸 수 있었던 것은 `effort`를 읽지 않기 때문입니다.
3. 떨어지지 않습니다. 모터를 끄려면 토크 0이 Gazebo까지 가야 하는데 옮겨 줄 브리지가 없습니다.
4. 0.3467rad에 섭니다. 모터 노드는 누가 보냈는지 보지 않으므로, 약속대로 적은 명령이면 제어기의 것과 똑같이 전합니다. 끝내면 0.5초 뒤에 모터가 꺼지고 막대가 떨어집니다.
5. 0.5초 뒤에 꺼집니다. `receive`가 토크의 개수를 보고 `return`으로 끝나므로 `time_limit.reset()`까지 가지 못합니다. 시간 제한은 마지막으로 온 올바른 명령부터 셉니다.

</details>

이제 제어기를 고치지 않고 다른 시뮬레이터에 연결할 수 있고, 명령이 끊기면 누가 모터를 끄는지 설명할 수 있습니다. 두 시뮬레이터의 막대는 같은 각도에 섰습니다. 두 막대를 같은 토크로 함께 밀면, 올라가는 도중인 0.2초 뒤에도 두 각도가 같을까요? 예상을 적어 두세요. [다음 단원](03-two-bars.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**모터 노드만 끝내기** · 5절에서 모터를 끈 것이 정말 모터 노드였는지, 그 노드만 끝내서 확인합니다. 1절의 launch 명령을 실행하고, 7절의 제어기 명령에서 `-p goal:=0.9`를 빼고 실행해 막대를 0.5rad에 세우세요.

**터미널 3**

```bash
pkill -INT -f "python3 tutorials/00-together/motor.py"
```

터미널 1에 `motor stopped`가 나오고, 1초마다 나오던 줄이 더 나오지 않습니다. 그 줄을 적던 것이 모터 노드였기 때문입니다. 이제 터미널 2의 제어기도 `Ctrl+C`로 끝내고, 10초 뒤에 각도를 물어보세요. 막대는 늘어져 있을까요?

**터미널 3**

```bash
gz model -m bar -l arm
```

끝의 두 줄입니다.

```text
    [0.000000 0.000000 0.000000]
    [0.000000 0.500002 0.000000]
```

둘째 줄의 가운데 수가 0.5000으로 반올림되면 맞습니다. 모터를 꺼 줄 프로그램이 없어서 막대가 계속 서 있습니다. 모터 노드만 다시 실행하면 어떻게 될까요?

**터미널 2**

```bash
python3 tutorials/00-together/motor.py --ros-args -p use_sim_time:=true
```

새 모터 노드의 시계는 0초에서 시작해, `/clock`을 처음 듣는 순간 Gazebo의 시각으로 건너뜁니다. 그래서 0.5초가 이미 지난 것으로 알고 곧 토크 0을 보내고, 막대가 떨어집니다. 다 봤으면 두 터미널의 프로그램을 끝내세요.

**모터가 실제로 낸 토크 듣기** · 7절에서 `asked`가 +0.3222일 때 모터가 정말 0.2N·m만 냈는지, Gazebo 과정 8단원의 센서로 확인합니다.

**터미널 1**

```bash
ros2 launch tutorials/00-together/gazebo.launch.yaml world:=tutorials/00-gazebo/bar_sensor.sdf
```

터미널 2에서는 7절의 제어기를 실행합니다. 센서의 토픽은 `bridge.yaml`에 없으므로 브리지를 하나 더 실행합니다. 터미널 4가 없으면 새로 열어 `source`부터 하세요.

**터미널 4**

```bash
ros2 run ros_gz_bridge parameter_bridge '/torque_sensor@geometry_msgs/msg/WrenchStamped[gz.msgs.Wrench'
```

막대가 +0.7472rad에 멈추면 센서를 듣습니다. `WrenchStamped`는 힘과 토크에 시각을 붙인 형식입니다.

**터미널 3**

```bash
ros2 topic echo /torque_sensor geometry_msgs/msg/WrenchStamped --once
```

끝의 다섯 줄입니다.

```text
  torque:
    x: 0.0
    y: 0.20000000000000165
    z: 0.0
---
```

`y`가 0.2000으로 반올림되면 맞습니다. 터미널 1의 `asked`는 여전히 +0.3222입니다. 다 봤으면 네 터미널의 프로그램을 모두 끝내세요.

**실제 모터의 시간 제한 살펴보기** · 모터에 시간 제한이 들어 있는지는 제품마다 다릅니다. 세 제품의 설명서와 설정표를 찾아본 결과입니다. 영어로 쓴 설명서에서는 watchdog이라는 낱말을 찾으면 됩니다.

| 제품 | 시간 제한 |
| --- | --- |
| [모터 제어 기판 moteus](https://mjbots.github.io/moteus/troubleshooting/no-motion/) | 있고, 처음부터 0.1초로 켜져 있습니다. |
| [서보 XL330](https://emanual.robotis.com/docs/en/dxl/x/xl330-m288/#bus-watchdog98) | 있지만, 시간을 적기 전에는 꺼져 있습니다. |
| 이 저장소의 로봇팔 SO-101에 쓰는 Feetech STS 계열의 서보 | [공개된 설정표](https://wiki.aifitlab.com/feetech-servo-motor-docs/feetech-sts-servo-memory-table-analysis)에서 찾지 못했습니다. |

시간 제한을 찾지 못한 모터는 명령을 끊었을 때 어떻게 되는지 직접 시험해 봐야 합니다. 시험할 때는 팔이 갑자기 떨어져도 사람이 다치지 않게 팔을 받쳐 두세요.
