# 5 · 한 번 묻고 답을 듣는 방법은 없을까요?

[입문 과정 목차](README.md) · [앞 단원 · 제어기 노드](04-controller-node.md) · [다음 단원 · 막대 끝의 위치](06-frames.md) · [용어 사전](../00-mujoco/words.md)

토픽으로 부탁하면 답이 오지 않습니다. 3단원에서 5.0N·m를 보냈을 때도 0.2N·m로 잘렸다는 말은 없었습니다. 이 단원에서는 막대를 처음 자세로 되돌려 달라고 부탁하고 답을 들은 뒤, 지금 각도를 답하는 함수를 직접 만듭니다. 그다음에는 몇 초 걸리는 일을 맡기고, 끝나지 않는 일은 도중에 취소합니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [simulator.py](simulator.py) | 부탁을 받으면 막대를 처음 자세로 되돌리고 답하는 시뮬레이터입니다. |
| [controller.py](controller.py) | 4단원의 제어기입니다. |
| [arm_action.py](arm_action.py) | 부탁받은 각도로 막대를 옮기면서 남은 각도를 알립니다. |

터미널 세 개를 열고 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Docker에서는 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하고, 파일은 컨테이너 밖의 편집기로 고칩니다. Docker 이미지에는 5절과 6절에 필요한 형식이 없으므로 두 절은 읽기만 하세요. 뒤 단원은 두 절을 해 보지 않아도 따라 할 수 있습니다.

## 1. 막대를 되돌려 달라고 부탁하기

시뮬레이터만 실행하고, 막대가 늘어져 멈출 때까지 5초쯤 기다립니다.

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator.py
```

막대를 처음 자세로 되돌려 달라고 부탁합니다. 시뮬레이터의 `t`도 0부터 다시 시작할까요? 4단원 끝에서 적은 예상을 다시 보고 실행하세요.

**터미널 3**

```bash
ros2 service call /reset std_srvs/srv/Trigger
```

```text
waiting for service to become available...
requester: making request: std_srvs.srv.Trigger_Request()

response:
std_srvs.srv.Trigger_Response(success=True, message='the bar is back at 0.5 rad')
```

첫 줄은 `/reset`에 답할 노드를 찾는다는 뜻이고, 금방 찾으면 나오지 않습니다. `response:` 아래가 답입니다. `success=True`는 부탁한 일을 했다는 뜻입니다. `message`는 막대가 0.5rad로 돌아왔다는 설명이고, 토픽의 메시지와는 이름만 같습니다. 답이 위와 같으면 터미널 1을 보세요.

```text
t=9.0 s  angle=-0.0000 rad  torque=+0.0000 N·m
t=10.0 s  angle=-0.1315 rad  torque=+0.0000 N·m
t=11.0 s  angle=-0.0132 rad  torque=+0.0000 N·m
```

멈춰 있던 막대가 0.5rad에서 다시 떨어져 흔들립니다. 1초에 한 번만 적으므로 0.5는 대개 보이지 않습니다. 각도는 부탁한 순간에 따라 다르고, 0.0000이 아닌 수가 다시 나오면 맞습니다. `t`는 0으로 돌아가지 않고 이어집니다. 까닭은 2절에서 찾습니다.

이렇게 한 번 묻고 답을 한 번 듣는 방법이 **서비스**(service)입니다. 은행 창구에서 묻고 그 자리에서 답을 듣는 것과 같습니다. 보낸 물음을 **요청**(request), 돌아온 답을 **응답**(response)이라고 합니다.

명령에는 토픽처럼 이름과 형식을 적습니다. `Trigger`(방아쇠)라는 형식은 요청에 넣을 값이 없어서 `Trigger_Request()`의 괄호가 비어 있고, 응답에는 `success`와 `message`가 있습니다.

## 2. 답하는 함수 읽기

누가 답했을까요? [simulator.py](simulator.py)에는 4단원의 `simulator_2.py`에 없던 함수 `reset`이 있습니다.

```python
def reset(request, response):
    now = data.time
    mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
    data.time = now
    response.success = True
    response.message = "the bar is back at 0.5 rad"
    return response
