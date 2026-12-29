# 5 · 멈춰 있는 막대를 모터는 어느 쪽으로 밀고 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 로봇의 모양과 자리](04-robot-model.md) · [다음 단원 · 클릭한 자리](06-click.md) · [용어 사전](../00-mujoco/words.md)

무거운 가방을 들고 가만히 서 있으면, 가방은 움직이지 않아도 팔은 힘을 쓰고 있습니다. 막대를 0.5rad에 세워 둔 모터도 그럴까요? 지금까지 창에는 막대의 자리만 보이고 모터가 미는 쪽은 보이지 않았습니다. 이 단원에서는 토크를 듣는 파이썬 프로그램으로 화살표를 그립니다. 그다음 끝점이 지나간 길과 숫자를 더하고, 중력의 화살표를 직접 그려 모터의 화살표와 비교합니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [arrow.py](arrow.py) | 모터의 토크를 막대 끝의 화살표로 그립니다. |
| [drawing.py](drawing.py) | 끝점이 지나간 길, 토크의 화살표, 숫자를 함께 그립니다. |
| [bar.rviz](bar.rviz) | 3단원에서 쓴 창의 설정 파일입니다. |
| [row.py](row.py) | 공 열두 개를 나란히 그립니다. **더 해 보기**에서만 씁니다. |

앞 단원의 프로그램을 모두 끝내고, 터미널 네 개를 열어 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요.

## 1. 멈춰 선 막대를 창에 띄우기

시뮬레이터와 제어기로 막대를 0.5rad에 세우고 3단원의 창을 엽니다.

**터미널 4**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml
```

**터미널 1**

```bash
cp tutorials/00-rviz/bar.rviz logs/bar.rviz
```

```bash
rviz2 -d logs/bar.rviz --ros-args -p use_sim_time:=true
```

파란 막대가 왼쪽으로 기운 채 멈춰 있으면 맞습니다. 터미널 4에는 이런 줄이 되풀이됩니다.

```text
[simulator-1] t=28.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

막대는 움직이지 않는데 토크는 0이 아닙니다. 이 토크가 막대를 어느 쪽으로 미는지 창에 그려 봅시다.

## 2. arrow.py에서 화살표의 모양 읽기

창은 막대의 모양과 자리만 듣습니다(4단원). 토크를 그리려면, 토크를 듣고 화살표로 바꿔 보내는 프로그램이 있어야 합니다. 2단원에서 파일에 적어 보낸 도형의 메시지를 이번에는 [arrow.py](arrow.py)가 만듭니다. 프로그램은 바뀌지 않는 것부터 정합니다.

```python
# What stays the same. Sizes and colours start at 0, so they have to be given.
arrow = Marker()
arrow.header.frame_id = "arm"  # measured from arm, so TF turns it like the bar
arrow.type = Marker.ARROW
arrow.scale.x = 0.008  # m, width of the shaft
arrow.scale.y = 0.02  # m, width of the head
arrow.color.r = 1.0  # red and green together are yellow
arrow.color.g = 0.85
arrow.color.a = 1.0  # 1 is solid, 0 cannot be seen
```

`ball.yaml`에 적던 것과 같은 필드입니다. `type`에는 모양의 번호를 적었고(2단원), `Marker.ARROW`는 화살표의 번호에 붙인 이름입니다. 화살표의 길이는 3절에서 두 점으로 정하므로, `scale`에는 화살대(x)와 화살촉(y)의 굵기만 적습니다.

화살표의 자리는 `arm`에서 잽니다. `base`에서 재면 막대가 움직일 때마다 끝점의 자리와 화살표의 방향을 사인과 코사인으로 다시 계산해야 합니다. 막대와 함께 도는 `arm`에서 재면 끝점은 늘 z가 −0.2인 점이고, 막대와 직각인 방향은 늘 x축입니다. 그래서 이 프로그램은 각도를 읽지 않습니다. 화살표를 막대에 맞춰 돌리는 일은 RViz2가 TF를 듣고 합니다.

```mermaid
flowchart TB
    simulator["터미널 4<br />시뮬레이터"] -->|"/joint_states<br />토크"| arrow["터미널 2<br />arrow.py"]
    simulator -->|"/joint_states<br />각도"| publisher["터미널 4<br />robot_state_publisher"]
    arrow -->|"/arrow<br />arm에서 잰 화살표"| rviz["터미널 1<br />RViz2"]
    publisher -->|"/tf<br />arm의 자리와 방향"| rviz
```

