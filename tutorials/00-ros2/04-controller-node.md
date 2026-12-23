# 4 · 제어기를 끄면 막대는 어떻게 될까요?

[입문 과정 목차](README.md) · [앞 단원 · 시뮬레이터 노드](03-simulator-node.md) · [다음 단원 · 서비스와 액션](05-service-action.md) · [용어 사전](../00-mujoco/words.md)

각도를 듣고 토크를 다시 정하는 프로그램으로 막대를 0.5rad에 세운 뒤, 그 프로그램을 끕니다. 막대는 그대로 서 있을까요, 떨어질까요? 로봇이라면 어느 쪽이 안전할까요? 그다음에는 숫자 하나를 고쳤을 뿐인데 막대가 멈추지 못하는 까닭을 찾습니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [controller.py](controller.py) | 상태를 들을 때마다 토크를 계산해 보냅니다. |
| [simulator_1.py](simulator_1.py) | 3단원의 시뮬레이터입니다. |
| [simulator_2.py](simulator_2.py) | 명령이 끊기면 모터를 끄는 시뮬레이터입니다. |

터미널 세 개를 열어 1과 2를 나란히 놓고, 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Docker에서도 이 단원을 모두 할 수 있습니다. `source` 명령은 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하고, 파일은 컨테이너 밖의 편집기로 고칩니다.

## 1. 각도를 듣고 토크로 답하기

MuJoCo 과정 11단원에서는 각도를 보고 토크를 정하는 규칙을 시뮬레이션과 한 프로그램에 적었습니다. 이번에는 규칙만 다른 노드로 옮깁니다. 이렇게 상태를 보고 명령을 정하는 쪽을 **제어기**(controller)라고 합니다.

```mermaid
flowchart LR
    simulator["터미널 1<br />노드 simulator<br />모델과 데이터"] -->|"/joint_states<br />각도와 속도"| controller["터미널 2<br />노드 controller<br />규칙"]
    controller -->|"/joint_command<br />토크"| simulator
```

[controller.py](controller.py)를 열어 함수 `answer`를 찾으세요. 상태가 올 때마다 불리는 콜백입니다. 상태에서 각도 `angle`과 각속도 `velocity`를 꺼낸 뒤 네 줄로 토크를 계산합니다.

```python
    gap = setting("goal") - angle
    push = setting("kp") * gap
    brake = setting("kd") * velocity
    lift = setting("gravity") * math.sin(angle)
```

`gap`, `push`, `brake`는 11단원의 오차, 미는 토크, 제동 토크이고 `lift`는 10단원의 버티는 토크입니다. `setting("kp")`는 설정 `kp`의 지금 값입니다. 처음에는 목표가 0.5rad, `kp`가 0.8이고 `kd`와 `gravity`는 0이라서 `push`만 남습니다.

```python
    command.effort = [push - brake + lift]
    command_publisher.publish(command)
```

합친 토크를 3단원에서 손으로 보내던 명령에 담아 보냅니다. 파일 위쪽의 `THINKING`과 `QUEUE`는 5절과 6절에서 봅니다. 시뮬레이터부터 실행하세요.

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator_1.py
```

5초쯤 지나 막대가 멈추면 제어기를 실행합니다. 막대는 0.5rad보다 아래, 0.5rad, 그보다 위 가운데 어디에 설까요?

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py
```

제어기는 아무것도 적지 않습니다. 터미널 1을 보세요.

```text
t=5.0 s  angle=-0.0000 rad  torque=+0.0000 N·m
t=6.0 s  angle=+0.2030 rad  torque=+0.2000 N·m
t=7.0 s  angle=+0.3882 rad  torque=+0.0775 N·m
t=8.0 s  angle=+0.3682 rad  torque=+0.1082 N·m
t=9.0 s  angle=+0.3667 rad  torque=+0.1061 N·m
t=10.0 s  angle=+0.3681 rad  torque=+0.1056 N·m
t=11.0 s  angle=+0.3677 rad  torque=+0.1059 N·m
t=12.0 s  angle=+0.3678 rad  torque=+0.1058 N·m
t=13.0 s  angle=+0.3677 rad  torque=+0.1058 N·m
t=14.0 s  angle=+0.3677 rad  torque=+0.1058 N·m
```

