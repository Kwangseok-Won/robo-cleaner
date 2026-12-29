# 7 · 버티는 토크를 끄면 목표 막대도 함께 내려앉을까요?

[입문 과정 목차](README.md) · [앞 단원 · 클릭한 자리](06-click.md) · [다음 단원 · 카메라 사진](08-picture.md) · [용어 사전](../00-mujoco/words.md)

6단원에서는 창을 클릭해 막대를 보냈지만, 목표 각도는 터미널의 숫자로만 나왔습니다. 이번에는 목표 각도에 흐린 막대를 하나 더 그려 둡니다. 제어기의 버티는 토크를 끄면 막대는 목표보다 아래로 내려앉습니다. 흐린 막대도 함께 내려앉을까요?

마지막에는 막대와 흐린 막대, 5단원의 토크 화살표를 함께 그리는 내 창을 명령 하나로 엽니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [goal.launch.yaml](goal.launch.yaml) | 창과 프로그램을 한꺼번에 실행하는 launch 파일입니다. |
| [goal.rviz](goal.rviz) | 두 막대와 판을 그리는 창의 설정 파일입니다. |
| [goal.py](goal.py), [drawing.py](drawing.py) | 6단원과 5단원의 프로그램입니다. |

6단원의 프로그램이 하나라도 남아 있으면 그림이 섞입니다. 네 터미널에서 모두 끝내세요. 이 단원에서는 터미널 1과 3만 씁니다. 새로 열었다면 두 터미널에서 `source tutorials/00-ros2/ros.sh`를 실행하세요.

## 1. 명령 하나로 실행하고 흐린 막대 찾기

6단원에서는 막대, 창, `goal.py`를 터미널 세 개에서 따로 시작했습니다. launch 파일에 적어 두면 명령 하나로 시작합니다(ROS 2 과정 7단원). 막대와 창이 함께 시작하므로, 4단원에서처럼 창을 따로 다시 실행할 일도 없습니다.

처음에는 목표도 막대도 0.5rad입니다. 목표 각도에 그린 흐린 막대는 창의 어디에 보일까요?

**터미널 1**

```bash
ros2 launch tutorials/00-rviz/goal.launch.yaml
```

실행 기록에 관한 두 줄 다음에 프로그램의 목록이 나옵니다.

```text
[INFO] [rviz2-1]: process started with pid [137]
[INFO] [simulator-2]: process started with pid [138]
[INFO] [controller-3]: process started with pid [139]
[INFO] [robot_state_publisher-4]: process started with pid [140]
[INFO] [goal-5]: process started with pid [141]
[INFO] [robot_state_publisher-6]: process started with pid [142]
[INFO] [static_transform_publisher-7]: process started with pid [143]
```

모두 일곱 개입니다. 앞의 다섯 개는 6단원에서 썼고, 뒤의 두 개는 흐린 막대를 위한 것입니다. `[simulator-2]`로 시작하는 줄에 `angle=+0.5000 rad`가 되풀이되면 창을 보세요.

파란 막대와 판은 있는데 흐린 막대는 보이지 않습니다. **Displays** 칸에는 **Bar**와 **Goal bar**가 있습니다. 4단원의 **RobotModel**을 두 번 더하고 새 이름을 붙인 것입니다. **Bar**의 체크를 꺼 보세요.

![Bar의 체크를 끄기 전과 끈 뒤의 그림 칸. 파란 막대가 있던 자리에 흐린 막대와 흐린 받침대가 보입니다.](img/goal-bar-only.png)

같은 자리에 흐린 막대가 있습니다. 목표와 막대의 각도가 같아서 두 막대가 겹쳐 있었습니다. 목표 각도에 그린 이 흐린 막대를 **목표 막대**라고 부릅니다. 시뮬레이터가 움직이는 막대는 하나뿐이고, 목표 막대는 창에만 있습니다. **Bar**의 체크를 다시 켜 두세요.

launch 파일은 복사본 대신 저장소의 `goal.rviz`로 이 창을 열었습니다. 저장하지 말고, 끝낼 때는 터미널 1에서 `Ctrl+C`를 누르세요. 창까지 모두 끝납니다.

## 2. 버티는 토크를 끄고 두 막대 비교하기

제어기는 설정 `gravity`에 적힌 값으로 버티는 토크를 더해 막대를 0.5rad에 세웁니다(ROS 2 과정 4단원). 0.0으로 바꾸면 중력은 그대로이고 버티는 토크만 없어집니다. 파란 막대와 목표 막대 가운데 무엇이 내려앉을까요? 6단원 끝에서 적은 예상을 다시 보고 실행하세요.