## 3. 토크를 화살표의 길이로 바꾸기

화살표의 두 점은 상태가 올 때마다 불리는 콜백이 정합니다.

```python
# When a state arrives: say where the arrow starts and ends, and send it.
def draw(state):
    torque = state.effort[0]  # N·m that the motor really gives
    start = Point(z=-0.2)  # m, the tip of the bar
    end = Point(x=-torque, z=-0.2)  # 1 N·m is 1 m long, a positive one pushes to -x
    arrow.points = [start, end]
    publisher.publish(arrow)
```

`Point(z=-0.2)`는 z만 정한 점이고, 적지 않은 x와 y는 0입니다. 화살표는 첫째 점 `start`에서 둘째 점 `end`로 향합니다. `start`는 막대의 끝이고, `end`는 거기에서 x축을 따라 토크만큼 간 곳입니다. 양수인 토크는 각도가 커지는 쪽, 즉 x가 작아지는 쪽으로 밀기 때문에 `-`를 붙였습니다.

토크에는 길이가 없습니다. 1N·m를 1m의 길이로 막대의 끝에 그리는 것은 이 프로그램이 정한 약속입니다. 지금 토크는 +0.1411N·m이고 막대의 길이는 0.2m입니다. 화살표는 어느 쪽을 가리킬까요? 막대보다 길까요? 4단원 끝에서 적은 예상을 다시 보고 실행하세요.

**터미널 2**

```bash
python3 tutorials/00-rviz/arrow.py
```

터미널 2에는 아무것도 나오지 않고 창도 그대로입니다. 창이 아직 `/arrow`를 듣지 않기 때문입니다. **Add** → **By topic** → `/arrow` 아래의 **Marker** → **OK**로 더하세요.

![RViz2의 창 전체. 왼쪽으로 기운 막대의 끝에서 노란 화살표가 왼쪽 위를 가리킵니다. Displays 칸의 목록 맨 끝에 Marker가 생겼습니다.](img/torque-arrow-window.png)

노란 화살표가 막대의 끝에서 왼쪽 위를 가리킵니다. 길이는 0.1411m로, 막대의 3분의 2쯤입니다. **모터는 막대가 기운 쪽으로 밀고 있습니다. 중력이 막대를 되돌리려는 만큼 모터가 반대로 밀어서, 막대가 가만히 서 있습니다.**

## 4. 목표를 바꿔 화살표 예상하기

막대가 다른 각도에 서 있어도 그럴까요? 목표를 세 번 바꿔 봅니다. 화살표가 가리키는 쪽과 길이를 먼저 적으세요. 목표가 0.9일 때 막대가 어디에 섰는지도 떠올려 보세요(ROS 2 과정 4단원).

| 목표 | 가리키는 쪽 | 길이 |
| --- | --- | --- |
| `-0.5` | | |
| `0.0` | | |
| `0.9` | | |

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

다음 목표부터는 `↑`로 명령을 불러 수만 고칩니다. 막대가 멈출 때마다 화살표를 보고, `0.0`에서는 **Marker**를 펼쳐 **Status → Topic**의 수도 3초쯤 지켜보세요.

![막대의 세 자세. 화살표는 목표 −0.5에서 오른쪽 위를 가리키고, 0.0에서는 없고, 0.9에서는 막대만큼 길게 왼쪽 위를 가리킵니다.](img/torque-arrow-goals.png)

−0.5에서는 오른쪽 위를 가리킵니다. 이번에도 막대가 기운 쪽입니다. 비스듬히 보는 시점이라 더 길어 보이지만 길이는 똑같이 0.1411m입니다.

0.0에서는 화살표가 없는데 수는 계속 커집니다. 늘어진 막대에서는 중력의 토크가 0이라 모터도 밀지 않고, 두 점이 한자리에 있어 그릴 화살표가 없습니다.

0.9에서는 화살표가 막대와 똑같이 0.2m입니다. 0.2N·m는 이 모터가 낼 수 있는 전부입니다. 그래서 막대는 0.9까지 가지 못하고 0.7472rad에 섭니다. 제어기는 더 큰 토크를 부탁하지만, 화살표는 모터가 실제로 낸 `effort`를 나타냅니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 5. 남은 화살표를 지우고 새 그림 띄우기

