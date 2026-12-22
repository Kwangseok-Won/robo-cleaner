# 2 · 내 파이썬 프로그램도 말하고 들을 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 토픽](01-topic.md) · [다음 단원 · 시뮬레이터 노드](03-simulator-node.md) · [용어 사전](../00-mujoco/words.md)

1단원에서는 보낼 값을 명령에 직접 적었습니다. 하지만 막대의 각도처럼 계속 바뀌는 값은 프로그램 안에 있습니다. 파이썬 프로그램이 스스로 말하고 들으려면 무엇을 적어야 할까요? 20줄쯤 되는 프로그램 두 개를 읽고 고친 뒤, MuJoCo가 계산한 막대의 각도를 다른 터미널에서 듣습니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [talk.py](talk.py) | 1초마다 새 숫자를 보냅니다. |
| [listen.py](listen.py) | 숫자가 올 때마다 화면에 적습니다. |

터미널 세 개를 열고 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Docker에서도 이 단원을 모두 할 수 있습니다. `source` 명령은 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하고, 파일은 컨테이너 밖의 편집기로 고칩니다.

## 1. 파이썬 프로그램으로 말하기

말하는 쪽을 파이썬 프로그램으로 바꿉니다. 듣는 쪽은 1단원의 명령 그대로입니다.

**터미널 1**

```bash
python3 tutorials/00-ros2/talk.py
```

```text
sent 0.1
sent 0.2
sent 0.3
```

1초마다 0.1씩 커지는 숫자를 보냅니다. 막대의 각도(rad)라고 생각하세요. 이 과정에서는 `uv run`을 쓰지 않습니다. uv의 폴더에는 ROS 2가 없지만, `ros.sh`로 준비한 터미널의 `python3`은 ROS 2와 MuJoCo를 모두 찾습니다.

벌써 몇 개를 보냈습니다. 지금부터 들으면 처음의 0.1이 나올까요?

**터미널 2**

```bash
ros2 topic echo /angle std_msgs/msg/Float64
```

```text
data: 0.7
---
data: 0.8
---
```

지나간 0.1은 나오지 않습니다(1단원). 첫 숫자는 언제 듣기 시작했는지에 따라 다릅니다. 그 뒤로 두 터미널의 숫자가 같으면 다음으로 넘어가세요.

## 2. talk.py 읽기

두 프로그램을 실행해 둔 채 [talk.py](talk.py)를 위에서부터 읽습니다.

```python
import rclpy
from std_msgs.msg import Float64
```

`rclpy`는 파이썬에서 ROS 2를 쓰게 해 주는 함수 모음입니다. 둘째 줄은 `std_msgs.msg`에 든 것 가운데 `Float64`만 꺼내 씁니다. 1단원에서 `std_msgs/msg/Float64`로 적은 메시지 형식입니다.

```python
rclpy.init()
node = rclpy.create_node("talker")
```

첫 줄은 ROS 2를 쓸 준비를 하고, 둘째 줄은 `talker`라는 이름의 **노드**(node)를 만듭니다. 노드는 ROS 2에서 서로 말하고 듣는 참가자입니다. 지금 두 터미널에서 프로그램이 하나씩 실행 중입니다. 노드의 이름을 보여 주는 다음 명령에는 몇 개가 나올까요?

**터미널 3**

```bash
ros2 node list
```

```text
/talker
```

하나입니다. 목록이 비어 있으면 3초 뒤에 한 번 더 실행하세요. 터미널 2의 듣는 명령도 노드를 만들지만, `ros2 topic`이 만든 노드는 이 목록에서 숨겨집니다. 이름 앞의 `/`는 ROS 2가 붙입니다.

```python
# Message type, topic name, and how many messages may wait to be sent.
publisher = node.create_publisher(Float64, "angle", 10)
```

토픽 `/angle`에 `Float64` 메시지를 발행할 준비를 합니다. 보내는 일이 밀리면 메시지는 **대기열**(queue)에서 차례를 기다립니다. 마지막의 10은 대기열의 길이, 즉 기다릴 수 있는 메시지의 수입니다. 1초에 하나씩 보낼 때는 밀리지 않지만, 4단원에서는 이런 숫자 하나 때문에 막대가 멈추지 못합니다.

```python
for number in range(1, 1000):
    message = Float64()
    message.data = number / 10  # rad
    publisher.publish(message)
    print("sent", message.data)
    time.sleep(PAUSE)
```