**터미널 3**

```bash
ros2 param set /controller gravity 0.0
```

![Bar와 Goal bar의 체크가 모두 켜진 창. 파란 막대는 내려앉아 끝이 오른쪽으로 갔고, 흐린 목표 막대는 처음 자리에 있습니다.](img/goal-bar-window.png)

파란 막대만 내려앉았습니다. 터미널 1의 각도는 +0.3677rad입니다. RViz2는 들은 자리에 그릴 뿐인데, 파란 막대의 각도는 시뮬레이터가, 목표 막대의 각도는 `goal.py`가 알려 줍니다. 버티는 토크를 꺼도 `goal.py`가 아는 목표는 0.5rad 그대로입니다.

**목표 막대는 내려앉지 않습니다. 목표를 그린 막대와 실제 각도를 그린 막대 사이가 아직 모자란 만큼입니다.**

MuJoCo 과정 11단원에서 숫자로 본 남는 오차가 이번에는 두 막대 사이의 틈으로 보입니다. 이 틈은 몇 rad일까요? 계산해 적고, 파란 막대의 프레임 `arm`에서 목표 막대의 프레임 `goal/arm`을 재서 확인하세요.

**터미널 3**

```bash
ros2 run tf2_ros tf2_echo arm goal/arm -p 4 --ros-args -p use_sim_time:=true
```

1초마다 나오는 열 줄에서 `RPY (radian)`이 든 줄만 봅니다.

```text
- Rotation: in RPY (radian) [0.0000, 0.1323, 0.0000]
```

둘째 수가 y축을 중심으로 돌아간 각도이고, 0.5 − 0.3677 = 0.1323rad입니다. `Ctrl+C`로 끝내고 버티는 토크를 되돌리세요.

**터미널 3**

```bash
ros2 param set /controller gravity 0.2943
```

파란 막대가 올라와 목표 막대와 다시 겹칩니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 3. 막대가 가지 못하는 곳 클릭하기

6단원에서처럼 **Publish Point**를 클릭하고, 포인터를 판의 오른쪽 가장자리 가까이, 받침대와 같은 높이에 올리세요. 창의 맨 아랫줄에서 첫째 수가 0.2보다 크면 됩니다. 클릭하면 파란 막대와 목표 막대는 각각 몇 rad에 설까요? 예상한 뒤 클릭하고, 터미널 1에서 아래의 두 줄을 찾으세요.

```text
[goal-5] goal=-1.0000 rad
```

```text
[simulator-2] t=53.9 s  angle=-0.7472 rad  torque=-0.2000 N·m
```

목표 막대는 `goal.py`가 자른 −1rad에, 파란 막대는 −0.7472rad에 섭니다. 모터가 0.2N·m를 모두 내도 여기까지입니다(5단원). 2절의 틈은 버티는 토크를 켜자 없어졌지만, 이번에 남은 0.2528rad는 모터가 더 세야 없어집니다. 제어기는 목표에 못 미쳐도 알리지 않습니다(ROS 2 과정 4단원). 목표 막대를 그려 두면 얼마나 모자란지 창에서 보입니다.

## 4. 두 막대가 섞이지 않는 까닭 찾기

두 막대는 같은 `pendulum.urdf`로 그립니다. 부품의 이름도 `base`, `arm`, `tip`으로 같고, 자리도 같은 토픽 `/tf`와 `/tf_static`으로 옵니다. 그런데 RViz2는 어느 `arm`이 목표 막대의 것인지 어떻게 알까요? 두 막대가 벌어진 지금 **TF**의 체크를 켜고, **TF**와 **Frames**를 차례로 펼치세요.

![TF를 펼친 창. Frames 아래의 프레임 여섯 개 가운데 goal/base, goal/tip, goal/arm에 테두리가 있습니다. 파란 막대의 끝에는 tip, 흐린 막대의 끝에는 goal/tip이라고 적혀 있습니다.](img/goal-bar-frames.png)

프레임이 여섯 개입니다. 목표 막대의 프레임은 이름 앞에 `goal/`이 붙어 있어 섞이지 않습니다. 순서는 그림과 달라도 됩니다. 그림 칸에서는 `tip`과 `goal/tip`만 읽을 수 있고, 나머지 이름은 두 개씩 겹쳐 있습니다.

