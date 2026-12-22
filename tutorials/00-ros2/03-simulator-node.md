# 3 · MuJoCo의 막대를 다른 프로그램에서 밀 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 말하고 듣는 파이썬 프로그램](02-node.md) · [다음 단원 · 제어기 노드](04-controller-node.md) · [용어 사전](../00-mujoco/words.md)

공사장의 크레인은 운전석에 앉은 한 사람이 움직이고, 땅에 있는 사람은 무전으로 부탁만 합니다. 이 단원에서는 MuJoCo의 막대를 그렇게 움직입니다. 프로그램 하나가 막대를 맡고, 다른 터미널에서는 토크를 메시지로 부탁합니다. 0.1N·m를 보냈을 때 막대가 멈추는 각도를 2단원 끝의 예상과 비교하고, 부탁이 끊기면 막대가 어떻게 되는지 봅니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [simulator_1.py](simulator_1.py) | 막대의 움직임을 계산해 알리고, 부탁받은 토크로 막대를 밉니다. |

터미널 세 개를 열어 1과 2를 나란히 놓고, 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Docker에서도 이 단원을 모두 할 수 있습니다. `source` 명령은 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하고, 파일은 컨테이너 밖의 편집기로 고칩니다.

## 1. 막대를 맡은 프로그램 실행하기

MuJoCo 과정에서는 `ctrl`에 토크를 넣어 막대를 밀었습니다. 따로 실행한 프로그램은 이 값을 읽지도 고치지도 못합니다(1단원). 두 프로그램이 같은 `pendulum.xml`을 불러와도 막대가 프로그램마다 하나씩 생겨서, 한쪽을 밀어도 다른 쪽은 그대로입니다.

그래서 한 프로그램만 막대의 데이터를 가지고 시간을 진행합니다. 이 프로그램을 **시뮬레이터**(simulator)라고 부릅니다. 다른 프로그램은 시뮬레이터와 메시지만 주고받습니다.

```mermaid
flowchart TB
    hand["터미널 2<br />토크를 부탁하는 쪽"] -->|"/joint_command<br />토크"| simulator["터미널 1<br />노드 simulator<br />모델과 데이터"]
    simulator -->|"/joint_states<br />각도"| look["터미널 3<br />살펴보는 곳"]
```

네모는 프로그램, 화살표는 토픽입니다. 토크를 부탁하는 메시지는 앞으로 **명령**(command)이라고 부릅니다. 터미널에 입력하는 명령과는 이름만 같습니다.

