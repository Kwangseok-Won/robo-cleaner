# 8 · 사진의 막대와 그린 막대가 다르면 어느 쪽이 지금일까요?

[입문 과정 목차](README.md) · [앞 단원 · 목표 막대](07-goal-bar.md) · [다음 단원 · 카메라의 자리](09-camera-place.md) · [용어 사전](../00-mujoco/words.md)

지금까지 창에서 본 막대는 모두 숫자를 듣고 그린 그림이었습니다. 이번에는 막대를 찍은 사진도 창에 띄웁니다. 사진 속 막대는 왼쪽을, 그린 막대는 오른쪽을 가리킨다면 어느 쪽을 믿어야 할까요? 그림보다는 사진이 믿음직해 보입니다.

이 단원에서는 그런 창을 일부러 만들어 어느 쪽이 지금인지 가려내고, 한쪽만 멈춘 까닭을 찾아 고칩니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [desk.xml](desk.xml) | 막대와 책상, 블록 두 개, 카메라 두 대가 있는 Scene입니다. |
| [camera.py](camera.py) | 책상의 사진을 1초에 열 장씩 찍어 보냅니다. |
| [bar.rviz](bar.rviz) | 3단원부터 쓴, 막대를 보여 주는 창의 설정 파일입니다. |

앞 단원의 프로그램을 모두 끝내고, 터미널 네 개를 열어 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요.

## 1. 책상의 카메라로 막대 보기

사진을 찍으려면 Scene에 카메라가 있어야 합니다. [desk.xml](desk.xml)은 셋째 줄의 `<include .../>`로 막대의 파일을 그 자리에 넣고, 책상과 블록 두 개, 카메라 두 대를 더한 파일입니다. 카메라는 이렇게 적습니다.

```xml
    <camera name="front" pos="0 -0.6 0.6" euler="0.7854 0 0" fovy="53.13"/>
    <camera name="top" pos="0 0 0.8" fovy="53.13"/>
```

`name`은 이름, `pos`는 위치(m)입니다. MuJoCo의 카메라는 자기 프레임의 −z 쪽을 봅니다. 돌리지 않은 `top`은 0.8m 높이에서 곧장 아래를 보고, `euler`에 적은 대로 x축을 중심으로 45도(0.7854rad) 돌린 `front`는 막대의 앞쪽 위에서 비스듬히 내려다봅니다. `fovy`는 9단원에서 씁니다.

늘어진 막대는 두 카메라에서 각각 어떤 모양으로 보일까요? 예상한 뒤 뷰어를 여세요.

**터미널 2**

```bash
python3 -m mujoco.viewer --mjcf=tutorials/00-rviz/desk.xml
```

1. 뷰어를 클릭하고 `Shift+Tab`을 눌러 오른쪽 메뉴를 접습니다.
2. `]`를 누르면(MuJoCo 과정 4단원) 카메라 `front`로 봅니다. 막대는 그대로 길쭉하고, 받침대가 화면의 위쪽 끝 가까이 올라갑니다.
3. `]`를 한 번 더 누르면 `top`입니다. 막대는 윗면만 보여서, 회색 받침대 아래쪽에 작은 파란 네모로 나타납니다.

다 봤으면 창을 닫으세요.

## 2. 사진을 숫자로 바꾸는 곳 읽기

사진도 토픽으로 보내려면 숫자로 바꿔야 합니다. 사진은 작은 칸으로 나뉘어 있고, 칸 하나를 **픽셀**(pixel)이라고 합니다. 픽셀마다 빨강, 초록, 파랑의 세기를 1단원에서 고친 공의 색처럼 0부터 255까지의 수로 적습니다.

![왼쪽은 책상을 찍은 사진, 오른쪽은 파란 블록 둘레를 크게 본 것. 색이 다른 네모난 칸이 보이고, 블록의 한 칸은 빨강 39, 초록 90, 파랑 219입니다.](img/picture-pixels.png)

이 사진은 세로 240줄, 가로 320칸입니다. 한 장에 수가 몇 개 들어갈까요? 적어 두었다가 3절에서 확인하세요.

[camera.py](camera.py)에서 사진을 만드는 함수는 두 개입니다.