```

터미널 3에서 본 문장이 여기 있습니다. 함수가 불릴 때 `request`에는 받은 요청이, `response`에는 아직 비어 있는 응답이 들어 있습니다. 함수는 막대를 키프레임 `start`로 되돌리고 응답의 두 필드를 채웁니다. `True`는 '그렇다'를 나타내는 값입니다. 마지막 줄의 `return`은 함수를 끝내면서 이 응답을 ROS 2에 돌려줍니다.

키프레임을 불러오면 시간도 0이 됩니다(MuJoCo 과정 7단원). 그래서 `now`에 적어 둔 시간을 다시 넣습니다. 4단원의 `ros2 topic delay -s`처럼 시뮬레이터의 시계를 보는 프로그램이 있어서, 막대는 되돌려도 시계는 되돌리지 않습니다. 시계가 뒤로 가면 생기는 일은 7단원에서 봅니다.

파일 아래쪽의 다음 줄이 이 함수를 ROS 2에 맡깁니다.

```python
node.create_service(Trigger, "reset", reset)
```

형식, 서비스의 이름, 부를 함수의 순서입니다. 2단원의 콜백처럼 괄호 없이 맡기고, 요청이 오면 `spin`이 부릅니다.

**서비스로 물으면 답하는 노드가 함수를 한 번 실행하고, 함수가 채운 응답이 묻는 쪽에 돌아옵니다.** 4단원의 `ros2 param set`에 답이 온 것도 그 명령이 제어기의 서비스를 불렀기 때문입니다.

## 3. 지금 각도를 답하는 서비스 만들기

각도를 한 번만 알고 싶을 때는 1초에 50번 오는 `/joint_states`를 듣는 대신 물어보면 됩니다. 지금 각도를 답하는 서비스 `/get_angle`을 만드세요. 시뮬레이터를 `Ctrl+C`로 끝내고 복사본을 만듭니다.

**터미널 1**

```bash
cp tutorials/00-ros2/simulator.py logs/tell.py
```

편집기에서 `logs/tell.py`를 열어 고칩니다.

1. 함수 `reset` 아래에 함수 `tell`을 더합니다. 괄호 안의 두 이름, `success`를 채우는 줄, 마지막 줄은 `reset`과 같습니다.
2. `response.message`에는 지금 각도를 적습니다. 이 필드에는 글자만 들어갑니다. `report`처럼 `f"..."` 안에 `pivot.qpos[0]`을 `:+.4f`로 적고 그 뒤에 `rad`를 붙입니다.
3. `reset`을 맡긴 `create_service` 줄 아래에 한 줄을 더해 `tell`을 맡깁니다. 형식은 그대로 `Trigger`이고 서비스의 이름은 `"get_angle"`입니다.

저장한 뒤 복사본을 실행하고, 4단원의 제어기로 막대를 세웁니다.

**터미널 1**

```bash
python3 logs/tell.py
```

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py
```

막대가 +0.3677rad에 서면 터미널 3에서 1절처럼 `/get_angle`을 부르세요. 응답이 `success=True, message='+0.3677 rad'`이면 맞습니다.

<details>
<summary>풀이</summary>

```python
def tell(request, response):
    response.success = True
    response.message = f"{pivot.qpos[0]:+.4f} rad"
    return response
```

```python
node.create_service(Trigger, "get_angle", tell)
```

**터미널 3**

```bash
ros2 service call /get_angle std_srvs/srv/Trigger
```

</details>

터미널 1과 2의 프로그램을 `Ctrl+C`로 끝내세요. 여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 4절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하세요.

## 4. 몇 초 걸리는 일을 부탁할 방법 찾기

막대를 옮기는 일은 몇 초 걸리는데, 서비스의 답은 한 번뿐입니다. 답하는 노드가 다 옮긴 뒤에 답하면, 묻는 쪽은 얼마나 옮겼는지 모른 채 기다려야 하고, 그만두게 할 수도 없습니다. 답부터 하고 옮기면 그 뒤의 소식을 듣지 못합니다. 4단원에서 목표를 0.9로 바꿨을 때도 `Set parameter successful`이라는 답만 왔고, 막대가 0.7472rad에서 멈췄다는 말은 없었습니다.