먼저 시뮬레이터만 실행합니다. 막대는 0.5rad에서 출발하고 아직 아무도 밀지 않습니다. 5초 뒤에 막대는 몇 rad에 있을까요?

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator_1.py
```

```text
t=0.0 s  angle=+0.5000 rad  torque=+0.0000 N·m
t=1.0 s  angle=+0.0002 rad  torque=+0.0000 N·m
t=2.0 s  angle=-0.0034 rad  torque=+0.0000 N·m
t=3.0 s  angle=+0.0002 rad  torque=+0.0000 N·m
t=4.0 s  angle=+0.0000 rad  torque=+0.0000 N·m
t=5.0 s  angle=-0.0000 rad  torque=+0.0000 N·m
```

1초마다 시뮬레이션 시간, 막대의 각도, 모터가 낸 토크가 한 줄로 나옵니다. 막대는 몇 번 흔들리다가 늘어져 멈췄습니다. `-0.0000`은 0보다 아주 조금 작은 수를 반올림한 것입니다. 각도가 0.0000에 머물면 다음으로 넘어가세요. 컴퓨터가 바쁘면 시간과 도중의 각도는 조금 다를 수 있습니다. 막대를 보여 주는 창은 7단원에서 엽니다.

## 2. 함수를 누가 부르는지 찾기

2단원의 `bar.py`는 보내고 쉬기를 되풀이할 뿐 듣지는 못했습니다. 들으려면 `spin`에서 기다려야 하는데, 그러면 `mj_step`은 누가 부를까요? [simulator_1.py](simulator_1.py)를 열고 아래쪽에서 다음 줄을 찾으세요.

```python
# Say who is called when. Then wait, and ROS 2 does the calling.
node.create_timer(PERIOD, tick)
node.create_timer(1.0, report)
node.create_subscription(JointState, "joint_command", receive, 1)
```

`create_timer`는 정해 둔 시간마다 불러 달라고 함수를 맡깁니다. 이렇게 시간에 맞춰 함수를 불러 주는 것을 **타이머**(timer)라고 합니다. 맡긴 함수는 2단원의 콜백과 같고 불리는 때만 다릅니다. 마지막 줄은 2단원에서 본 구독입니다. `JointState`는 3절에서, 대기열의 길이가 1인 까닭은 4단원에서 봅니다. `spin`은 시계와 메시지를 함께 보면서 차례가 된 함수를 부릅니다. 그래서 한 프로그램이 말하면서 들을 수 있습니다. 따로 정하지 않으면 함수는 한 번에 하나씩 불립니다.

| 부르는 때 | 함수 | 하는 일 |
| --- | --- | --- |
| `PERIOD`, 즉 0.02초마다 | `tick` | 막대를 움직이고 상태를 알립니다. |
| 1초마다 | `report` | 터미널 1에 한 줄을 적습니다. |
| 명령이 올 때마다 | `receive` | 받은 토크를 `ctrl`에 넣습니다. |

`report`에 나오는 `:+.4f`는 양수에도 `+`를 붙이라는 뜻입니다. `flush=True`는 적은 줄을 모아 두지 않고 그때그때 화면에 내보냅니다. `tick`은 이렇게 시작합니다.

```python
def tick():
    mujoco.mj_step(model, data, nstep=STEPS)
```

`STEPS`는 10입니다. 0.002초짜리 열 스텝이면 0.02초이고 `tick`도 0.02초마다 불리므로, 시뮬레이션 시간이 시계와 같은 속도로 흐릅니다. 계산은 MuJoCo 과정에서 하던 그대로입니다.

나머지 줄은 시뮬레이션 시간을 토픽 `/clock`으로, 막대의 상태를 토픽 `/joint_states`로 알립니다. `/clock`은 6단원에서 봅니다. `1_000_000`은 1000000입니다. 밑줄은 자릿수를 나눠 보이게 할 뿐입니다.

`/joint_states`에는 메시지가 1초에 몇 개 나올까요? 계산한 뒤 재어 보세요.

**터미널 3**

```bash
ros2 topic hz /joint_states
```

```text
average rate: 50.000
	min: 0.016s max: 0.026s std dev: 0.00129s window: 149
```

`average rate`가 1초에 받은 메시지의 수입니다. 0.02초에 하나이므로 1 ÷ 0.02 = 50개이고, 49와 51 사이이면 맞습니다. `min`과 `max`는 메시지 사이의 가장 짧은 간격과 가장 긴 간격이고, 나머지 두 수는 보지 않아도 됩니다. `WARNING`이 먼저 나오면 아직 시뮬레이터를 찾는 중이니 기다리세요.

되풀이하는 간격을 **주기**라 하고, 1초에 되풀이하는 횟수는 **Hz**(헤르츠)로 적습니다. 주기가 0.02초이면 50Hz입니다. 터미널 3의 프로그램만 `Ctrl+C`로 끝내세요.

## 3. 다른 터미널에서 0.1N·m로 밀기

이제 막대를 밉니다. 토픽 `/joint_command`로 메시지가 오면 이 함수가 불립니다.

```python
def receive(command):
    drive.ctrl[0] = command.effort[0]