화살표는 지금의 토크만 보여 줍니다. 이번에는 끝점이 지나간 길과 숫자까지 그리는 프로그램으로 바꿉니다. 터미널 2에서 `Ctrl+C`를 눌러 `arrow.py`를 끝내세요. 지금 목표를 `-0.5`로 바꾸면 화살표도 막대를 따라갈까요? 예상한 뒤 바꾸세요.

막대는 오른쪽으로 갔는데 화살표는 왼쪽 공중에 남아 있습니다. 도형의 자리는 메시지를 받을 때 정해집니다(3단원). 지금까지 화살표가 따라다닌 것은 1초에 50번씩 새로 보냈기 때문입니다.

표시 항목을 지우면 남은 그림도 함께 사라집니다. **Marker**라는 이름을 클릭하고 **Displays** 칸 아래의 **Remove**를 클릭하세요. 화살표가 없어지면 새 프로그램을 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-rviz/drawing.py
```

**Add** → **By topic** → `/drawing` 아래의 **MarkerArray** → **OK**로 더합니다. 노란 화살표가 다시 나오고, 받침대 위에 `t=208 s  torque=-0.1411 Nm`처럼 시뮬레이터의 시간과 토크가 흰 글자로 나오면 맞습니다. RViz2는 그림 칸에 가운뎃점과 한글을 그리지 못하므로 `Nm`로 적었습니다.

목록에 생긴 **MarkerArray**와 그 아래의 **Namespaces**를 펼치면 이름이 세 개 있습니다. `torque`는 화살표, `number`는 글자인데 `way`(길)는 아직 그림에 없습니다. 목표를 `0.5`로 바꾸면 무엇이 나타날까요? 예상한 뒤 바꾸세요.

![RViz2의 목록과 그림 칸. 막대의 끝이 지나간 자리에 휜 주황색 선이 있고, 받침대 위에 시간과 토크가 적혀 있습니다. 목록의 Namespaces 아래에는 way, torque, number가 있습니다.](img/torque-arrow-way.png)

막대의 끝이 지나간 길입니다. 끝점은 관절에서 늘 0.2m 떨어져 있어서 길도 둥글게 휩니다. `torque`의 체크를 꺼 보세요. 화살표만 사라집니다. 다시 켜 두고, 세 도형을 어떻게 나눴는지 프로그램에서 찾아봅시다.

## 6. drawing.py에서 세 곳 읽기

[drawing.py](drawing.py)에서 새로운 곳은 세 군데입니다. 첫째는 도형을 만드는 함수입니다.

```python
# Make one thing to draw. By its name RViz2 tells it from the other things.
def thing(name, shape, frame, red, green, blue):
    marker = Marker()
    marker.ns = name
    marker.type = shape
    marker.header.frame_id = frame
    marker.color.r = red
    marker.color.g = green
    marker.color.b = blue
    marker.color.a = 1.0
    return marker
```

```python
way = thing("way", Marker.LINE_STRIP, "base", 1.0, 0.45, 0.05)  # orange
```

`thing`은 괄호 안의 값을 새 도형에 적어 돌려줍니다. 필드 `ns`가 **도형의 이름**입니다. RViz2는 이름이 같은 도형이 오면 옛것을 새것으로 바꾸고, 이름이 다르면 함께 그립니다(번호 `id`로도 나뉘지만 여기서는 모두 0입니다). 그래서 1초에 50번 보내도 화살표는 하나이고, **Namespaces**에서 이름마다 켜고 끌 수 있습니다. `LINE_STRIP`은 점들을 차례로 잇는 선입니다. 길은 막대가 떠난 뒤에도 그 자리에 있어야 하므로 `base`에서 잽니다.

둘째는 길에 점을 더하는 곳입니다. x와 z는 각도로 구한 끝점의 자리입니다(ROS 2 과정 6단원).

```python
    way.points.append(Point(x=x, z=z))
    if len(way.points) > MOST:
        way.points.pop(0)  # forget the oldest one
```

`append`는 목록의 끝에 점을 하나 더합니다. `if`는 조건이 맞을 때만 아랫줄을 실행합니다. `len`으로 센 점의 수가 `MOST`, 즉 1000을 넘으면 `pop(0)`으로 맨 앞의 점을 뺍니다. 빼지 않으면 메시지가 끝없이 길어집니다. 상태는 1초에 50개 옵니다. 지나간 길은 몇 초 뒤에 사라질까요? 계산한 뒤 목표를 바꾸고 기다려 보세요.

1000 ÷ 50 = 20초쯤입니다. 막대가 멈춰 있어도 같은 자리에 점이 계속 더해져서, 움직일 때 더한 점이 모두 빠집니다.

셋째는 보내는 곳입니다.

```python
    publisher.publish(MarkerArray(markers=[way, arrow, number]))