`range(1, 1000)`은 1부터 999까지입니다. 한 번 되풀이할 때마다 `Float64()`로 새 메시지를 만들고 `data`에 값을 넣습니다. 1단원에서 `'{data: 0.5}'`로 숫자를 넣은 그 칸입니다. 메시지 안의 이름 붙은 칸을 **필드**(field)라고 합니다. `publish`가 메시지를 보낸 뒤 `time.sleep`이 `PAUSE`에 적은 1초 동안 프로그램을 쉬게 합니다. `time`은 `math`처럼 파이썬에 들어 있습니다.

## 3. 듣는 쪽을 먼저 실행하고 첫 숫자 듣기

1단원 끝에서 적은 예상을 확인합시다. 터미널 1과 2의 프로그램을 `Ctrl+C`로 끝내세요. 터미널 1에는 이렇게 나옵니다.

```text
^CTraceback (most recent call last):
  File "/src/tutorials/00-ros2/talk.py", line 21, in <module>
    time.sleep(PAUSE)
    ~~~~~~~~~~^^^^^^^
KeyboardInterrupt
```

고장이 아닙니다. 맨 앞의 `^C`는 `Ctrl+C`를 누른 표시이고, 마지막 줄의 `KeyboardInterrupt`는 키보드로 끝냈다는 뜻입니다. `File` 뒤의 폴더 이름은 컴퓨터마다 다릅니다.

이번에는 듣는 쪽도 파이썬 프로그램으로 바꾸고 먼저 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/listen.py
```

아직 말하는 쪽이 없어 조용합니다. 이제 `talk.py`를 실행하면 첫 숫자로 무엇이 들릴까요?

**터미널 1**

```bash
python3 tutorials/00-ros2/talk.py
```

터미널 2에는 이렇게 나옵니다.

```text
heard 0.2
heard 0.3
heard 0.4
```

터미널 1에는 `sent 0.1`이 있는데 0.1은 들리지 않았습니다. `talk.py`는 시작하자마자 0.1을 보내는데, 그때는 두 노드가 아직 서로를 찾지 못했습니다. **따로 정하지 않으면 서로를 찾기 전에 보낸 메시지는 전해지지 않습니다.**

찾는 데 걸리는 시간은 실행할 때마다 다릅니다. 0.1초도 걸리지 않을 때가 많지만, 길면 3초쯤 걸려 0.3이나 0.4부터 들립니다. 드물게 0.1부터 들린다면 서로를 먼저 찾은 것이니 `talk.py`를 끝내고 다시 실행해 보세요.

이 설명이 맞다면 5초쯤 쉬었다가 말할 때는 0.1부터 들려야 합니다. 터미널 1의 `talk.py`를 끝내고 복사본으로 확인합시다.

**터미널 1**

```bash
cp tutorials/00-ros2/talk.py logs/talk.py
```

편집기에서 `logs/talk.py`를 열어 `for` 줄 위에 다음 줄을 들여 쓰지 않고 적은 뒤 저장합니다.

```python
time.sleep(5)
```

터미널 2는 그대로 두고 복사본을 실행합니다.

**터미널 1**

```bash
python3 logs/talk.py
```

5초 뒤 터미널 2에 이어서 나옵니다.

```text
heard 0.1
heard 0.2
heard 0.3
```

이번에는 0.1부터 들립니다. 쉬는 동안 두 노드가 서로를 찾았습니다.

![위: 실행하자마자 말하면 0.1은 서로 찾기 전에 나가서 사라지고 0.2부터 들립니다. 아래: 5초 쉬고 말하면 서로 찾은 뒤라 0.1부터 들립니다.](img/node-first-number.png)

각도처럼 계속 보내는 값이라면 처음 몇 개를 놓쳐도 다음 값이 곧 옵니다.

## 4. 함수를 맡기고 기다리기

듣는 쪽은 메시지가 언제 올지 모릅니다. [listen.py](listen.py)는 어떻게 숫자가 올 때마다 적었을까요?

```python
def heard(message):
    print("heard", message.data)