```

`drive`는 파일 위쪽에서 모터 `data.actuator("drive")`를 담아 둔 이름입니다. 메시지의 `effort`에서 첫째 값을 꺼내 이 모터의 `ctrl`에 넣습니다. 메시지 형식은 관절(joint)의 상태(state)를 담는 `JointState`이고, 관절의 값은 네 필드에 나눠 적습니다.

| 필드 | 적는 값 |
| --- | --- |
| `name` | 관절의 이름 |
| `position` | 각도(rad) |
| `velocity` | 각속도(rad/s) |
| `effort` | 토크(N·m) |

관절이 여럿일 수 있어서 값은 대괄호 안에 차례로 적습니다. 같은 자리의 값은 같은 관절의 것입니다. `name: [a, b], effort: [0.1, 0.2]`라면 `b`의 토크가 0.2입니다. 이 막대에는 관절이 하나뿐이라 `receive`는 이름을 보지 않고 첫째 값만 씁니다. 그래도 명령에는 어느 관절의 토크인지 이름을 함께 적습니다.

0.1N·m로 밀면 막대는 어디에서 멈출까요? 버티는 토크는 0도에서 0, 30도(0.52rad)에서 0.1472N·m였습니다(MuJoCo 과정 10단원). 2단원 끝에서 적은 예상을 고쳐도 됩니다.

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 10 /joint_command sensor_msgs/msg/JointState '{name: [pivot], effort: [0.1]}'
```

첫 메시지는 서로 찾기 전에 사라질 수 있어서(2단원) 1초에 열 번 되풀이해 보냅니다. 그래도 `ctrl`에 같은 수를 다시 넣을 뿐이라 열 배로 밀지는 않습니다. `--print 10`은 열 번에 한 번만 화면에 적습니다.

```text
publisher: beginning loop
publishing #10: sensor_msgs.msg.JointState(..., name=['pivot'], position=[], velocity=[], effort=[0.1])
```

여기서는 `...` 자리를 줄였습니다. 맨 끝의 `effort=[0.1]`만 보면 됩니다. 적지 않은 필드는 비어 있습니다. 터미널 1은 몇 초 안에 이렇게 바뀝니다.

```text
t=41.0 s  angle=+0.2996 rad  torque=+0.1000 N·m
t=42.0 s  angle=+0.3444 rad  torque=+0.1000 N·m
t=43.0 s  angle=+0.3470 rad  torque=+0.1000 N·m
t=44.0 s  angle=+0.3467 rad  torque=+0.1000 N·m
t=45.0 s  angle=+0.3467 rad  torque=+0.1000 N·m
```

+0.3467이 되풀이되면 다음으로 넘어가세요. 시간과 멈추기 전의 각도는 실행할 때마다 다르고, 막대가 흔들리는 동안에는 +0.3467보다 큰 수도 나옵니다.

**다른 프로그램에서도 막대를 밀 수 있습니다. 토픽으로 토크를 부탁하면, 막대를 맡은 프로그램이 그 값을 `ctrl`에 넣습니다.**

막대는 버티는 토크가 모터의 토크와 같아지는 곳에서 멈췄습니다. 0.2943 × sin(0.3467) = 0.1000N·m입니다. 멈춘 각도는 2단원 끝에서 물은 절반, 즉 0.747 ÷ 2 = 0.374rad보다 작습니다. 토크가 절반이면 질량 중심의 수평 거리도 절반입니다. 하지만 늘어진 막대를 돌리면 처음에는 거의 옆으로 움직이므로(MuJoCo 과정 6단원), 수평 거리는 각도보다 먼저 절반에 이릅니다.

![0.1N·m로 민 막대는 0.3467rad에서, 0.2N·m로 민 막대는 0.7472rad에서 멈춥니다. 수평 거리는 0.034m와 0.068m로 두 배이지만 각도는 두 배보다 큽니다.](img/simulator-node-half.png)

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 4절부터 이어도 됩니다. 터미널을 닫았다면 `source`부터 다시 하고, 시뮬레이터와 `ros2 topic pub`을 실행해 두세요.

## 4. 보내기를 끝내고 막대 지켜보기

터미널 2에서 `Ctrl+C`를 누르면 이제 아무도 토크를 부탁하지 않습니다. 막대는 늘어질까요, 그대로 있을까요? 예상한 뒤 누르고 터미널 1을 10초쯤 지켜보세요.