```

**MarkerArray**는 도형의 목록을 담는 메시지입니다. 세 도형은 같은 상태에서 나왔으므로 한 메시지에 담아 함께 도착하게 합니다. 따로 보내면 창이 일부를 놓쳐서, 화살표는 이미 왼쪽을 가리키는데 숫자는 몇 초 전의 −0.1411일 때가 있습니다.

RViz2의 기본 표시 항목이 그리지 못하는 메시지도, 이런 프로그램이 도형으로 바꿔 보내면 그릴 수 있습니다. 이 저장소의 설계에서 카메라로 찾은 블록을 알리는 메시지가 그렇습니다.

## 7. 중력의 화살표 더하기

3절에서 모터는 중력이 되돌리려는 만큼 민다고 했습니다. 정말 같은지, 중력의 토크도 흰 화살표로 그려 비교하세요. 터미널 2의 프로그램을 끝내고 복사본을 만듭니다.

**터미널 2**

```bash
cp tutorials/00-rviz/drawing.py logs/drawing.py
```

편집기에서 `logs/drawing.py`를 열어 세 곳을 고칩니다.

1. 노란 화살표를 만든 35–37번째 줄을 본떠, 그 아래에 흰 화살표 `pull`을 만듭니다. 도형의 이름은 `"gravity"`이고, 색은 세 수가 모두 `1.0`입니다.
2. `draw`에서 `# as in arrow.py`가 붙은 줄을 본떠, 그 아래에 `pull`의 두 점을 정합니다. 중력의 토크는 버티는 토크와 크기가 같은 0.2943 × sin(각도)이고(MuJoCo 과정 10단원), 화살표는 모터와 반대쪽을 가리켜야 합니다.
3. `draw`의 마지막 줄에 있는 목록에 `pull`을 더합니다.

저장하고 실행합니다. 창의 표시 항목은 그대로 씁니다.

**터미널 2**

```bash
python3 logs/drawing.py
```

목표를 `0.5`로 바꿨을 때 이렇게 보이면 맞습니다.

![막대의 끝에서 노란 화살표는 왼쪽 위를, 비슷한 길이의 흰 화살표는 오른쪽 아래를 가리킵니다.](img/torque-arrow-gravity.png)

이어서 `0.9`로 바꾸면 어느 화살표가 더 길까요? 예상한 뒤 바꾸세요.

<details>
<summary>풀이</summary>

노란 화살표를 만든 세 줄 아래에 더합니다.

```python
pull = thing("gravity", Marker.ARROW, "arm", 1.0, 1.0, 1.0)  # white
pull.scale.x = 0.008  # m, width of the shaft
pull.scale.y = 0.02  # m, width of the head
```

`draw`에는 두 줄을 더하고 마지막 줄을 고칩니다.

```python
    weight = 0.2943 * math.sin(angle)  # N·m, turns the bar back down
    pull.points = [Point(z=-0.2), Point(x=weight, z=-0.2)]
```

```python
    publisher.publish(MarkerArray(markers=[way, arrow, pull, number]))
```

목표가 0.9일 때도 두 화살표의 길이는 같습니다. 막대는 중력의 토크가 모터의 0.2N·m와 같아지는 0.7472rad에서 멈추기 때문입니다. 멈춘 막대에서는 `weight` 대신 `torque`를 적어도 그림이 같으니, `Point` 안에 `weight`를 적었는지 눈으로 확인하세요.

길이를 정확히 비교하려면 **Views** 칸에서 시점이 막대 둘레를 돈 각도 **Yaw**를 `4.712`로, 위에서 내려다보는 각도 **Pitch**를 `0`으로 고쳐 정면에서 봅니다. 두 수의 단위는 rad입니다. **Start view**를 클릭하면 돌아옵니다.

</details>