```python
# When a state arrives: turn the bar of the copy to the same angle.
def follow(state):
    data.joint("pivot").qpos[0] = state.position[0]
    image.header.stamp = state.header.stamp


# Every 0.1 s: take a photograph and send it.
def photograph():
    mujoco.mj_forward(model, data)
    renderer.update_scene(data, CAMERA)
    picture = renderer.render()  # 240 rows, 320 columns, 3 numbers for each pixel
    image.data = array.array("B", picture.tobytes())  # all of them, one after the other
    publisher.publish(image)
    info_publisher.publish(info)
```

타이머가 0.1초마다 `photograph`를 부릅니다. `renderer`는 뷰어 없이 Scene을 그리는 `mujoco.Renderer`입니다. `update_scene`으로 어느 카메라에서 볼지 정하면 `render`가 사진을 숫자로 돌려줍니다. 그 숫자를 한 줄로 늘어놓고, 0부터 255까지의 수를 담는 배열(`array.array("B", …)`)로 바꿔 메시지에 넣습니다. `info`는 9단원에서 씁니다.

막대는 시뮬레이터 안에 있는데, 다른 프로그램인 `camera.py`가 어떻게 찍을까요? 이 프로그램은 카메라를 흉내 냅니다. `desk.xml`을 따로 불러와, 그 안의 막대를 들은 각도로 돌려 놓고(`follow`) 찍습니다. 각도를 잰 시각도 사진에 옮겨 적습니다(7단원). 실제 카메라는 각도를 듣지 않아도 눈앞의 막대를 찍습니다. 대신 렌즈 때문에 곧은 선이 휘거나, 사진이 흐리거나 늦게 오기도 합니다.

## 3. 사진을 창에 띄우기

먼저 막대를 세웁니다.

**터미널 4**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml
```

`angle=+0.5000 rad`가 되풀이되면 카메라를 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-rviz/camera.py
```

`camera ready`가 나오면 사진 한 장을 받아 보세요. `--no-arr`은 배열의 내용 대신 길이만 보여 달라는 뜻입니다.

**터미널 3**

```bash
ros2 topic echo /camera/front/image_raw sensor_msgs/msg/Image --once --no-arr
```

```text
header:
  stamp:
    sec: 8
    nanosec: 420000000
  frame_id: camera_front
height: 240
width: 320
encoding: rgb8
is_bigendian: 0
step: 960
data: '<sequence type: uint8, length: 230400>'
---
```

`length`는 240 × 320 × 3 = 230400입니다. 적어 둔 수와 같으면 맞습니다. `rgb8`은 빨강, 초록, 파랑의 차례로 적었다는 뜻이고, `frame_id`는 9단원에서 씁니다. `step`은 사진 한 줄에 든 수의 개수(320 × 3)로, 시뮬레이션의 스텝과는 관계가 없습니다. `is_bigendian`은 읽지 않아도 됩니다. 창을 여세요.

**터미널 1**

```bash
cp tutorials/00-rviz/bar.rviz logs/bar.rviz
```

```bash
rviz2 -d logs/bar.rviz --ros-args -p use_sim_time:=true
```

파란 막대가 왼쪽으로 기울어 서 있으면 사진을 더하세요.

1. **Add**를 클릭하고, 작은 창에서 **By topic**을 클릭합니다.
2. 이름에 `/`가 여러 개인 토픽은 `/`마다 한 줄씩 나뉘어 있습니다. `/camera`, `/front` 아래에서 `/image_raw`를 찾아 앞의 작은 삼각형을 클릭합니다.
3. **Image**를 클릭합니다. 맨 위의 **Camera**는 카메라의 자리까지 알아야 그리는 표시 항목이라 9단원에서 씁니다.
4. **OK**를 클릭합니다.

![작은 창. 1번은 By topic, 2번은 /image_raw 앞의 작은 삼각형, 3번은 그 아래 맨 끝의 Image, 4번은 OK입니다.](img/picture-add.png)

**Displays** 칸 아래에 **Image** 칸이 생기고 사진이 나옵니다. 사진 속 막대와 그린 막대가 모두 왼쪽을 가리키면 맞습니다. 책상과 블록은 사진에만 있습니다. 그 자리를 RViz2에 알려 준 프로그램이 없기 때문입니다. 두 막대의 각도는 같은 곳에서 나오지만 창까지 오는 길은 다릅니다.