```text
t=57.0 s  angle=+0.3467 rad  torque=+0.1000 N·m
t=58.0 s  angle=+0.3467 rad  torque=+0.1000 N·m
```

그대로입니다. 상대가 끝났다는 말은 시뮬레이터에도 오지 않습니다(1단원). `receive`가 더는 불리지 않을 뿐이고, `ctrl`에 넣은 0.1은 다른 값을 넣을 때까지 남아 있습니다(MuJoCo 과정 8단원). **이 시뮬레이터는 마지막으로 받은 토크로 계속 밉니다.** 무전이 끊겨도 운전석의 사람이 레버를 그대로 잡고 있는 셈입니다.

## 5. 너무 큰 토크를 보내고 상태 읽기

이 모터는 0.2N·m까지만 냅니다(MuJoCo 과정 10단원). 그 25배인 5.0을 보내면 오류가 날까요? 막대는 어디에서 멈출까요?

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 10 /joint_command sensor_msgs/msg/JointState '{name: [pivot], effort: [5.0]}'
```

터미널 2에는 `effort=[5.0]`만 되풀이되고 오류는 없습니다. 터미널 1에서는 막대가 +0.7472rad에 멈춥니다.

```text
t=67.0 s  angle=+0.7472 rad  torque=+0.2000 N·m
```

MuJoCo가 5.0을 입력 한계(`ctrlrange`)인 0.2에서 잘랐습니다. 보낸 쪽은 잘린 줄 모릅니다. 다른 프로그램은 터미널 1의 화면을 보지 못하므로, 실제로 낸 토크를 알려면 시뮬레이터가 보내는 상태를 읽어야 합니다. `tick`은 상태를 이렇게 담습니다. `pivot`은 관절이고, `drive`처럼 파일 위쪽에서 담아 두었습니다.

```python
    state = JointState()
    state.header.stamp = now
    state.name = ["pivot"]
    state.position = [pivot.qpos[0]]  # rad
    state.velocity = [pivot.qvel[0]]  # rad/s
    state.effort = [drive.force[0]]  # N·m that the motor really gives
    state_publisher.publish(state)
```

메시지를 하나 받아 봅시다. `effort`에는 5.0과 0.2 가운데 무엇이 적혀 있을까요? `--once`는 하나만 받고 끝내라는 뜻입니다.

**터미널 3**

```bash
ros2 topic echo /joint_states sensor_msgs/msg/JointState --once
```

```text
header:
  stamp:
    sec: 67
    nanosec: 700000000
  frame_id: ''
name:
- pivot
position:
- 0.747188141661171
velocity:
- 2.918658945508181e-09
effort:
- 0.2
---
```

0.2입니다. `force`는 모터가 실제로 낸 토크이기 때문입니다(MuJoCo 과정 11단원). `position`이 0.7472로 반올림되면 맞습니다. `velocity`는 실행할 때마다 다르지만 `e-09`처럼 끝나므로 거의 0입니다.

맨 위의 `header.stamp`는 이 상태가 언제의 것인지 나타내는 시각입니다. `now`에 든 시뮬레이션 시간이 67초와 700000000나노초, 즉 67.7초였습니다(1나노초는 10억분의 1초). 메시지가 늦게 도착해도 받은 쪽은 언제의 각도인지 알 수 있습니다. `frame_id`는 쓰지 않아서 비어 있습니다.

## 6. 막대를 0.5rad에 세웠다가 내리기

터미널 2에서 5.0 보내기를 `Ctrl+C`로 끝내고, 다른 토크를 보내 막대를 0.5rad에 세우세요. 이어서 막대를 다시 늘어뜨리세요. 보낼 토크 두 개를 먼저 적어 둡니다. 터미널 1에 +0.5000이, 그다음에 0.0000이 되풀이되면 맞습니다.

<details>
<summary>풀이</summary>

0.5rad에서 버티는 토크는 0.2943 × sin(0.5) = 0.1411N·m입니다.

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 10 /joint_command sensor_msgs/msg/JointState '{name: [pivot], effort: [0.1411]}'
```