마쳤으면 터미널 1, 2, 4에서 `Ctrl+C`를 누르세요. **더 해 보기**까지 하려면 그대로 둡니다.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| `points`, `Point` | 도형을 이루는 점의 목록과 그 안의 점 하나(x, y, z). 화살표에는 시작하는 점과 끝나는 점을 적음 | 3절의 화살표 |
| `ARROW`, <code>LINE_<wbr>STRIP</code> | 모양의 번호에 붙인 이름. 앞은 화살표, 뒤는 점들을 차례로 잇는 선 | `type` |
| 도형의 이름(`ns`) | 도형마다 붙이는 이름. 이름과 번호(`id`)가 모두 같은 도형이 오면 새것이 옛것을 대신함 | `way`, `torque` |
| 지나간 길 | 끝점이 있던 자리를 차례로 이은 선 | 주황색 선 |
| `append`, `len`, `pop(0)` | 목록의 끝에 더하기, 든 것의 수 세기, 맨 앞의 것 빼기 | 6절의 길 |
| `if` | 조건이 맞을 때만 아래에 들여 쓴 줄을 실행하는 표시 | 6절의 1000개 |
| **MarkerArray** | 도형의 목록을 담는 메시지. 창에서는 이 목록을 그리는 표시 항목 | `/drawing` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| **By topic**의 목록에 `/arrow`나 `/drawing`이 없습니다. | 터미널 2의 프로그램을 실행하기 전이나 실행하자마자 **Add**를 클릭했습니다. **Cancel**을 클릭하고, 프로그램을 실행한 지 3초쯤 지나면 **Add**부터 다시 하세요. |
| 커다란 연두색 고리가 그림을 가로지릅니다. | **Effort**를 더했습니다. 토크를 고리로 그리는 표시 항목인데, 지금 버전에서는 이 막대의 토크를 반대쪽으로 그립니다. **Remove**로 지우고, 3절에서는 `/arrow` 아래의 **Marker**를, 5절에서는 `/drawing` 아래의 **MarkerArray**를 더하세요. |
| 막대가 0.5rad에 서지 않고 흔들립니다. 하얗게 깜빡이고 격자 한가운데에 흰 공이 있기도 합니다. | 3단원의 `swing.py`가 아직 실행 중입니다. 터미널 3에서 `pkill -INT -f 00-rviz/swing`을 실행하세요. 흰 공이 있으면 터미널 1의 RViz2도 끝내고 다시 실행합니다. 시뮬레이터가 두 개인 동안 시계가 앞뒤로 뛰어, 창이 `tip`의 자리를 지웠기 때문입니다(4단원). |
| 목표를 바꾸려는데 `Node not found`가 나옵니다. | 제어기를 아직 찾지 못했습니다. 같은 명령을 한 번 더 실행하세요. 되풀이되면 터미널 4의 프로그램이 끝났는지 보세요. 끝났으면 다시 실행한 다음, 창의 설정을 저장하고 RViz2도 다시 실행하세요(4단원 5절). RViz2를 그대로 두면 **RobotModel**이 빨간색이 되고 막대 끝의 공이 하얗게 남을 때가 많습니다. 터미널 4에 새 줄이 계속 나오면 제어기만 끝났을 수 있으니 이 표의 다음 줄을 보세요. |
| 막대가 0.5rad에 서지 않고, 터미널 4나 2에 `IndexError: array index out of range`가 나옵니다. | 4단원의 슬라이더나 각도를 보내는 명령이 아직 실행 중입니다. 그 메시지에는 속도와 토크가 없어서 제어기와 터미널 2의 프로그램이 오류로 끝났습니다. 슬라이더나 명령부터 끝내고, 터미널 4, 1, 2의 프로그램을 차례로 다시 실행하세요. |
| 5절에서 화살표 하나가 공중에 계속 떠 있습니다. | **Marker**를 지우지 않았습니다. **Remove**로 지우세요. 흰 글자까지 없으면 `/arrow_array` 아래의 **MarkerArray**를 더한 것입니다. 이 줄도 지우고 `/drawing` 아래의 **MarkerArray**를 더하세요. |
| 7절에서 `t=`의 수가 멈춰 있고 흰 화살표가 없습니다. | 프로그램이 오류로 끝나서 창에 옛 그림이 남았습니다. 터미널 2의 마지막 줄을 아래의 네 줄과 비교하세요. 같은 것이 없으면 `diff tutorials/00-rviz/drawing.py logs/drawing.py`로 고친 줄을 찾아 풀이와 비교하세요. |
| `NameError: name 'pull' is not defined` | 노란 화살표의 줄을 복사하고 맨 앞의 `arrow`를 `pull`로 고치지 않았습니다. |
| `NameError: name 'sin' is not defined. Did you mean: 'bin'?` | `sin`은 `math`에 든 함수입니다. `math.sin(angle)`로 적으세요. |
| `The 'r' field must be of type 'float'` | 색을 `1`로 적었습니다. `1.0`으로 고치세요. |
| `IndentationError`나 `TabError`로 시작하는 줄 | 더하거나 고친 줄의 들여쓰기가 위아래 줄과 다르거나, 빈칸 대신 `Tab`이 들어갔습니다. 그 줄들 앞의 빈칸을 모두 지우고, `draw` 안의 줄에만 `Space`를 네 번씩 누르세요. `draw`에 더한 두 줄 앞에 빈칸이 없을 때는 메시지에 그 아랫줄이 나오는데, 그 줄에는 틀린 곳이 없습니다. |
| `t=`는 커지는데 흰 화살표가 없고, **Namespaces**에 `gravity`도 없습니다. | 목록에 `pull`을 더하지 않았거나, 저장하지 않았거나, 저장소의 `drawing.py`를 실행했습니다. |
| **MarkerArray**가 주황색이고 `gravity/0` 줄에 `Scale of 0 in both x and y`가 나옵니다. | 복사한 두 줄의 `arrow.scale`을 `pull.scale`로 고치지 않았거나 두 줄을 빠뜨렸습니다. 굵기가 0이면 그려지지 않습니다. |
| **MarkerArray**가 주황색이고 `gravity/0` 줄에 `Scale of 0 in one of x/y/z`가 나옵니다. 노란 화살표가 아래쪽을 가리키기도 합니다. | `pull`의 두 점이 오지 않았습니다. `draw`에 두 점을 정하는 줄을 더하지 않았거나, 더한 줄이 `arrow.points`로 시작합니다. 줄을 더하거나 `pull.points`로 고쳐 다시 실행한 뒤 **MarkerArray**의 체크를 껐다 켜세요. 지금 버전의 RViz2는 두 점 없이 온 화살표를 아주 작게 줄여 두고, 두 점이 와도 크기를 되돌리지 않습니다. |
| 노란 화살표가 없어지고 **MarkerArray**가 빨간색이 됩니다. | 흰 화살표의 이름도 `"torque"`로 적었습니다. `"gravity"`로 고치세요. |
| 화살표가 하나만 보이는데 **MarkerArray**는 파란색이고 **Namespaces**에 `gravity`가 있습니다. | 두 화살표가 겹쳐 있습니다. `torque`와 `gravity`의 체크를 번갈아 꺼 보면 드러납니다. `Point(x=weight, z=-0.2)`에는 `weight` 앞에 `-`를 붙이지 않습니다. 겹친 것이 아니면 `pull`의 두 점을 적기 전에 한 번 실행한 것입니다. **MarkerArray**의 체크를 껐다 켜세요. |
| **MarkerArray**가 빨간색이고 커다란 옅은 회색 덩어리가 격자를 덮거나, 흰 화살표가 격자 아래에 누워 있습니다. | 흰 화살표의 프레임을 `"arm"`으로 적지 않았습니다. 철자가 틀리면 빨간색과 회색 덩어리가 나타나고, **Status** 아래의 `gravity/0` 줄에 틀린 이름이 나옵니다. `"base"`로 적으면 누운 화살표가 보입니다. |