음식을 배달시키면 소식이 여러 번 옵니다. 주문(**목표**, goal)을 넣으면 가게가 받거나 거절합니다. 오는 동안 어디쯤인지 알려 주고(**중간 알림**, feedback), 도착하면 끝났다고 알려 줍니다(**결과**, result). 도중에 **취소**(cancel)할 수도 있습니다. ROS 2에서 이렇게 일을 맡기는 방법이 **액션**(action)입니다.

```mermaid
flowchart TB
    you["터미널 3<br />일을 맡기는 쪽"] -->|"목표, 취소"| arm["터미널 2<br />노드 arm"]
    arm -->|"중간 알림, 결과"| you
    arm -->|"/joint_command<br />토크"| simulator["터미널 1<br />노드 simulator"]
    simulator -->|"/joint_states<br />각도"| arm
```

터미널 3과 노드 `arm` 사이의 두 화살표가 액션입니다. `arm`은 4단원의 제어기 자리에서 토크를 보내므로, 제어기는 실행하지 않습니다.

## 5. 막대를 0.5rad까지 옮겨 달라고 하기

액션에도 형식이 필요합니다. ROS 2의 기본 설치에는 각도를 목표로 받는 형식이 없어서, 거북이를 움직이는 연습 프로그램 `turtlesim`의 것을 빌립니다. 처음 한 번만 설치하면 되고, 인터넷이 필요합니다. Docker에서는 여기부터 6절까지 읽기만 하세요.

**터미널 2**

```bash
sudo apt update
```

```bash
sudo apt install ros-lyrical-turtlesim-msgs
```

시뮬레이터를 실행하고, 막대가 멈추면 `arm`을 실행합니다. [arm_action.py](arm_action.py)는 이 과정에서 배우지 않는 기능도 쓰므로 실행만 합니다.

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator.py
```

**터미널 2**

```bash
python3 tutorials/00-ros2/arm_action.py
```

`arm`은 아무것도 적지 않고 목표를 기다립니다. 0.5rad를 목표로 보내면 3초쯤 걸려 막대를 천천히 옮기면서 0.5초마다 남은 각도를 알립니다. 터미널 3에는 답이 모두 몇 번 올까요?

**터미널 3**

```bash
ros2 action send_goal /go_to_angle turtlesim_msgs/action/RotateAbsolute '{theta: 0.5}' --feedback
```

`theta`는 목표 각도(rad)이고, `--feedback`은 중간 알림도 보여 달라는 뜻입니다. 아래에서는 `Feedback` 네 개를 `...`으로 줄였습니다.

```text
Waiting for an action server to become available...
Sending goal:
     theta: 0.5

Goal accepted with ID: e7d59c0eb2874d899b7ef3719198972b

Feedback:
    remaining: 0.5

Feedback:
    remaining: 0.30300891399383545

...

Feedback:
    remaining: 0.010265837423503399

Result:
    delta: 0.49481046199798584