`Ctrl+C`로 끝내기만 하면 마지막 토크가 남아 막대가 내려오지 않습니다. 끝낸 다음 0.0을 보내야 합니다.

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 10 /joint_command sensor_msgs/msg/JointState '{name: [pivot], effort: [0.0]}'
```

</details>

터미널 1과 2의 프로그램을 `Ctrl+C`로 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 시뮬레이터(simulator) | 막대의 데이터를 혼자 가지고 시간을 진행하는 프로그램 | 터미널 1 |
| 명령(`/joint_command`) | 시뮬레이터에 토크를 부탁하는 메시지 | 터미널 2 |
| 타이머(timer) | 정해 둔 시간마다 함수를 불러 주는 것 | 2절의 `tick` |
| `/joint_states` | 시뮬레이터가 막대의 상태를 알리는 토픽 | 터미널 3 |
| 주기, Hz | 되풀이하는 간격, 1초에 되풀이하는 횟수 | 0.02초, 50Hz |
| `JointState` | 관절의 이름, 각도, 각속도, 토크를 담는 메시지 형식. 같은 자리의 값은 같은 관절의 것 | `effort: [0.1]` |
| `header.stamp` | 메시지에 적힌 시각. 그 상태가 언제의 것인지 나타냄 | 67.7초 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 새 토크를 입력했는데 터미널 2에 `effort=[5.0]`이 계속 나오고 막대도 그대로입니다. | 앞의 `ros2 topic pub`이 아직 실행 중이라 새로 입력한 줄은 실행되지 않았습니다. `Ctrl+C`로 끝내고 다시 입력하세요. |
| 막대가 계산과 다른 각도에 머물거나 계속 흔들립니다. | 두 터미널에서 서로 다른 토크를 보내고 있습니다. `ros2 topic info /joint_command`의 `Publisher count`가 2이면 하나를 끝내세요. |
| 터미널 2는 `effort=[0.1]`을 보내는데 터미널 1의 `torque`는 0.0000입니다. | 토픽 이름이 다릅니다. `ros2 topic list`에 `/joint_comand`처럼 비슷한 이름이 있으면 고쳐서 다시 보내세요. |
| 6절의 막대가 0.0088rad쯤에 머뭅니다. | 계산기가 도 단위입니다. 라디안(RAD)으로 바꾸거나 파이썬의 `math.sin`을 쓰세요. |
| 6절의 막대가 0.52rad쯤에 섭니다. | 0.2943에 0.5를 그대로 곱했습니다. 0.5의 사인을 곱하세요. |
| `Failed to populate field: 'float' object is not iterable` | `effort`의 값에서 대괄호가 빠졌습니다. 값이 하나여도 `[0.1]`로 적으세요. |
| 시뮬레이터가 `IndexError: array index out of range`로 끝나고, 다시 실행해도 곧 끝납니다. | 터미널 2에서 `effort`가 없는 명령을 계속 보내고 있습니다. 그 프로그램을 먼저 끝내고 시뮬레이터를 실행하세요. 까닭은 맨 끝의 **더 해 보기**에 있습니다. |
| `average rate`가 100쯤입니다. | 시뮬레이터가 둘입니다. 하나를 `Ctrl+C`로 끝내세요. Docker의 둘째 터미널부터는 창을 닫아도 그 안의 프로그램이 남습니다. 이때는 첫 터미널까지 닫고 다시 시작하세요. |
| `No module named 'mujoco'` | 이 터미널에서 `ros.sh`를 실행하지 않았습니다. Docker의 첫 터미널에서 놓치기 쉽습니다. |

## 확인하고 넘어가기

1. 시뮬레이터를 실행해 둔 채 터미널 2에서 2단원의 `logs/bar.py`를 실행하면 터미널 1의 막대도 흔들릴까요?
2. `simulator_1.py`의 복사본에서 `STEPS`를 5로 고치면 터미널 1의 `t`는 1초마다 얼마씩 커질까요? `ros2 topic hz`로 잰 수는 얼마일까요?
3. 터미널 2에서 0.1N·m를 보내던 프로그램을 끝냈습니다. `ros2 topic info /joint_command`의 두 수는 무엇이고(1단원), 모터는 얼마로 밀고 있을까요?

<details>
<summary>답</summary>

1. 아닙니다. `bar.py`는 자기 모델과 데이터로 자기 막대를 움직입니다. 그래도 계산은 같습니다. `bar.py`가 열째로 보내는 1초 뒤의 각도 0.000187…을 반올림하면 1절의 둘째 줄에 나온 +0.0002입니다.
2. 0.5씩 커집니다. `tick`은 그대로 0.02초마다 불리지만 한 번에 0.01초만 진행하므로 막대가 절반 속도로 움직입니다. 메시지는 여전히 1초에 50개입니다.
3. 말하는 쪽 0, 듣는 쪽 1입니다. 부탁하는 프로그램은 없지만 모터는 0.1N·m로 계속 밉니다.

</details>

이제 시뮬레이션을 노드로 실행하고 다른 터미널에서 토크를 보낼 수 있습니다. 손으로 보낸 토크는 막대가 어디에 있든 똑같았습니다. 다음 단원에서는 각도를 듣고 토크를 다시 정하는 프로그램에 이 일을 맡깁니다. 그 프로그램이 막대를 0.5rad에 세워 둔 채 갑자기 꺼지면 막대는 어떻게 될까요? 로봇이라면 그대로 서 있는 편이 안전할까요? 예상을 적어 두세요. [다음 단원](04-controller-node.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**틀린 명령에 꺼지지 않게 하기** · 터미널 1에서 시뮬레이터를 다시 실행하고, 토크 대신 각도를 적은 명령을 보내 보세요. 막대가 0.5rad로 갈까요?

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 10 /joint_command sensor_msgs/msg/JointState '{name: [pivot], position: [0.5]}'
```