`goal/`은 launch 파일이 정했습니다. [goal.launch.yaml](goal.launch.yaml)을 열어 `robot_state_publisher`를 찾으세요. 1절 목록의 `robot_state_publisher-6`이고, 목표 막대를 맡습니다. ROS 2 과정 7단원에서 읽은 내용에 두 가지를 더했습니다. 하나는 프레임의 이름을 정하는 두 줄입니다.

```yaml
        - name: frame_prefix
          value: goal/
```

`frame_prefix`에 적은 `goal/`은 이 프로그램이 알리는 모든 프레임의 이름 앞에 붙습니다. 끝의 빗금 `/`까지 적어야 합니다. 이 두 줄이 없으면 두 `robot_state_publisher`가 저마다 `arm`의 자리를 알려서 파란 막대가 두 각도를 오가고, 자리를 듣지 못한 목표 막대는 하얗게 그려집니다(4단원).

창에서는 **Goal bar**를 펼쳐 **TF Prefix**를 찾으세요. `goal`이라고 적혀 있어서, 이 표시 항목은 `arm` 대신 `goal/arm`이 있는 자리에 막대를 그립니다. 빗금은 RViz2가 넣습니다. 목표 막대가 흐린 것은 **Alpha**가 `0.5`이기 때문입니다(4단원).

## 5. 목표 막대의 각도가 오는 길 찾기

`robot_state_publisher-6`은 파란 막대를 맡은 `robot_state_publisher-4`와 같은 프로그램입니다. 그런데 왜 시뮬레이터의 각도를 듣지 않을까요? launch 파일에 더한 나머지 한 줄에 까닭이 있습니다.

```yaml
      namespace: goal
```

`namespace`는 이 프로그램의 노드와 토픽 이름 앞에 `/goal`을 붙입니다. 그래서 `/joint_states` 대신 `/goal/joint_states`를 듣습니다. 모든 프로그램이 함께 쓰는 `/tf`는 그대로입니다. 목표 각도는 `goal.py`가 `/goal/joint_states`로 보냅니다. 6단원에서 건너뛴 함수 `tell`의 마지막 두 줄이 그 일을 합니다.

```python
    goal.header.stamp = state.header.stamp
    goal_publisher.publish(goal)
```

막대의 상태가 올 때마다 그 상태의 시각을 적어 보냅니다. 그래서 2절의 `tf2_echo`가 두 막대를 같은 순간끼리 비교할 수 있었습니다.

```mermaid
flowchart TB
    simulator["시뮬레이터"] -->|"/joint_states<br />실제 각도"| first["robot_state_<br />publisher-4"]
    goal["goal.py"] -->|"/goal/joint_states<br />목표 각도"| second["robot_state_<br />publisher-6"]
    first -->|"/tf<br />arm"| bar["Bar<br />파란 막대"]
    second -->|"/tf<br />goal/arm"| ghost["Goal bar<br />목표 막대"]
```

`goal/base`는 launch 파일의 맨 끝에 적힌 `static_transform_publisher`가 `base`와 같은 자리에 놓습니다(3단원).

## 6. 막대와 창을 시작하는 줄 찾기

1절의 목록에는 `simulator-2`와 `controller-3`이 있었는데, 이 launch 파일에는 `simulator.py`도 `controller.py`도 적혀 있지 않습니다. 어디에서 왔을까요?

```yaml
  # All that another launch file starts: the bar, its controller and its frames.
  - include:
      file: tutorials/00-ros2/pendulum.launch.yaml
```

`include`는 다른 launch 파일에 적힌 것을 그대로 실행합니다. ROS 2 과정 7단원의 파일이 시뮬레이터와 제어기, `robot_state_publisher-4`를 시작했습니다. 창은 `goal.launch.yaml`의 맨 위에 적혀 있고, `-d` 뒤가 창의 설정 파일입니다.

```yaml
      args: -d tutorials/00-rviz/goal.rviz
```