+0.3677과 +0.1058이 되풀이되면 다음으로 넘어가세요. 그 앞의 숫자는 실행할 때마다 다릅니다.

목표보다 0.1323rad 낮습니다. 여기서 미는 토크 0.8 × 0.1323과 버티는 토크 0.2943 × sin(0.3677)이 0.1058N·m로 같아집니다. 이 각도는 MuJoCo 과정 11단원의 **더 해 보기** 표에서 한 프로그램으로 구한 0.368rad와도 같습니다. 규칙을 다른 노드로 옮겨도 막대는 같은 곳에 섭니다.

## 2. 실행 중에 설정 바꾸기

`push`가 막대의 무게까지 버텨야 해서 오차가 남았습니다. `lift`를 켜서 무게를 맡기려면 제어기를 끝내고 파일을 고쳐야 할까요? 파일에는 설정 네 개가 이렇게 적혀 있습니다.

```python
node.declare_parameter("goal", 0.5)  # rad
node.declare_parameter("kp", 0.8)  # N·m for each rad of gap
node.declare_parameter("kd", 0.0)  # N·m for each rad/s of velocity
node.declare_parameter("gravity", 0.0)  # N·m, 0.2943 holds this bar level
```

따옴표 안이 이름이고 그 뒤의 수가 처음 값입니다. 이렇게 노드가 이름을 붙여 내놓은 설정을 **매개변수**(parameter)라고 합니다. 함수의 괄호 안에 적는 매개변수와는 이름만 같습니다. 이 넷은 노드를 끝내지 않아도 다른 터미널에서 바꿀 수 있고, `answer`는 답할 때마다 지금 값을 읽습니다. 어떤 매개변수가 있는지 물어봅시다.

**터미널 3**

```bash
ros2 param list /controller
```

```text
  goal
  gravity
  kd
  kp
  start_type_description_service
  use_sim_time
```

앞의 넷이 위의 설정이고, 나머지 둘은 모든 노드에 있습니다. `Node not found`가 나오면 3초 뒤에 한 번 더 실행하세요. 아래의 `set`도 같습니다.

설정을 세 번 바꿉니다. 바꿀 때마다 막대가 어디에 설지, 설 때까지 터미널 1에 몇 줄이 나올지 예상하세요. 먼저 목표를 반대쪽으로 옮깁니다. 노드, 매개변수, 값의 순서로 적습니다.

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

`Set parameter successful`이 나오고, 막대는 여섯 줄쯤 흔들리다 −0.3677rad에 섭니다. 다음에는 명령 하나로 제동 토크를 켜고 목표를 되돌립니다.

**터미널 3**

```bash
ros2 param set /controller kd 0.08 goal 0.5
```

한두 줄 만에 +0.3677rad에 섭니다. 제동 토크는 가는 길만 바꿉니다. 마지막으로 `lift`를 켭니다. `gravity`에 막대가 수평일 때 버티는 토크인 0.2943을 넣습니다.

**터미널 3**

```bash
ros2 param set /controller gravity 0.2943
```

+0.5000rad에 서고 `torque`는 +0.1411입니다. 무게를 `lift`가 맡으므로 `push`는 오차가 0이 될 때까지 막대를 옮깁니다.

## 3. 제어기를 끄고 막대 내려 보기

지금 토크는 제어기가 1초에 50번씩 새로 정합니다. 제어기를 끄면 막대는 어떻게 될까요? 3단원 끝에서 적은 예상을 다시 보고, 터미널 2에서 `Ctrl+C`를 누른 뒤 터미널 1을 지켜보세요.