시뮬레이터가 꺼집니다. 긴 `Traceback`의 마지막 네 줄은 이렇습니다. 폴더 이름은 컴퓨터마다 다릅니다.

```text
  File "/src/tutorials/00-ros2/simulator_1.py", line 56, in receive
    drive.ctrl[0] = command.effort[0]
                    ~~~~~~~~~~~~~~^^^
IndexError: array index out of range
```

`effort`가 비어 있어서 첫째 값을 꺼내지 못했습니다. 메시지 하나를 잘못 보냈는데 막대를 맡은 프로그램이 꺼졌습니다. 터미널 2의 프로그램을 끝내고, 복사본이 이런 명령을 버리게 고쳐 봅시다.

**터미널 1**

```bash
cp tutorials/00-ros2/simulator_1.py logs/simulator.py
```

처음 보는 파이썬 표시가 네 가지 필요합니다.

| 적는 것 | 뜻 |
| --- | --- |
| `if 조건:` | 조건이 맞을 때만 아래에 들여 쓴 줄을 실행합니다. |
| `len(command.effort)` | `effort`에 든 값의 개수입니다. |
| `!=` | 양쪽이 같지 않다는 조건입니다. |
| `return` | 함수를 여기서 끝냅니다. |

`logs/simulator.py`의 `receive`에서 `drive.ctrl[0]` 줄 위에, 토크가 하나가 아니면 `ignored`를 화면에 적고 함수를 끝내는 세 줄을 넣어 보세요. 저장하고 실행한 뒤, 터미널 2에서 같은 명령을 다시 보냅니다. 시뮬레이터가 꺼지지 않으면 맞습니다.

**터미널 1**

```bash
python3 logs/simulator.py
```

<details>
<summary>풀이</summary>

```python
def receive(command):
    if len(command.effort) != 1:
        print("ignored: a command needs one effort", flush=True)
        return
    drive.ctrl[0] = command.effort[0]
```

터미널 1에 `ignored: a command needs one effort`가 1초에 열 줄씩 나오고 막대는 그대로 있습니다. 0.1N·m를 보내면 전처럼 +0.3467rad에 섭니다.

</details>

마쳤으면 두 터미널의 프로그램을 끝내세요.