## 확인하고 넘어가기

1. 목표를 `0.3`으로 바꾸면 화살표는 어느 쪽을 가리키고 길이는 몇 cm일까요?
2. `drawing.py`의 그림에서 `t=`는 계속 커지는데 막대는 늘어져 있고 화살표가 없습니다. 목표는 0.5입니다. 시뮬레이터와 제어기 가운데 무엇이 끝났을까요? (ROS 2 과정 4단원)
3. `drawing.py`에서 길의 프레임을 `arm`으로 바꾸고 점도 `arm`에서 재어 적으면, 길은 어떻게 보일까요?
4. 기준 프레임을 `arm`으로 바꾸고 목표를 0.5에서 −0.5로 옮깁니다. 창에서 막대와 노란 화살표는 어떻게 움직일까요? (3단원)

<details>
<summary>답</summary>

1. 왼쪽 위를 가리키고 8.7cm입니다. 버티는 토크가 0.2943 × sin(0.3) = 0.0870N·m이기 때문입니다. 터미널 4의 `torque`가 +0.0870이면 맞습니다.
2. 제어기입니다. 명령이 0.5초 동안 오지 않으면 시뮬레이터가 모터를 꺼서 토크가 0이 됩니다. 시뮬레이터가 끝났다면 `t=`가 멈추고 막대와 화살표는 그대로 남습니다.
3. 보이지 않습니다. `arm`에서 재면 끝점은 늘 (0, 0, −0.2)라서 모든 점이 한자리에 모입니다.
4. 막대는 곧게 서 있고, 노란 화살표만 왼쪽에서 오른쪽으로 뒤집힙니다. 받침대와 격자가 기우는 쪽도 바뀝니다.