```

받은 숫자를 화면에 적는 함수입니다. 그런데 파일 어디에도 이 함수를 부르는 줄이 없습니다. 누가 불렀을까요?

식당에 전화번호를 남기면 자리가 났을 때 식당이 전화를 겁니다. `listen.py`도 노드 `listener`를 만든 뒤, 메시지가 오면 불러 달라고 이 함수를 ROS 2에 맡깁니다.

```python
# Message type, topic name, who to call, and how many messages may wait to be read.
node.create_subscription(Float64, "angle", heard, 10)
```

토픽 `/angle`을 구독하면서 `heard`를 괄호 없이 적었습니다. `heard()`는 지금 부르라는 뜻이고, `heard`는 함수를 건네주기만 합니다. 이렇게 맡겨 두면 나중에 불리는 함수를 **콜백**(callback)이라고 합니다. 원래 되걸어 오는 전화를 뜻하는 말입니다. 10은 듣는 쪽 대기열의 길이입니다.

```python
try:
    rclpy.spin(node)  # wait here and call heard() for every message
except KeyboardInterrupt:
    print("listener stopped")
```

`heard`를 부른 것은 `spin`입니다. 이 줄에 머물면서 메시지가 올 때마다 그것을 `message`에 넣어 `heard`를 부릅니다. `try:` 아래를 실행하다가 `Ctrl+C`를 누르면 `except KeyboardInterrupt:` 아래로 건너갑니다. 터미널 2에서 눌러 보세요. 3절처럼 여러 줄이 나오는 대신 `listener stopped` 한 줄만 나옵니다.

전화번호를 남기고 전화기를 끄면 어떻게 될까요? `spin`이 없는 복사본으로 알아봅시다. 터미널 1은 계속 말하게 둡니다.

**터미널 2**

```bash
cp tutorials/00-ros2/listen.py logs/listen.py
```

편집기에서 `logs/listen.py`를 열어 `try:`부터 끝까지 네 줄을 지우고 저장합니다. 실행하면 무엇이 나올까요?

**터미널 2**

```bash
python3 logs/listen.py
```

아무것도 적지 않고 1초쯤 뒤에 오류 없이 끝납니다. 함수는 맡겼지만 기다리는 줄이 없어서, 파일 끝까지 실행하고 끝났습니다. `spin` 대신 `time.sleep`으로 오래 쉬게 해도 `heard`는 불리지 않습니다. **콜백은 `spin`이 기다리는 동안에만 불립니다.**

**파이썬 프로그램은 `create_publisher`와 `publish`로 말하고, `create_subscription`에 맡긴 함수와 `spin`으로 듣습니다.** 여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하세요.

## 5. 같은 파일을 두 번 실행하기

터미널 1에서 `logs/talk.py`가 말하고 있습니다. 끝났으면 다시 실행하세요. 터미널 2에서도 같은 파일을 실행하면 노드는 몇 개가 될까요?

**터미널 2**

```bash
python3 logs/talk.py
```

`sent 0.1`이 나온 뒤 물어봅니다.

**터미널 3**

```bash
ros2 node list
```

```text
WARNING: Be aware that there are nodes in the graph that share an exact name, which can have unintended side effects.
/talker
/talker
```

둘입니다. 하나만 나왔다면 3초 뒤에 한 번 더 실행하세요. 파일은 하나여도 실행할 때마다 노드가 하나씩 생깁니다. 첫 줄은 이름이 똑같은 노드가 있다는 경고입니다. 이제 들으면 어느 쪽의 숫자가 나올까요?

**터미널 3**

```bash
python3 tutorials/00-ros2/listen.py
```

```text
heard 1.8
heard 0.6
heard 1.9
heard 0.7
```

몇 초 지나면 두 노드의 숫자가 번갈아 나옵니다. 값은 실행할 때마다 다릅니다. 이 메시지에는 누가 보냈는지 적혀 있지 않습니다. 앞으로 숫자가 이렇게 오르내리면 `ros2 topic info`로 말하는 쪽의 수를 세어 보세요. 잊고 끝내지 않은 프로그램이 있을 수 있습니다.

이름은 실행할 때 바꿀 수 있습니다. 터미널 2와 3의 프로그램을 끝내고 다음을 실행합니다. `__`는 밑줄 두 개입니다.

**터미널 2**

```bash
python3 logs/talk.py --ros-args -r __node:=talker2
```

`--ros-args` 뒤에는 ROS 2에 주는 설정을 적습니다. `-r __node:=talker2`는 노드의 이름을 `talker2`로 바꾸라는 뜻입니다. 이번에도 경고가 나올까요?

**터미널 3**

```bash
ros2 node list
```

```text
/talker
/talker2
```

경고가 없습니다. 4단원에서는 노드를 이름으로 골라 설정을 바꿉니다. 터미널 1과 2의 프로그램을 끝내세요.

## 6. MuJoCo가 계산한 각도 보내기

지금까지 보낸 숫자는 지어낸 것입니다. MuJoCo가 계산한 막대의 각도를 0.1초마다 보내는 프로그램을 만드세요. `logs/talk.py`를 복사해 고칩니다.

**터미널 1**

```bash
cp logs/talk.py logs/bar.py
```

1. `import rclpy` 위에 `import mujoco`를 더하고, `PAUSE`를 0.1로 고칩니다.
2. `time.sleep(5)` 위에서 모델과 데이터를 만들고 시작 자세를 불러옵니다. 파일은 `tutorials/01-mujoco/pendulum.xml`, 키프레임은 `start`입니다. MuJoCo 과정 10단원의 [hold.py](../00-mujoco/hold.py)에 비슷한 줄이 있고 막대도 같습니다.
3. `for` 안에서 먼저 시간을 0.1초 진행합니다. 한 스텝은 0.002초입니다.
4. `message.data`에 관절 `pivot`의 각도를 넣습니다.

듣는 쪽은 원래의 `listen.py`를 쓰고, 이번에도 먼저 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/listen.py
```