```text
t=41.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
t=42.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
t=43.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

끄기 전과 똑같이 서 있습니다. 3단원에서 손으로 보낼 때처럼 마지막 토크가 `ctrl`에 남았습니다. 그러면 안전할까요? 목표를 0으로 바꾸면 막대가 내려올까요?

**터미널 3**

```bash
ros2 param set /controller goal 0.0
```

```text
Node not found
```

3초 뒤에도 같습니다. 터미널 1만 보면 제어기가 막대를 붙들고 있는 것 같지만, 목표를 받을 노드도 막대를 볼 노드도 없습니다. 사람의 손이 끼어서 목표를 0으로 바꾸려 해도 모터는 마지막 토크로 계속 밉니다.

## 4. 명령이 끊기면 모터 끄기

갑자기 끝난 제어기는 모터를 꺼 달라고 말할 틈이 없습니다. 명령이 끊긴 것은 받는 쪽이 알아채야 합니다. [simulator_2.py](simulator_2.py)가 그렇게 고친 시뮬레이터입니다. `diff`는 두 파일에서 다른 줄만 보여 줍니다.

**터미널 3**

```bash
diff tutorials/00-ros2/simulator_1.py tutorials/00-ros2/simulator_2.py
```

```text
10a11
> TIME_LIMIT = 0.5  # s that one command counts
53a55,59
> # When no command has come for 0.5 s: switch the motor off.
> def motor_off():
>     drive.ctrl[0] = 0.0
> 
> 
56a63
>     time_limit.reset()  # start the 0.5 s again
61a69
> time_limit = node.create_timer(TIME_LIMIT, motor_off)
```

`>` 뒤가 더한 줄이고, `10a11` 같은 줄은 그 위치입니다. 더한 것은 타이머 `time_limit`입니다. 0.5초가 지나면 `motor_off`를 불러 모터를 끕니다. 명령이 올 때마다 `reset()`이 0.5초를 처음부터 세므로, 제어기가 0.02초마다 답하는 동안에는 꺼지지 않습니다. 이렇게 명령을 기다리는 시간의 한계를 **시간 제한**(time limit)이라고 합니다.

터미널 1의 시뮬레이터를 끝내고 새 시뮬레이터를 실행합니다.

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator_2.py
```

2절에서 바꾼 값은 그 제어기와 함께 사라졌습니다. 이번에는 실행할 때 적습니다. `-p kd:=0.08`은 매개변수 `kd`를 0.08로 정하고 시작하라는 뜻입니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py --ros-args -p kd:=0.08 -p gravity:=0.2943
```

막대가 +0.5000rad에 선 다음 제어기를 끄면 이번에는 어떻게 될까요? 예상한 뒤 터미널 2에서 `Ctrl+C`를 누르고 터미널 1을 보세요.

```text
t=6.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
t=7.0 s  angle=-0.1416 rad  torque=+0.0000 N·m
t=8.0 s  angle=+0.0093 rad  torque=+0.0000 N·m
t=9.0 s  angle=+0.0005 rad  torque=+0.0000 N·m
```

`torque`가 0이 되고 막대가 늘어지면 맞습니다. 떨어지는 동안의 각도는 끈 순간에 따라 다릅니다.

**제어기를 꺼도 막대는 마지막 토크로 그대로 서 있습니다. 받는 쪽에 시간 제한이 있으면 0.5초 뒤에 모터가 꺼지고 막대가 떨어집니다.**

떨어지는 편이 늘 안전한 것도 아닙니다. 물건을 든 로봇팔이라면 그 자리에 붙드는 편이 나을 수 있습니다. 어느 쪽이든, 명령이 끊겼을 때 할 일은 받는 쪽에 미리 정해 둡니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다. 터미널을 새로 열었다면 `source`부터 하고, 터미널 1에서 `simulator_2.py`를 실행해 두세요.

## 5. 느린 제어기의 답이 얼마나 늦는지 재기

시간 제한은 명령이 끊긴 것만 알아챕니다. 명령이 오기는 하는데 늦으면 어떻게 될까요? 카메라 사진을 보고 답하는 제어기는 답 하나에 시간이 걸립니다. 복사본으로 그런 제어기를 만듭니다.

**터미널 2**

```bash
cp tutorials/00-ros2/controller.py logs/controller.py
```

편집기에서 `logs/controller.py`를 열면 위쪽에 이런 두 줄이 있습니다.

```python
THINKING = 0.0  # s that one answer takes
QUEUE = 1  # states that may wait while the program is thinking
```

`THINKING`을 `0.03`으로 고쳐 저장하세요. 이제 `answer`는 각도를 꺼낸 뒤 0.03초를 쉬고 답합니다. 막대는 이번에도 0.5rad에 설까요?

**터미널 2**

```bash
python3 logs/controller.py --ros-args -p kd:=0.08 -p gravity:=0.2943
```

+0.5000rad에 섭니다. 명령은 몇 초쯤 늦게 올까요? 예상한 뒤 재 보세요.

**터미널 3**

```bash
ros2 topic delay /joint_command -s
```

```text
average delay: 0.032
	min: 0.020s max: 0.040s std dev: 0.00974s window: 88