</details>

이제 내 프로그램이 아는 것을 화살표와 선과 글자로 창에 그릴 수 있습니다. 지금까지 창은 들은 것을 보여 주기만 했습니다. 막대를 마우스로 클릭하면 막대가 움직일까요? 예상을 적어 두세요. [다음 단원](06-click.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다. 7절의 프로그램과 창이 모두 실행 중이어야 합니다.

**점의 간격으로 속도 보기** · `logs/drawing.py`의 `LINE_STRIP`을 `SPHERE_LIST`로 고쳐 저장하고, 터미널 2의 프로그램을 끝냈다가 다시 실행합니다. 이제 선 대신 점마다 작은 공이 그려집니다. 목표를 바꾸면 공은 길의 어디에서 멀리 떨어져 있을까요?

가운데쯤입니다. 공은 0.02초에 하나씩 생기므로 끝점이 빠를수록 멀리 떨어집니다. 양쪽 끝에서는 공이 겹칩니다.

**프로그램 없이 길 그리기** · 끝점의 길은 RViz2도 그릴 수 있습니다. 터미널 2의 프로그램을 끝내고 **MarkerArray**를 **Remove**로 지웁니다. **RobotModel**, **Links**, **tip**을 차례로 펼치고 **Show Trail**의 체크를 켠 뒤 목표를 바꾸세요. 청록색 띠가 생깁니다. 띠가 각진 것은 `/tf`가 1초에 17번쯤만 오기 때문입니다. `drawing.py`가 듣는 상태는 50번 옵니다. 토크나 중력처럼 TF에 없는 것은 프로그램이 그려야 합니다. 다 봤으면 체크를 끄고 **RobotModel**을 접습니다.

**공 열두 개를 따로 보내기** · [row.py](row.py)는 공 열두 개를 메시지 하나에 하나씩, 잇달아 `/row`로 보냅니다. 창에는 몇 개가 보일까요? 터미널 2의 프로그램이 끝나 있을 때 실행하세요.

**터미널 2**

```bash
python3 tutorials/00-rviz/row.py
```

`waiting until RViz2 listens to /row`가 나오면 **Add** → **By topic** → `/row` 아래의 **MarkerArray** → **OK**로 더합니다. 터미널 2에는 `sent 12 balls`가 나오는데 공은 대여섯 개뿐입니다. 표시 항목이 메시지를 받는 대기열에는 다섯 개까지만 들어가서(**Topic** 아래의 **Depth**), 한꺼번에 몰려온 나머지는 말없이 버려졌습니다. 2단원에서 본 열 개짜리는 프레임을 모르는 메시지가 기다리는 다른 대기열입니다.

`row.py`를 `logs/row.py`로 복사해 `TOGETHER`를 `True`로 고치세요. **MarkerArray**의 체크를 껐다 켜 그림을 지우고 복사본을 실행하면 공 열두 개가 모두 나옵니다. 이번에는 메시지가 하나이기 때문입니다. 다 봤으면 터미널 1과 4의 프로그램을 끝내세요.

**다른 모양 그리기** · 상자는 `Marker.CUBE`, 원기둥은 `Marker.CYLINDER`입니다. 그릴 수 있는 모양과 모양마다 다른 `scale`의 뜻은 공식 문서의 [Object types](https://docs.ros.org/en/lyrical/Developer-Tools/Visualization/RViz/Marker-Display-types/Marker-Display-types.html#object-types)에 있습니다. 글자를 그릴 때는 `scale.z`만 쓴다고 나오지만, 지금 버전에서는 빈칸의 폭인 `scale.x`도 적어야 합니다. 빠뜨리면 빈칸 하나가 60cm쯤 되어 글자가 창 밖으로 밀려납니다.