이렇게 적으면 저장소 루트에서 실행할 때만 파일을 찾습니다. 프로그램을 패키지로 묶을 때는 흔히 설정 파일을 패키지의 `rviz` 폴더에 두고, 어디에서든 찾도록 `$(find-pkg-share 패키지이름)/rviz/goal.rviz`로 적습니다([공식 예제](https://docs.ros.org/en/lyrical/Developer-Tools/Launch/Using-ROS2-Launch-For-Large-Projects.html#config-files)).

## 7. 내 프로그램과 창을 명령 하나로 실행하기

5단원과 6단원에서는 표시 항목을 매번 손으로 더했습니다. 이번에는 더한 것을 내 설정 파일에 저장해 두고, 5단원의 `drawing.py`까지 함께 실행하는 launch 파일을 만드세요. 터미널 1에서 `Ctrl+C`로 모두 끝내고 두 파일을 복사합니다.

**터미널 1**

```bash
cp tutorials/00-rviz/goal.launch.yaml logs/goal.launch.yaml
```

```bash
cp tutorials/00-rviz/goal.rviz logs/goal.rviz
```

1. 편집기에서 복사본 `logs/goal.launch.yaml`을 열고, 창이 `logs/goal.rviz`로 열리도록 한 줄을 고칩니다.
2. 파일에 한 번만 나오는 `output: screen` 아래에 빈 줄을 하나 두고 다음 다섯 줄을 붙여 넣습니다. 새로 붙인 `-`가 위의 `-`와 세로로 나란하면 저장합니다.

```yaml
  # Draws the way of the tip, the torque and its number.
  - executable:
      name: drawing
      cmd: python3 tutorials/00-rviz/drawing.py
      output: screen
```

3. 고친 파일로 실행합니다. 터미널 1의 목록이 여덟 줄이고 창의 제목이 `logs/goal.rviz`로 시작하면 맞습니다.

**터미널 1**

```bash
ros2 launch logs/goal.launch.yaml
```

4. `drawing.py`가 보내는 것을 그릴 표시 항목을 더하고 창의 설정을 저장합니다.

끝냈다가 다시 실행하고 3절처럼 클릭하세요. 파란 막대와 목표 막대, 토크 화살표, 끝점이 지나간 길이 한꺼번에 보이면 완성입니다. 길은 20초쯤 뒤에 사라집니다.

![제목이 logs/goal.rviz인 창. Displays 칸의 맨 끝에 MarkerArray가 있고, 두 막대와 노란 화살표, 주황색 길이 함께 보입니다.](img/goal-bar-own.png)

<details>
<summary>풀이</summary>

고치는 줄은 6절에서 본 `args`입니다.

```yaml
      args: -d logs/goal.rviz
```

다섯 줄을 붙여 넣으면 이렇게 됩니다.

```yaml
  # Turns a click into the goal and tells it on /goal/joint_states.
  - executable:
      name: goal
      cmd: python3 tutorials/00-rviz/goal.py
      output: screen

  # Draws the way of the tip, the torque and its number.
  - executable:
      name: drawing
      cmd: python3 tutorials/00-rviz/drawing.py
      output: screen
```

창에서 **Add** → **By topic** → `/drawing` 아래의 **MarkerArray** → **OK**로 더하고, **File** → **Save Config**를 클릭합니다. 터미널 1에서 `Ctrl+C`, `↑`, `Enter`를 차례로 누르면 더한 것이 그대로 있는 창이 열립니다.

`cmd`의 파일 이름을 5단원에서 고친 `logs/drawing.py`로 바꾸면 중력의 흰 화살표까지 나옵니다.

</details>

마쳤으면 터미널 1에서 `Ctrl+C`를 누르세요. `logs/`의 두 파일로 언제든 다시 열 수 있습니다.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 목표 막대 | 목표 각도에 그린 흐린 막대. 시뮬레이터에는 없음 | **Goal bar** |
| `namespace` | 노드와 토픽의 이름 앞에 붙이는 말. 같은 프로그램을 두 개 실행해도 이름이 겹치지 않게 함 | <code>/goal/<wbr>joint_<wbr>states</code> |
| <code>frame_<wbr>prefix</code> | <code>robot_<wbr>state_<wbr>publisher</code>가 알리는 프레임의 이름 앞에 붙이는 말. 빗금까지 적음 | `goal/arm` |
| **TF Prefix** | **RobotModel**이 찾을 프레임의 이름 앞에 붙이는 말. 빗금 없이 적음 | **Goal bar**의 `goal` |
| `include` | 다른 launch 파일에 적힌 것을 그대로 실행하기 | 6절의 <code>pendulum.<wbr>launch.<wbr>yaml</code> |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 목표 막대가 두 자리를 오가고 파란 막대는 가만히 있습니다. | 6단원의 `goal.py`가 다른 터미널에서 실행 중입니다. 두 프로그램이 서로 다른 목표를 보내는데 오류는 나오지 않습니다. 그 터미널에서 `Ctrl+C`를 누르세요. |
| 파란 막대가 하얗게 깜빡이고 터미널 1에 `Detected jump back in time`이 끝없이 나옵니다. | 시뮬레이터가 두 개입니다. 6단원에서 막대를 세운 launch 파일이 다른 터미널에서 실행 중입니다. 그 터미널과 터미널 1에서 모두 `Ctrl+C`를 누르고 이 단원의 명령만 다시 실행하세요. |
| 창이 열릴 때 파란 막대는 없고 격자 한가운데에 하얀 막대가 있습니다. **Displays** 칸의 **Bar**와 **Goal bar**가 빨간색입니다. | 아직 각도가 오지 않았습니다(4단원). 터미널 1에 `angle=+0.5000 rad`가 되풀이될 때까지 기다리면 저절로 없어집니다. |
| 창이 두 개 열립니다. | 명령 끝에 `rviz:=true`를 적었습니다. `include`로 부른 파일이 이 값을 받아 창을 하나 더 엽니다. 빼고 다시 실행하세요. |
| 2절에서 파란 막대가 내려앉지 않습니다. | 터미널 3에 `Node not found`가 나왔습니다. 제어기를 아직 찾지 못한 것이니 한 번 더 실행하세요. |
| 2절에서 목표 막대만 보입니다. | **Bar**의 체크가 꺼져 있습니다. 다시 켜면 내려앉은 파란 막대가 보입니다. |
| 2절에서 잰 수가 0.1323이 아닙니다. | 먼저 클릭해서 목표가 0.5rad가 아닙니다. 목표가 다르면 모자란 만큼도 다릅니다. 터미널 1에서 끝내고 다시 실행한 뒤 2절부터 하세요. |
| 7절에서 터미널 1의 목록이 일곱 줄이고 창의 제목도 1절과 같습니다. | 1절의 명령을 다시 실행했거나, 고친 파일을 저장하지 않았거나, 4절에서 열어 둔 저장소의 `goal.launch.yaml`을 고쳤습니다. 명령이 `ros2 launch logs/goal.launch.yaml`인지부터 보세요. 저장소의 파일을 고쳤다면 되돌려 저장하고 `logs/goal.launch.yaml`을 고치세요. |
| 7절에서 `Caught multiple exceptions when trying to load file of format [yaml]`이 나오고 아무것도 시작하지 않습니다. | 붙여 넣은 줄의 들여쓰기가 다르거나 `:` 뒤의 빈칸이 빠졌습니다. 맨 끝의 `ParseError`와 `SyntaxError`는 읽지 마세요. <code>in "logs/<wbr>goal.<wbr>launch.<wbr>yaml", line …</code>이 든 마지막 줄에서 번호를 찾습니다. 틀린 곳은 파일에서 그 번호의 줄이거나 한두 줄 위입니다. |
| 7절에서 판이 없고, 격자 한가운데에 하얀 막대가 계속 남아 있습니다. 터미널 1의 목록에는 `goal`이 없습니다. | 새로 붙인 `executable:` 앞의 `-`가 빠졌습니다. 새 내용이 `goal.py`를 대신하는데 오류는 나오지 않습니다. 목표 각도를 알려 주는 프로그램이 없어서 목표 막대가 하얗습니다. `-`를 넣어 저장하고 다시 실행하세요. |
| `[drawing-6]: process has died`가 나옵니다. | `cmd`에 적은 파일 이름이 다릅니다. 그 윗줄에 찾지 못한 이름이 나옵니다. |
| 7절에서 **MarkerArray**를 더했는데 화살표도 글자도 없습니다. | `/board_array` 아래의 **MarkerArray**를 골랐습니다. **Displays** 칸 아래의 **Remove**로 지우고 `/drawing` 아래에서 다시 고르세요. |
| 7절에서 다시 실행하니 **MarkerArray**가 없습니다. | 저장하지 않고 끝냈습니다. 더하고 **File** → **Save Config**를 클릭한 뒤 끝내세요. |
| 저장하고 다시 열었는데 창의 제목에 `*`가 또 붙어 있습니다. | 고장이 아닙니다. RViz2는 창을 열기만 해도 설정이 바뀐 것으로 여길 때가 있습니다. **Displays** 칸에 **MarkerArray**가 있으면 저장된 것입니다. |
| 7절의 창에 큰 격자만 있고 **Fixed Frame**이 `map`입니다. | `-d` 뒤에 적은 파일이 없습니다. RViz2는 없는 파일을 적어도 알려 주지 않습니다. 창의 제목을 읽은 다음 터미널 1에서 `Ctrl+C`로 모두 끝내세요. 제목이 `logs/goal.rviz`가 아니었으면 `args` 줄을 고쳐 저장하고, 맞았으면 7절에서 빠뜨린 둘째 `cp`를 실행합니다. 그다음 `ros2 launch logs/goal.launch.yaml`을 다시 실행하세요. |
| 창의 제목이 `tutorials/00-rviz/goal.rviz`인데 저장했습니다. | 저장소의 파일이 바뀌었습니다. 터미널 3에서 `git restore tutorials/00-rviz/goal.rviz`를 실행하면 처음 내용으로 돌아갑니다. 7절에서 저장했다면 더한 **MarkerArray**도 함께 없어집니다. 이때는 `logs/goal.launch.yaml`의 `args` 줄을 고쳐 저장하고, `ros2 launch logs/goal.launch.yaml`로 다시 실행한 뒤 **MarkerArray**부터 다시 더하세요. |
| `There are unsaved changes.`가 나옵니다. | 창의 닫기 단추를 클릭했습니다. 창의 제목이 `logs/goal.rviz`이고 더한 **MarkerArray**를 아직 저장하지 않았으면 **Save**를, 아니면 **Discard**나 **Close without Saving**을 클릭하세요. 아직 실행 중인 나머지 프로그램은 터미널 1에서 `Ctrl+C`로 끝냅니다. |
| 끝낼 때 `[rviz2-1]: process has died`와 `exit code -11`이 나옵니다. | 지금 버전의 RViz2는 끝나면서 가끔 이런 오류를 냅니다. 프로그램은 모두 끝났고 잃은 것은 없습니다. |

## 확인하고 넘어가기

1. 터미널 3에서 `ros2 param set /controller goal -0.3`을 실행하면 파란 막대와 목표 막대는 각각 어디로 갈까요?
2. `goal.launch.yaml`의 복사본에서 `namespace: goal` 줄만 지우고 2절의 실험을 다시 하면 목표 막대는 어떻게 될까요?
3. 목표 막대의 끝을 5cm 지난 곳에 공을 매달아 늘 따라가게 하려면 `frame_id`, z, `frame_locked`에 무엇을 적을까요? (3단원)
4. `kp`를 0.8에서 1.6으로 키우고 버티는 토크를 끄면, 두 막대 사이는 0.1323rad보다 넓을까요, 좁을까요? (MuJoCo 과정 11단원)

<details>
<summary>답</summary>

1. 파란 막대만 −0.3rad로 갑니다. 이 명령은 제어기의 설정만 바꾸고 `goal.py`에는 알리지 않습니다. 목표 막대는 마지막으로 클릭한 목표에, 클릭한 적이 없으면 0.5rad에 남습니다.
2. 파란 막대와 함께 내려앉습니다. 목표 막대를 맡은 `robot_state_publisher`도 `/joint_states`를 듣게 되어 실제 각도를 알리기 때문입니다. 멈춘 두 막대는 늘 겹치고 오류는 나오지 않습니다.
3. 차례로 `goal/tip`, `-0.05`, `true`입니다. 파란 막대만 내려앉으면 공은 목표 막대 곁에 남습니다.
4. 좁습니다. 남는 오차는 버티는 토크 ÷ `kp`이므로 `kp`가 두 배이면 절반쯤이 됩니다. 막대는 0.4243rad에 서고 사이는 0.0757rad입니다.

</details>

이제 목표와 실제를 한 창에 겹쳐 보고, 내 프로그램과 창을 명령 하나로 실행할 수 있습니다. 여기까지가 이 과정의 뼈대입니다. 8–10단원은 카메라를 다룹니다. 카메라가 급하지 않으면 [Gazebo 과정](../00-gazebo/README.md)으로 먼저 가도 됩니다.

다음 단원에서는 막대를 찍은 사진을 창에 띄웁니다. 창의 사진 속 막대는 왼쪽을, 그린 막대는 오른쪽을 가리킵니다. 사진을 보내는 프로그램은 실행 중입니다. 어느 쪽이 지금의 막대일까요? 예상을 적어 두세요. [다음 단원](08-picture.md)에서 확인합니다.