```

`average delay`가 0.03에서 0.05 사이이면 맞습니다. `WARNING`이 먼저 나오면 기다리세요. 0.03은 도착한 토크가 0.03초 전의 각도를 보고 정한 것이라는 뜻입니다. 받은 값이 얼마나 오래됐는지를 **지연**(delay)이라고 합니다. `min`과 `max`는 가장 짧은 지연과 가장 긴 지연입니다.

제어기는 명령을 보내기 전에 상태에 적힌 시각(3단원)을 그대로 옮겨 적습니다.

```python
    command.header.stamp = state.header.stamp  # the moment this torque answers
```

`ros2 topic delay`는 지금 시각에서 이 시각을 뺍니다. `-s`는 지금 시각을 시뮬레이터의 시계로 읽으라는 뜻입니다.

## 6. 대기열의 길이를 1에서 10으로 늘리기

상태는 0.02초마다 오는데 답 하나에 0.03초가 걸립니다. 답하는 동안 온 상태는 대기열에서 기다리고(2단원), `QUEUE`가 그 길이입니다. 대기열이 차면 가장 오래된 것을 버리고, 꺼낼 때도 오래된 것부터 꺼냅니다. 길이가 1이면 늘 가장 최근 상태에 답합니다.

길이를 10으로 늘리면 몇 초 전의 상태에 답하게 될까요? 상태를 더 모아 두니 막대가 더 잘 설까요? 예상한 뒤 터미널 2와 3의 프로그램을 끝내고 `QUEUE`를 `10`으로 고쳐 저장합니다. 5절의 제어기와 `ros2 topic delay`를 다시 실행하세요. 터미널 1에는 이렇게 나옵니다.

```text
t=32.0 s  angle=-0.9871 rad  torque=+0.2000 N·m
t=33.0 s  angle=+0.9832 rad  torque=-0.0305 N·m
t=34.0 s  angle=-0.5708 rad  torque=+0.2000 N·m
t=35.0 s  angle=+0.2509 rad  torque=-0.2000 N·m
```

숫자는 달라도 막대가 멈추지 않으면 맞습니다. 몇 초 지나면 터미널 3의 지연은 0.21초쯤입니다. 상태가 답보다 자주 오므로 대기열은 늘 차 있습니다. 열 개가 0.02초 간격으로 기다리므로, 맨 앞에서 꺼내는 것은 10 × 0.02 = 0.2초 전의 상태입니다.

![시간에 따른 막대의 각도. 대기열의 길이가 1이면 목표 0.5rad에 서 있고, 10이면 거의 −1rad와 1rad 사이를 오갑니다. 막대가 목표를 지나 0.89rad에 있는 순간, 제어기가 보는 막대는 0.2초 전의 −0.85rad입니다.](img/controller-node-queue.png)

위쪽 붉은 점에서 막대는 이미 목표를 지났습니다. 그런데 제어기는 0.2초 전인 아래쪽 점을 보고 위로 더 밉니다. 내려올 때도 늦습니다. 물이 늦게 따뜻해지는 샤워기의 손잡이를 지나치게 돌리는 것과 같습니다. **지금 상태를 보고 답하는 노드는 대기열의 길이를 1로 둡니다.** 시뮬레이터도 가장 최근 명령만 쓰면 되므로 대기열의 길이가 1입니다(3단원).

대기열이 차는 모습은 [토픽 연습 페이지](topics.html)의 **더 해 보기**에 있습니다.

## 7. 목표를 0.9rad로 올리기

터미널 2와 3의 프로그램을 끝내고 4절의 제어기를 다시 실행합니다. 막대가 0.5rad에 서면 목표를 0.9rad로 올리려고 합니다. 막대는 어디에 설까요? 못 미친다면 제어기가 토크를 적게 보냈을까요, 모터가 적게 냈을까요? 예상한 뒤 2절처럼 목표를 바꾸고, 제어기가 보낸 토크를 확인하세요. 3단원에서 `/joint_states`의 메시지 하나를 받은 방법을 씁니다.

<details>
<summary>풀이</summary>

**터미널 3**

```bash
ros2 param set /controller goal 0.9
```

```bash
ros2 topic echo /joint_command sensor_msgs/msg/JointState --once
```

막대는 +0.7472rad에 섭니다. 제어기가 보낸 `effort`는 0.3222인데 터미널 1의 `torque`는 +0.2000입니다. 모터가 입력 한계만큼만 냈습니다. 0.9rad에서는 버티는 데만 0.2943 × sin(0.9) = 0.2305N·m가 필요합니다. 제어기는 못 간다고 알리지 않고 계속 밉니다.

</details>

마쳤으면 실행 중인 프로그램을 `Ctrl+C`로 모두 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 제어기(controller) | 상태를 보고 명령을 정하는 쪽 | 터미널 2 |
| 매개변수(parameter) | 노드가 이름을 붙여 내놓은 설정. 대부분 실행 중에도 바꿀 수 있음 | `ros2 param set` |
| `diff` | 두 파일에서 다른 줄만 보여 주는 명령 | 시뮬레이터 두 개 |
| 시간 제한(time limit) | 명령을 기다리는 시간의 한계 | 0.5초 |
| `-p kd:=0.08` | 매개변수의 값을 정하고 시작하기 | 4절의 제어기 |
| 지연(delay) | 받은 값이 얼마나 오래됐는지 나타내는 시간 | 0.03초와 0.21초 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 4절에서 막대가 +0.3677rad에 섭니다. | `gravity`가 0입니다. 1절의 명령으로 실행했는지 보세요. `--ros-args`만 빠져도 뒤의 설정이 오류 없이 무시됩니다. `ros2 param get /controller gravity`로 지금 값을 볼 수 있습니다. |
| 5절에서 `average delay`가 0.000입니다. | 답이 느려지지 않았습니다. `logs/controller.py`를 저장했는지, 그 파일을 실행했는지 확인하세요. |
| 5절에서 막대가 계속 흔들리고 지연은 0.03초입니다. | 명령에서 `-p kd:=0.08`이 빠졌습니다. |
| 5절에서 막대가 계속 흔들리고 지연이 0.3초입니다. | `THINKING`에 0.3을 적었습니다. `0.03`으로 고치세요. |
| 6절에서 막대가 서 있고 지연이 0.03초입니다. | `QUEUE`를 고친 파일을 저장하지 않았습니다. 저장하고 제어기를 다시 실행하세요. |
| 6절에서 지연은 0.21초인데 막대가 한참 서 있습니다. | 터미널 1에서 `simulator_1.py`가 실행 중이라 막대가 목표에 멈춘 채 시작했습니다. 멈춘 막대는 0.2초 전에도 같은 각도였습니다. `simulator_2.py`로 바꾸세요. |
| 6절에서 `average delay`가 0.03부터 천천히 커집니다. | 5절의 `ros2 topic delay`가 계속 실행 중이라 그때 잰 값까지 평균에 들어갑니다. 끝내고 다시 실행하세요. |
| `average delay`가 1797941596처럼 큽니다. | `-s`를 빠뜨려 지금 시각을 컴퓨터의 시계로 읽었습니다. |
| `Wrong parameter type, expected '3' got '2'` | 소수점 없이 `1`로 적었습니다. `1.0`으로 적으세요. |
| `Invalid access to undeclared parameter(s)` | 매개변수의 이름이 틀렸습니다. `ros2 param list /controller`에 나온 이름으로 적으세요. |
| `Couldn't parse parameter override rule` | `-p kd=0.08`처럼 `:`을 빠뜨렸습니다. `:=`로 적으세요. |
| 7절의 `ros2 topic echo`에 `A message was lost!!!`가 먼저 나옵니다. | 메시지 하나를 놓쳤다는 알림입니다. 다른 노드가 이미 듣는 토픽을 새로 들으면 가끔 나옵니다. 이어서 나온 메시지를 읽으세요. |
| `Ctrl+C`를 누르자 `Traceback`이 나오고 마지막 줄이 `RuntimeError`나 `AttributeError`로 시작합니다. | 누른 순간에 따라 드물게 생깁니다. 프로그램은 끝났으니 이어서 하세요. |