Goal finished with status: SUCCEEDED
```

여덟아홉 번입니다. 목표를 받아들였다는 `Goal accepted`가 한 번, 남은 각도 `remaining`이 예닐곱 번, 끝나면 돌아간 각도 `delta`가 한 번 옵니다. 맨 윗줄은 1절에서처럼 답할 노드를 찾는다는 뜻입니다. `remaining`이 0.5부터 줄어들고 성공했다는 `SUCCEEDED`로 끝나면 다음으로 넘어가세요. ID와 도중의 숫자는 실행할 때마다 다르고, 첫 `Feedback`이 `Goal accepted`보다 먼저 나올 때도 있습니다.

`arm`은 남은 각도가 0.01rad 이하이면 도착으로 칩니다. 그래서 `delta`는 0.49쯤이고 터미널 2에는 `arrived at +0.49 rad`가 나옵니다. 막대는 조금 더 가서 0.5rad에 섭니다.

## 6. 거절되는 목표와 끝나지 않는 목표 보내기

이 관절의 운동 범위는 양쪽으로 1.0rad까지입니다. 1.5를 목표로 보내면 막대가 1.0rad까지 가서 멈출까요? 터미널 3에서 5절의 마지막 명령을 `0.5` 대신 `1.5`로 보내세요. 마지막 줄은 이렇습니다.

```text
Goal was rejected.
```

목표를 거절한다는 답이고, 막대는 움직이지 않습니다. 까닭은 터미널 2에 나옵니다.

```text
refused: the joint turns only 1.0 rad to each side
```

운동 범위를 벗어나서 거절했다는 뜻입니다. 3단원의 5.0N·m는 말없이 잘렸지만 `arm`은 못 한다고 답합니다.

이번에는 운동 범위 안인 0.9를 보냅니다. `remaining`은 얼마에 머물까요? 4단원에서 모터가 막대를 어디까지 들어 올렸는지 떠올려 계산한 뒤 보내세요.

```text
Feedback:
    remaining: 0.15281184017658234
```

0.1528이 되풀이되고 끝나지 않습니다. 그 전에 0.14쯤이 한 번 나온 것은 막대가 올라오던 속도로 조금 더 갔다가 내려왔기 때문입니다. 모터가 버티는 가장 큰 각도가 0.7472rad라서 0.9 − 0.7472 = 0.1528rad가 늘 남습니다. `arm`은 목표가 운동 범위 안인지는 보지만, 모터가 거기까지 들 수 있는지는 따지지 않습니다. **받아들였다는 답이 끝까지 간다는 약속은 아닙니다.** 그래서 중간 알림을 보다가 막힌 것을 알면 취소합니다.

터미널 3에서 `Ctrl+C`를 누르면 취소가 `arm`에 전해지지 않을 때가 있습니다. 그래서 터미널 4를 새로 열어 `source`부터 하고 취소를 부탁합니다. 막대는 떨어질까요?

**터미널 4**

```bash
ros2 service call /go_to_angle/_action/cancel_goal action_msgs/srv/CancelGoal
```

취소는 액션 `/go_to_angle`에 딸린 서비스로 부탁합니다. 긴 응답은 읽지 않아도 됩니다. 터미널 3은 이렇게 끝납니다.

```text
Result:
    delta: 0.2471882402896881