**터미널 1**

```bash
python3 logs/bar.py
```

터미널 2의 첫 세 줄이 소수점 아래 네 자리까지 다음과 같으면 맞게 고친 것입니다.

```text
heard 0.355831167408059
heard 0.07953391499192458
heard -0.13145154770516343
```

둘째 줄은 0.5rad에서 놓은 막대의 0.2초 뒤 각도로, `hold.py`에서 토크가 0일 때의 0.0795rad와 같습니다. 막대가 멈춰 가면 `e-05`로 끝나는 수도 나옵니다. 앞의 수에 0.00001을 곱한다는 뜻이니 거의 0입니다.

<details>
<summary>풀이</summary>

`import time`부터 끝까지입니다. 0.1초는 50스텝입니다.

```python
import time

import mujoco
import rclpy
from std_msgs.msg import Float64

PAUSE = 0.1  # s between two messages

rclpy.init()
node = rclpy.create_node("talker")

# Message type, topic name, and how many messages may wait to be sent.
publisher = node.create_publisher(Float64, "angle", 10)

model = mujoco.MjModel.from_xml_path("tutorials/01-mujoco/pendulum.xml")
data = mujoco.MjData(model)
mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)

time.sleep(5)
for number in range(1, 1000):
    mujoco.mj_step(model, data, nstep=50)
    message = Float64()
    message.data = data.joint("pivot").qpos[0]  # rad
    publisher.publish(message)
    print("sent", message.data)
    time.sleep(PAUSE)
```

`message.data`의 `data`는 메시지의 필드이고 `data.joint`의 `data`는 MuJoCo의 데이터입니다. 이름만 같습니다.

</details>