## 확인하고 넘어가기

1. `simulator_2.py`에 3단원처럼 토크를 손으로 보냅니다. 모터가 중간에 꺼지지 않으려면 `--rate`에 몇보다 큰 수를 적어야 할까요?
2. 답하는 데 시간이 걸리지 않는 4절의 제어기에서 `QUEUE`만 10으로 고치면 막대가 계속 흔들릴까요?
3. 각도를 모두 파일에 적는 노드가 가끔 한 줄을 적는 데 0.1초를 씁니다. 대기열의 길이는 1과 10 가운데 어느 쪽이 나을까요?
4. 제어기를 실행해 둔 채 시뮬레이터만 끝냈다가 다시 실행했습니다. 제어기도 다시 실행해야 할까요? (1단원)

<details>
<summary>답</summary>

1. 2입니다. 1초에 두 번이면 간격이 시간 제한과 같은 0.5초라 조금만 늦어도 꺼집니다. 세 번이면 0.33초마다 오므로 꺼지지 않습니다.
2. 아닙니다. 상태가 오자마자 답하므로 대기열에 쌓이는 상태가 없습니다. 지연은 0이고 막대는 +0.5000rad에 섭니다.
3. 10입니다. 0.1초 동안 상태가 다섯 개 오는데, 길이가 1이면 하나만 남습니다. 지나간 값도 필요하면 길게 둡니다.
4. 아닙니다. 조용히 기다리다가 상태가 다시 오면 이어서 답합니다.

</details>

이제 제어기를 다른 노드로 옮기고, 명령이 끊기거나 늦을 때 막대가 어떻게 되는지 설명할 수 있습니다. 설정을 바꿀 때는 `Set parameter successful`이라는 답이 왔지만, 토픽으로 보낸 토크에는 답이 없었습니다. 막대를 처음 자세로 되돌려 달라고 부탁하고 답까지 들을 수는 없을까요? 막대가 0.5rad로 돌아가면 시뮬레이터의 `t`도 0부터 다시 시작할까요? 예상을 적어 두세요. [다음 단원](05-service-action.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**제어기 두 개 실행하기** · 4절의 두 프로그램을 실행하고, 터미널 3에서 목표가 −0.5인 제어기를 하나 더 실행합니다. 막대는 두 목표의 한가운데에 설까요?

**터미널 3**

```bash
python3 tutorials/00-ros2/controller.py --ros-args -p kd:=0.08 -p gravity:=0.2943 -p goal:=-0.5
```

어디에도 서지 못합니다. 시뮬레이터는 누가 보냈는지 가리지 않고 마지막에 온 토크로 밉니다. 그래서 모터 하나에 명령하는 노드는 하나만 둡니다. 다 봤으면 세 프로그램을 모두 끝내세요.