Goal finished with status: CANCELED
```

막대는 떨어지지 않습니다. 취소를 받은 `arm`이 0.7472rad에 붙들고 있습니다. `delta`는 출발한 0.5rad부터 여기까지 돌아간 각도입니다. 다 봤으면 실행 중인 프로그램을 `Ctrl+C`로 모두 끝내세요.

## 7. 토픽, 서비스, 액션 가운데 고르기

세 방법에서 오가는 것을 시간 순서로 그렸습니다. 형식의 가운데 낱말도 차례로 `msg`, `srv`, `action`으로 다릅니다.

![토픽은 simulator가 각도를 계속 보내기만 합니다. 서비스는 요청 하나에 응답이 하나 옵니다. 액션은 목표 0.5를 보내면 수락, 남은 각도 일곱 번, 결과 0.49가 차례로 오고, 도중에 언제든 취소할 수 있습니다.](img/service-action-three-ways.png)

| 방법과 예 | 돌아오는 답 | 알맞은 일 |
| --- | --- | --- |
| 토픽 `/joint_states` | 없음 | 계속 바뀌는 값 알리기 |
| 서비스 `/reset` | 일이 끝난 뒤 한 번 | 금방 끝나는 일 부탁하기 |
| 액션 `/go_to_angle` | 수락이나 거절, 중간 알림, 결과 | 몇 초씩 걸리는 일 맡기기 |

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 서비스(service) | 한 번 묻고 답을 한 번 듣는 방법 | `/reset` |
| 요청(request) | 서비스에 보내는 물음 | 1절의 `request:` |
| 응답(response) | 서비스에서 돌아오는 답 | 1절의 `response:` |
| `return` | 함수를 끝내면서 값을 돌려주는 표시 | `return response` |
| 액션(action) | 시간이 걸리는 일을 맡기고 중간 알림과 결과를 듣는 방법 | `/go_to_angle` |
| 목표(goal) | 액션으로 맡기는 일 | `theta: 0.5` |
| 중간 알림(feedback) | 일이 끝날 때까지 되풀이해 오는 소식. MuJoCo 과정 11단원의 피드백과 영어 낱말만 같음 | `remaining` |
| 결과(result) | 일이 끝났을 때 한 번 오는 답 | `delta` |
| 취소(cancel) | 맡긴 일을 도중에 그만두게 하기 | `CANCELED` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 1절에서 `waiting for service to become available...`만 나옵니다. | `/reset`에 답할 노드가 없습니다. 터미널 1에서 실행 중인 파일이 `simulator.py`인지 보세요. 4단원의 `simulator_2.py`에는 `/reset`이 없습니다. |
| 답은 왔는데 막대가 +0.5000rad에 그대로 서 있습니다. | 4단원의 제어기가 아직 실행 중입니다. 끝내고 다시 부탁하세요. |
| 3절에서 `waiting for service to become available...`만 나옵니다. | 시뮬레이터에 `/get_angle`이 없습니다. 있는지는 `ros2 service list`로 봅니다. 저장한 `logs/tell.py`를 실행했는지, 새 `create_service` 줄이 `rclpy.spin(node)`보다 위에 있는지 확인하세요. `spin` 아래의 줄은 시뮬레이터가 끝날 때까지 실행되지 않습니다. 고친 뒤에는 시뮬레이터를 다시 실행합니다. |
| 3절에서 답이 오지 않고 터미널 1이 `TypeError` 한 낱말로 끝나 있습니다. | `tell`의 마지막에 `return response`가 빠졌습니다. 기다리는 터미널 3은 `Ctrl+C`로 끝내세요. |
| 터미널 1이 `name 'angle' is not defined`로 끝나 있습니다. | `angle`은 `report` 안에서만 쓰는 이름입니다. `pivot.qpos[0]`을 적으세요. |
| 터미널 1이 `The 'message' field must be of type 'str'`로 끝나 있습니다. | `response.message`에 숫자를 넣었습니다. `f"..."`로 감싸세요. |
| 응답에 `{pivot.qpos[0]:+.4f}`가 그대로 나옵니다. | 따옴표 앞에 `f`가 빠졌습니다. |
| 응답이 `success=False`입니다. | `tell`에서 `success`를 채우지 않았습니다. 채우지 않으면 `False`, 즉 '아니다'가 돌아옵니다. |
| 터미널 2에 `Install the action type: ...`이나 터미널 3에 `The passed action type is invalid`가 나옵니다. | 5절의 설치를 하지 않았습니다. Docker에서는 5절과 6절을 읽기만 하세요. |
| `Waiting for an action server to become available...`에서 더 나아가지 않습니다. | `arm`이 실행 중이 아닙니다. 터미널 2에서 3절의 제어기를 끝내지 않았다면 그 뒤에 입력한 명령은 실행되지 않았습니다. `Ctrl+C`로 끝내고 `arm`을 실행하세요. |
| 목표가 0.5인데 `remaining`이 0.5에서 줄지 않습니다. | 시뮬레이터가 꺼져 있습니다. 터미널 1에서 실행하면 줄어들기 시작합니다. |
| 목표가 0.5인데 `remaining`이 0.12 근처에서 오르내립니다. | 3절의 `controller.py`가 다른 터미널에서 아직 실행 중이라 두 노드가 함께 토크를 보냅니다. 제어기를 끝내세요. |
| `Feedback` 없이 `delta: 0.0`으로 끝납니다. | 막대가 이미 그 각도에 있습니다. 목표 `0.0`을 보내 막대를 내린 뒤 다시 보내세요. |
| 0.5를 보내도 거절되고, 터미널 2에 `refused: the last goal is not finished`가 나옵니다. | 앞의 목표가 아직 끝나지 않았습니다. 6절의 취소 명령을 먼저 실행하세요. |
| `arm stopped` 뒤에 `Goal state not set`이 든 줄이 나옵니다. | 막대를 옮기는 도중에 끝냈습니다. 이미 끝났으니 이어서 하세요. |
| 터미널 3에서 `Ctrl+C`를 누르자 `Executor is already spinning`이 나옵니다. | 목표를 보낸 프로그램만 끝났고 취소는 전해지지 않았을 수 있습니다. 터미널 2에 `canceled`가 없으면 6절의 취소 명령을 실행하세요. |

## 확인하고 넘어가기

1. 배터리 잔량을 계속 알리기, 카메라에 사진을 한 장 찍어 달라고 하기, 블록을 수납장까지 옮기기에는 각각 무엇이 알맞을까요?
2. 4단원의 제어기가 막대를 +0.5000rad에 세워 두었을 때 `/reset`을 부르면 터미널 1에서 무엇이 달라질까요?
3. `reset` 함수에 3초를 쉬는 줄을 더하고 부르면, 그 3초 동안 막대는 어떻게 될까요? (3단원)
4. 막대를 0.5rad로 옮긴 뒤 터미널 2의 `arm`을 끝내면 막대는 어떻게 될까요? (4단원)

<details>
<summary>답</summary>

1. 차례로 토픽, 서비스, 액션입니다. 잔량은 묻지 않아도 계속 알리고, 사진은 금방 찍습니다. 옮기는 일은 오래 걸리고 도중에 멈춰야 할 수도 있습니다.
2. 거의 달라지지 않습니다. 돌아간 자세와 제어기의 목표가 모두 0.5rad입니다. 그래서 1절에서는 제어기를 실행하지 않았습니다.
3. 멈춰 있습니다. 시뮬레이터의 `spin`은 함수를 하나씩 부르므로 `reset`이 끝날 때까지 `tick`을 부르지 못합니다. 서비스에 금방 끝나는 일만 맡기는 까닭입니다.
4. 0.5초 뒤 모터가 꺼지고 떨어집니다. `simulator.py`에도 4단원의 시간 제한이 들어 있습니다.

</details>

이제 다른 노드에 한 번 묻고 답을 들을 수 있고, 오래 걸리는 일은 액션으로 맡길 수 있습니다. 시뮬레이터가 `/joint_states`로 알리는 자세는 각도 하나뿐입니다. 0.5라는 숫자만 받은 프로그램이 막대 끝의 높이를 계산할 수 있을까요? 예상을 적어 두세요. [다음 단원](06-frames.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**시계까지 되돌리기** · `reset`에서 `data.time = now` 줄을 지우면 터미널 1의 `t`는 어떻게 될까요? 복사본을 하나 더 만듭니다.

**터미널 1**

```bash
cp tutorials/00-ros2/simulator.py logs/clock.py
```

편집기에서 `logs/clock.py`의 `data.time = now` 줄을 지우고 저장한 뒤 실행하세요.

**터미널 1**

```bash
python3 logs/clock.py
```

`t`가 5초를 넘으면 터미널 3에서 1절의 `ros2 service call` 명령을 실행합니다. 터미널 1에는 이렇게 나옵니다.

```text
t=8.0 s  angle=-0.0000 rad  torque=+0.0000 N·m
t=0.3 s  angle=-0.1734 rad  torque=+0.0000 N·m
```

`t`가 1.0 이하로 떨어졌다가 다시 커지면 맞습니다. 0.3초의 줄이 나중에 나왔지만, 시각만 비교하면 8.0초의 줄이 나중 것으로 보입니다. 메시지에 적힌 시각으로 새것과 옛것을 나누는 노드도 이렇게 착각해서, 되돌린 뒤의 상태를 옛것으로 여깁니다. 그런 노드는 6단원 7절에 나옵니다. 다 봤으면 시뮬레이터를 끝내세요.