```mermaid
flowchart TB
    simulator["터미널 4<br />시뮬레이터"] -->|"/joint_states<br />각도"| publisher["터미널 4<br />robot_state_<br />publisher"]
    simulator -->|"/joint_states<br />각도"| camera["터미널 2<br />camera.py"]
    publisher -->|"/tf<br />막대의 자리"| drawn["터미널 1<br />RobotModel<br />그린 막대"]
    camera -->|"/camera/front/<br />image_raw<br />사진"| photo["터미널 1<br />Image<br />사진 속 막대"]
```

## 4. 두 막대를 서로 다른 쪽에 세우기

`camera.py`의 위쪽에는 사진을 어떻게 전할지 정하는 줄이 있습니다.

```python
SEND_AGAIN = True  # True: a lost photograph is sent again. False: each is sent once.
```

`True`는 '그렇다', `False`는 '아니다'입니다. 지금은 도중에 잃어버린 사진을 다시 보냅니다. 1초에 열 장이나 보내니 한 번씩만 보내도 될까요? 터미널 2에서 `Ctrl+C`로 `camera.py`를 끝내고 복사본을 만드세요. 마지막 사진은 창에 남습니다.

**터미널 2**

```bash
cp tutorials/00-rviz/camera.py logs/camera.py
```

편집기에서 `logs/camera.py`를 열고, 11번째 줄의 `=` 뒤에 있는 `True`를 `False`로 고쳐 저장한 뒤 실행합니다.

**터미널 2**

```bash
python3 logs/camera.py
```

`camera ready` 아래에 `[WARN]`으로 시작하는 긴 줄이 하나 나옵니다. 5절에서 읽으니 그대로 두세요. 막대를 반대쪽으로 보내면 사진 속 막대도 따라갈까요? 예상한 뒤 실행하세요.

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

![RViz2의 창 전체. 그린 막대는 오른쪽 아래를, 왼쪽 아래 Image 칸의 사진 속 막대는 왼쪽 아래를 가리킵니다.](img/picture-two-bars.png)

그린 막대만 오른쪽으로 갔습니다. 카메라는 실행 중이고 **Displays** 칸에는 주황도 빨강도 없습니다. 어느 쪽이 지금의 막대일까요? 7단원 끝에서 적은 예상을 다시 보고, 시뮬레이터가 아는 각도를 터미널 4에서 읽으세요.

```text
[simulator-1] t=56.6 s  angle=-0.5000 rad  torque=-0.1411 N·m
```

음수이니 오른쪽입니다. **이번에는 그린 막대가 지금의 막대입니다. 사진은 마지막으로 받은 한 장이 남은 것입니다.** 창은 사진도 그림도 마지막으로 들은 것을 보여 줄 뿐이라서, 반대로 그린 막대가 옛것일 때도 있습니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 5. 사진이 멈춘 까닭 찾기

카메라는 실행 중인데 왜 새 사진이 오지 않을까요? 2단원의 **안 보일 때 보는 순서**는 옛것이 보일 때도 통합니다. **Image**와 그 아래의 **Status**를 펼치고 차례로 보세요.

- **1번, 줄** · **Image**는 파랗고 체크가 켜져 있습니다.
- **2번, 수** · **Status → Topic**이 `59 messages received`처럼 한 수에 멈춰 있습니다.

수가 멈췄으니 4번으로 가서 메시지가 오는 길을 살핍니다. 말하는 쪽과 듣는 쪽은 몇일까요?

**터미널 3**

```bash
ros2 topic info /camera/front/image_raw
```

```text
Type: sensor_msgs/msg/Image
Publisher count: 1
Subscription count: 1
```

말하는 쪽도 듣는 쪽도 있으니 터미널 1의 마지막 줄을 읽습니다.

```text
[WARN] [1798048038.684831856] [rviz]: New publisher discovered on topic '/camera/front/image_raw', offering incompatible QoS. No messages will be sent to it. Last incompatible policy: RELIABILITY_QOS_POLICY
```