`listen.py`는 한 글자도 고치지 않았습니다. 듣는 쪽은 토픽과 메시지 형식만 알면 되고, 누가 어떻게 만든 숫자인지는 몰라도 됩니다. 두 프로그램을 `Ctrl+C`로 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| `rclpy` | 파이썬에서 ROS 2를 쓰게 해 주는 함수 모음 | `import rclpy` |
| `from ... import ...` | 모음에 든 것 가운데 하나만 꺼내 쓰는 표시 | `Float64` |
| 노드(node) | ROS 2에서 이름을 가지고 말하거나 듣는 참가자. 프로그램을 실행하면 생김 | `/talker` |
| 대기열(queue) | 메시지가 차례를 기다리는 곳. 길이는 기다릴 수 있는 메시지의 수 | 마지막 숫자 10 |
| 필드(field) | 메시지 안의 이름 붙은 칸 | `data` |
| 콜백(callback) | 맡겨 두면 메시지가 왔을 때 불리는 함수 | `heard` |
| `spin` | 기다리면서 콜백을 불러 주는 함수 | `listen.py` |
| `try:`, `except KeyboardInterrupt:` | 실행하다가 `Ctrl+C`를 누르면 건너갈 곳을 정하는 표시 | `listener stopped` |
| `-r __node:=` | 파일을 고치지 않고 노드의 이름을 바꿔 실행하기 | `talker2` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 숫자를 보내는데 듣는 쪽이 계속 조용합니다. | 한 터미널에서 `ros.sh`를 실행하지 않았습니다. Docker의 첫 터미널에서는 빠뜨려도 `talk.py`가 오류 없이 실행됩니다. `ros.sh`를 실행해도 조용하면 1단원의 순서대로 `list`와 `info`를 보세요. |
| `No module named 'rclpy'`, `No module named 'mujoco'` | 이 터미널에서 `source tutorials/00-ros2/ros.sh`를 실행하지 않았습니다. |
| `ros.sh`를 실행했는데도 `No module named`가 나옵니다. | `uv run`으로 실행했습니다. `python3`으로 실행하세요. |
| `logs/`의 파일을 고쳤는데 고치기 전과 똑같이 실행됩니다. | 저장하지 않았습니다. 편집기에서 저장하고 다시 실행하세요. |
| `IndentationError: unexpected indent` | 3절에서 `time.sleep(5)` 앞에 빈칸이 있습니다. 줄의 맨 앞부터 적으세요. |
| `expected an indented block after 'try' statement` | 4절에서 `spin` 줄만 지웠습니다. `try:`부터 끝까지 지우세요. |
| 5절의 둘째 목록에도 경고가 나오고 `/talker2`가 없습니다. | `__node`의 밑줄을 하나만 적었습니다. 두 개를 적으세요. |
| `The 'data' field must be of type 'float'` | 6절에서 `qpos` 뒤에 `[0]`이 빠졌습니다. |
| 6절의 숫자가 모두 0.0입니다. | 시작 자세를 불러오는 줄이 빠졌습니다. |
| 6절의 숫자가 모두 0.5입니다. | `for` 안에 `mj_step` 줄이 빠졌습니다. |
| 6절의 숫자가 0.4998부터 조금씩 줄어듭니다. | `mj_step`에 `nstep=50`이 빠졌습니다. |
| 6절의 첫 숫자가 0.3607로 시작합니다. | `hold.py`처럼 센서에서 각도를 읽으면서 `mj_forward`를 빠뜨렸습니다. `data.joint("pivot").qpos[0]`을 읽으세요. |

## 확인하고 넘어가기

1. `time.sleep(5)`를 `rclpy.init()` 위에 두면, 먼저 실행해 둔 `listen.py`에 0.1이 들릴까요?
2. `talk.py`의 `for` 줄 위에 함수 `heard`와 `create_subscription` 줄을 더하면, 말하면서 듣기도 할까요?
3. 듣는 프로그램을 직접 쓰면서 토픽 이름을 `"angel"`로 적었습니다. 오류가 나올까요? 무엇으로 찾을까요? (1단원)

<details>
<summary>답</summary>

1. 대개 들리지 않습니다. 5초를 쉰 뒤에야 노드가 생기고, 생기자마자 0.1을 보냅니다. 노드가 생긴 뒤에 쉬어야 서로 찾을 시간이 있습니다.
2. 듣지 못합니다. 콜백은 `spin`이 기다리는 동안에만 불리는데 `talk.py`에는 `spin`이 없습니다. 말하면서 듣는 방법은 3단원에서 봅니다.
3. 오류는 없고 조용합니다. 말하는 쪽도 실행해 둔 채 `ros2 topic list`를 보면 `/angel`과 `/angle`이 함께 나옵니다.

</details>

**더 해 보기** · 듣는 쪽이 느리면 어떤 숫자를 처리하게 될까요? [토픽 연습 페이지](topics.html)에서 **더 해 보기**를 펼치고 아래쪽의 **시작**을 누른 뒤, **대기열 길이**를 10과 1로 바꿔 보세요.

이제 파이썬 프로그램으로 메시지를 보내고 받을 수 있습니다. 하지만 `bar.py`는 말하기만 하고, 막대를 밀어 달라는 부탁은 듣지 못합니다. MuJoCo 과정 10단원에서 0.2N·m는 막대를 0.747rad까지 들어 올렸습니다. 다른 터미널에서 절반인 0.1N·m를 보내면 막대도 절반 각도에서 멈출까요? 예상을 적어 두세요. [다음 단원](03-simulator-node.md)에서 숫자로 확인합니다.