새로 나타난 말하는 쪽과 QoS가 맞지 않아(incompatible) 메시지가 하나도 오지 않는다는 뜻입니다. QoS는 메시지를 어떻게 전할지 정하는 설정이고(ROS 2 과정 7단원), 맞지 않는 항목은 맨 끝의 `RELIABILITY`입니다. 터미널 2의 긴 줄도 같은 말을 합니다. 지금 버전에서는 이럴 때도 **Status**가 **Ok**로 남습니다.

앞의 명령에 `-v`를 더하면 양쪽이 정한 QoS가 서른 줄 넘게 나옵니다. `|`는 앞 명령의 출력을 뒤 명령에 넘기고, `grep`은 그 가운데 `-e` 뒤에 적은 말이 든 줄만 남깁니다.

**터미널 3**

```bash
ros2 topic info -v /camera/front/image_raw | grep -e "Node name:" -e Reliability
```

```text
Node name: camera
  Reliability: BEST_EFFORT
Node name: rviz
  Reliability: RELIABLE
```

`rviz`는 창입니다. **reliable**은 잃어버린 메시지를 다시 보내는 약속이고, **best effort**는 한 번만 보내는 약속입니다. 우편으로 치면 전하지 못했을 때 다시 찾아오는 등기와, 한 번 넣고 가는 일반 우편입니다. `False`로 고친 카메라는 한 번만 보내겠다고 약속했는데, 창은 기본값대로 다시 보내 달라고 요구합니다. **듣는 쪽은 말하는 쪽이 약속한 것보다 많이 요구할 수 없습니다.** 이렇게 어긋나면 ROS 2는 양쪽을 잇지 않습니다.

## 6. 창의 요구를 낮추기

카메라의 약속을 높이거나 창의 요구를 낮추면 됩니다. 남이 만든 카메라 프로그램은 고치기 어려우니 이번에는 창을 고칩니다.

1. **Status**보다 아래에 있는 **Topic**을 펼칩니다.
2. **Reliability Policy** 오른쪽의 `Reliable`을 클릭합니다. 칸이 열리고 오른쪽 끝에 작은 화살표가 생깁니다.
3. 화살표를 클릭합니다.
4. 목록에서 **Best Effort**를 클릭합니다.

![Displays 칸과 그 아래의 Image 칸. 1번은 아래쪽 Topic 앞의 작은 삼각형, 2번은 Reliable, 3번은 그 줄 오른쪽 끝의 화살표, 4번은 열린 목록의 Best Effort입니다.](img/picture-policy.png)

사진 속 막대가 오른쪽으로 가고 **Status → Topic**의 수가 0부터 다시 커지면 맞습니다. 단추 **Add** 위의 영어 설명은 **Reliable**이면 받을 때까지 보낸다고 하지만, 정확히는 대기열에 남아 있는 동안만 다시 보냅니다. 이 카메라에서는 다음 사진이 들어올 때까지입니다.

어느 설정이 맞을까요? 사진을 이어서 보낼 때는 한 장을 잃어도 0.1초 뒤에 다음 장이 오고, 잃은 장은 다시 보내도 늦습니다. 그래서 ROS 2가 센서용으로 미리 정해 둔 설정은 best effort입니다([공식 문서](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.html#qos-profiles)의 Sensor data). 반대로 이 저장소의 로봇팔 설계처럼 부탁받을 때만 한 장 찍는다면, 대신할 다음 장이 없으니 reliable이어야 합니다. 실제로는 reliable로 보내는 카메라도 많으니, 짐작하지 말고 5절의 명령으로 확인하세요.

## 7. 새 사진이 오는 짝 예상하기

카메라의 약속과 창의 요구가 두 가지씩이니 짝은 네 가지입니다. 새 사진이 오는 짝은 어느 것일까요? 표를 종이에 옮겨 채우세요.

| 카메라 | 창이 **Reliable** | 창이 **Best Effort** |
| --- | --- | --- |
| `SEND_AGAIN = True` | | |
| `SEND_AGAIN = False` | | |

세 가지는 해 보았으니 나머지 하나를 만들어 확인하세요. 막대를 왼쪽으로 보내 보면 새 사진이 오는지 알 수 있고, 양쪽의 설정은 5절의 명령으로 봅니다.

<details>
<summary>풀이</summary>

새 사진이 오지 않는 것은 4절의 짝(`False`, **Reliable**)뿐입니다. 해 보지 않은 것은 그 반대입니다. 창은 그대로 두고, 터미널 2에서 `Ctrl+C`를 누른 뒤 저장소의 `camera.py`를 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-rviz/camera.py
```

**터미널 3**

```bash
ros2 param set /controller goal 0.5
```

사진 속 막대도 왼쪽으로 갑니다. 일반 우편이면 된다는 사람은 등기도 받습니다. 5절의 명령에는 이렇게 나옵니다.

```text
Node name: camera
  Reliability: RELIABLE
Node name: rviz
  Reliability: BEST_EFFORT
```

</details>

마쳤으면 터미널 1, 2, 4에서 `Ctrl+C`를 누르세요. **더 해 보기**까지 하려면 그대로 둡니다.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 카메라(`<camera>`), `<include>` | 사진을 찍을 자리와 방향을 Scene에 적는 태그, 다른 파일의 내용을 그 자리에 넣는 태그 | `desk.xml` |
| 픽셀(pixel) | 사진을 이루는 칸 하나. 빨강, 초록, 파랑의 세기를 수 세 개로 적음 | 240 × 320칸 |
| <code>mujoco.<wbr>Renderer</code> | 뷰어를 열지 않고 Scene을 사진으로 그리는 것 | <code>photo<wbr>graph</code> |
| 사진(**Image**) | 픽셀마다 적은 수를 담은 메시지. 창에서는 이 메시지를 보여 주는 표시 항목 | **Image** 칸 |
| `--no-arr` | 배열의 내용 대신 길이만 보여 달라고 적는 것 | 230400 |
| **reliable**, **best effort** | 잃어버린 메시지를 다시 보내는 약속, 한 번만 보내는 약속. 듣는 쪽은 같은 말로 요구함 | **Reliability Policy** |
| <code>ros2 topic <wbr>info -v</code> | 토픽의 양쪽이 정한 QoS까지 보여 주는 명령. `--verbose`로 적기도 함 | 5절 |
| `\|`, `grep` | 앞 명령의 출력을 뒤 명령에 넘기는 표시, 적은 말이 든 줄만 남기는 명령 | 5절 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| **Image** 칸 대신 텅 빈 **Camera** 칸이 생겼습니다. | **Image** 위에 있는 **Camera**를 골랐습니다. 카메라의 자리를 몰라 사진도 보여 주지 않는데, 줄은 모두 파랗습니다. 이름 **Camera**를 클릭하고 **Displays** 칸 아래의 **Remove**로 지운 뒤 **Image**를 더하세요. |
| **By topic**의 목록에 `/camera`가 없습니다. | `camera.py`를 실행하기 전이나 실행하자마자 **Add**를 클릭했습니다. **Cancel**을 클릭하고, `camera ready`가 나온 지 3초쯤 지나면 **Add**부터 다시 하세요. |
| **Image**가 빨간색이고 **Image** 칸에는 `No Image`라고 나옵니다. | **By display type**에서 더해서, 들을 토픽이 정해지지 않았습니다. **Remove**로 지우고 **By topic**에서 다시 더하세요. |
| 4절에서 `[WARN]` 줄이 나오지 않고, 사진 속 막대도 오른쪽으로 갑니다. | 고친 파일을 저장하지 않았거나, `"False"`처럼 따옴표로 감쌌거나, 저장소의 `camera.py`를 고치거나 실행했습니다. 저장소의 파일을 고쳤다면 되돌려 저장하세요. 터미널 2의 프로그램을 끝내기 전에 목표를 `0.5`로 바꿔 두 막대를 왼쪽으로 되돌립니다. 그다음 그 프로그램을 끝내고, `logs/camera.py`를 바르게 고쳐 저장한 뒤 실행하세요. `[WARN]` 줄이 나오면 목표를 다시 `-0.5`로 바꿉니다. 이번에는 그린 막대만 오른쪽으로 갑니다. |
| 4절에서 `[WARN]` 줄이 나왔는데도 사진 속 막대가 오른쪽으로 갑니다. | 저장소의 `camera.py`가 다른 터미널에서 아직 실행 중이고, 창은 그 사진을 받습니다. `Publisher count`가 2입니다. 목표를 `0.5`로 바꿔 두 막대가 모두 왼쪽으로 돌아오면, 그 터미널에서 `Ctrl+C`를 누르고 목표를 다시 `-0.5`로 바꾸세요. |
| `NameError: name 'false' is not defined. Did you mean: 'False'?` | `False`의 첫 글자는 대문자로 적습니다. |
| `can't open file`, `ParseXML: Error opening file` | 다른 폴더에서 실행했습니다. 저장소 루트로 이동하세요. |
| 5절에서 `Unknown topic`이 나옵니다. | 토픽의 이름이 다르거나 카메라를 아직 찾지 못했습니다. 이름을 확인하고 3초 뒤에 한 번 더 실행하세요. |
| 5절의 `grep` 명령이 아무것도 보여 주지 않습니다. | `-v`가 빠졌거나, `-e` 뒤에 적은 말의 대문자와 소문자가 다릅니다. 명령을 그대로 복사하세요. |
| **Image** 칸에 `No Image`라고 나오는데 **Image**는 파란색입니다. | 사진이 오지 않는 동안 체크를 껐다 켰거나 **Image**를 새로 더해서, 보여 줄 옛 사진도 없습니다. 6절대로 고치면 새 사진이 나옵니다. |
| **Image** 칸이 사라졌습니다. | 칸의 오른쪽 위에 있는 빨간 단추를 클릭했습니다. **Displays** 칸에서 **Image**의 체크를 다시 켜세요. |

## 확인하고 넘어가기

1. 4절에서 사진이 멈춰 있을 때 터미널 3에서 `ros2 topic hz /camera/front/image_raw`를 실행했다면 숫자가 나왔을까요?
2. 목표를 바꾸자 이번에는 사진 속 막대만 움직이고 그린 막대는 그대로입니다. 터미널 4의 각도는 새 목표와 같습니다. 3절의 그림에서 어디가 끊겼을까요? (ROS 2 과정 7단원)
3. 6절을 마친 창에서 기준 프레임을 `tip`으로 바꾸면 그린 막대와 사진 속 막대는 각각 어떻게 될까요? (3단원)
4. 시뮬레이터만 끝내면 **Status → Topic**의 수는 계속 커질까요? 사진만 보고 시뮬레이터가 끝난 것을 알 수 있을까요?
5. `camera.py`에서 `WIDTH`를 640으로, `HEIGHT`를 480으로 고치면 사진 한 장에 수가 몇 개 들어갈까요?

<details>
<summary>답</summary>

1. 나옵니다. 1초에 10개쯤입니다. 이 명령은 말하는 쪽의 약속에 맞춰 듣습니다. 카메라가 보내고 있다는 것은 알 수 있지만, 창이 받는지는 알 수 없습니다.
2. `/tf`입니다. 사진 속 막대가 새 목표로 움직였으니 시뮬레이터와 `camera.py`는 실행 중이고, 막대의 자리를 알리는 `robot_state_publisher`가 끝났습니다. `ros2 topic info /tf`에서 `Publisher count`가 0이면 맞습니다. 이때는 사진이 지금이고 그린 막대가 옛것인데, 이번에도 창에는 주황도 빨강도 없습니다.
3. 그린 막대만 곧게 서고 사진은 그대로입니다. **Image**는 받은 픽셀을 보여 줄 뿐 자리를 재지 않습니다.
4. 수는 계속 커집니다. `camera.py`가 마지막으로 들은 각도로 똑같은 사진을 계속 찍어 보내기 때문에, 사진만 보고는 알 수 없습니다. 메시지에 적힌 `stamp`가 멈춘 것을 보면 압니다. 실제 카메라는 각도를 듣지 않으므로, 이럴 때도 지금의 막대를 찍습니다.
5. 480 × 640 × 3 = 921600개로 네 배입니다.

</details>

이제 카메라 사진을 창에 띄우고, 메시지를 전하는 약속이 어긋난 것을 찾아 고칠 수 있습니다. 창은 이 사진을 찍은 카메라가 어디에 있는지 아직 모릅니다. MuJoCo의 카메라는 자기 프레임의 −z 쪽을 봅니다. 그런데 ROS 2에서 사진에 적는 카메라의 프레임은 +z가 보는 쪽입니다. `desk.xml`의 숫자를 그대로 알려 주면 창의 카메라는 어디를 볼까요? 예상을 적어 두세요. [다음 단원](09-camera-place.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다. 7절의 프로그램과 창이 모두 실행 중이어야 합니다.

**사진만 크게 보기** · RViz2 없이 사진만 보여 주는 프로그램도 있습니다.

**터미널 3**

```bash
ros2 run rqt_image_view rqt_image_view
```

작은 창이 열리면 둥근 화살표 두 개가 그려진 단추를 클릭해 토픽을 다시 찾고, 그 왼쪽의 빈칸을 클릭해 `/camera/front/image_raw`를 고르세요. 창을 크게 키우면 막대와 블록의 테두리에서 네모난 픽셀이 보입니다. 이 프로그램은 best effort로 듣기 때문에 카메라가 어느 쪽을 약속하든 사진이 나옵니다. RViz2의 사진은 멈췄는데 여기서는 움직인다면 RViz2의 요구부터 살펴보세요. 다 봤으면 터미널 3에서 `Ctrl+C`를 누릅니다. 이때 나오는 `SEVERE WARNING`은 고장이 아닙니다.

**색의 차례를 다르게 적기** · `logs/camera.py`의 30번째 줄에서 `rgb8`을 `bgr8`로 고쳐 저장합니다. 보내는 수는 그대로인데 파랑, 초록, 빨강의 차례라고 적은 것입니다. 책상과 두 블록은 무슨 색이 될까요? 예상한 뒤 터미널 2의 프로그램을 끝내고 실행하세요.

**터미널 2**

```bash
python3 logs/camera.py
```

책상은 하늘색, 빨간 블록은 파란색, 파란 블록은 주황색입니다. RViz2가 빨강의 수를 파랑으로, 파랑의 수를 빨강으로 읽었는데 오류는 나오지 않습니다. 사진의 색이 뒤바뀌어 보이면 `encoding`부터 보세요.

**위에서 찍은 사진 보기** · 30번째 줄을 `rgb8`로 되돌리고, 10번째 줄의 `"front"`를 `"top"`으로 고쳐 저장합니다. 터미널 2의 프로그램을 끝내고 다시 실행해도 창에는 `front`가 찍은 마지막 사진이 남아 있습니다. 카메라의 이름이 토픽에도 들어가서, 사진이 이제 `/camera/top/image_raw`로 가기 때문입니다. 6절에서 펼친 **Topic** 오른쪽의 `/camera/front/image_raw`를 클릭하고, 줄 끝에 생긴 화살표로 목록을 열어 `/camera/top/image_raw`를 고르세요. 위에서 내려다본 책상이 나오고, 막대는 받침대에서 왼쪽으로 뻗은 짧은 파란 띠로 보입니다.

**약속을 프로그램에 적기** · `SEND_AGAIN`은 `camera.py`에서 이렇게 쓰입니다.

```python
promise = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
if not SEND_AGAIN:
    promise.reliability = ReliabilityPolicy.BEST_EFFORT
publisher = node.create_publisher(Image, f"camera/{CAMERA}/image_raw", promise)
```

지금까지 `create_publisher`의 맨 끝에는 대기열의 길이만 적었고, 그러면 reliable이 됩니다. 여기서는 길이(`depth`)와 약속을 함께 적은 QoS를 넣었습니다. `if not`은 `SEND_AGAIN`이 `False`일 때만 아랫줄을 실행합니다. 듣는 프로그램에서는 `create_subscription`의 맨 끝에 똑같이 적습니다. 어떤 짝이 이어지는지는 공식 문서의 [QoS compatibilities](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/topics/About-Quality-of-Service-Settings.html#qos-compatibilities)에 표로 나와 있습니다.

다 봤으면 터미널 1, 2, 4에서 `Ctrl+C`를 누르세요.
