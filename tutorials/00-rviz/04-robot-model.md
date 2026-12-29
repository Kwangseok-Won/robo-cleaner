# 4 · 각도를 모르는 막대는 어디에 그려질까요?

[입문 과정 목차](README.md) · [앞 단원 · 기준 프레임](03-fixed-frame.md) · [다음 단원 · 토크 화살표](05-torque-arrow.md) · [용어 사전](../00-mujoco/words.md)

3단원의 막대는 창을 열자 이미 그려져 있었습니다. 그 모양은 어디에서 오고, 자리는 누가 알려 줄까요? 격자뿐인 창에 막대를 직접 더하되, 처음에는 각도를 일부러 알려 주지 않습니다. 그다음 슬라이더로 각도를 알려 주고, URDF의 숫자 세 개를 고쳐 막대를 길게 그립니다. 끝으로 창의 설정을 저장하고, 그림을 시뮬레이터의 막대와 비교합니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [empty.rviz](empty.rviz) | 격자만 있는 창의 설정 파일입니다. |
| [pendulum.urdf](../07-rviz/pendulum.urdf) | 막대의 모양과 연결을 적은 URDF입니다(ROS 2 과정 6단원). |

앞 단원의 프로그램을 모두 끝내고, 터미널 네 개를 열어 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요.

## 1. 각도 없이 막대 더하기

ROS 2 과정 6단원에서처럼 막대의 URDF를 `robot_state_publisher`에 넘깁니다. 4절까지는 시뮬레이터가 없어서 `use_sim_time`은 뺐습니다.

**터미널 4**

```bash
ros2 run robot_state_publisher robot_state_publisher --ros-args -p robot_description:="$(cat tutorials/07-rviz/pendulum.urdf)"
```

`Robot initialized`가 나오면 격자만 있는 창을 엽니다.

**터미널 1**

```bash
cp tutorials/00-rviz/empty.rviz logs/empty.rviz
```

```bash
rviz2 -d logs/empty.rviz
```

창이 열리자마자 **Global Status**가 빨간색입니다. 지금은 정상입니다. `robot_state_publisher`가 `arm`에서 잰 `tip`의 자리만 알렸으므로, 창은 기준 프레임 `base`를 아직 모릅니다. `base`에서 잰 `arm`의 자리는 각도를 들어야 계산하는데, 각도를 보내는 프로그램이 없습니다.

그러면 막대는 어디에 그려질까요? 3단원 끝에서 적은 예상을 다시 보고, 로봇을 그리는 표시 항목 **RobotModel**을 더하세요.

1. **Add**를 클릭하고, 열려 있는 **By display type**의 목록에서 휠을 아래로 굴려 **RobotModel**을 고른 뒤 **OK**를 클릭합니다. URDF는 글자로 보내므로 **By topic**에 나오지 않습니다.
2. **RobotModel**을 펼치고 **Description Topic** 오른쪽의 빈칸을 클릭해 `/robot_description`을 입력합니다. 칸 아래에 같은 이름이 나오면 철자가 맞습니다. `Enter`를 두 번 누르세요.
3. **RobotModel**이 빨간색으로 바뀌면 맞습니다. 그 아래의 **Status**도 펼칩니다.

![RViz2의 창 전체. 회색 받침대는 공중에 있고, 위쪽 끝이 둥근 흰 막대는 격자 한가운데에 있습니다. 왼쪽의 RobotModel과 arm, tip은 빨간색입니다.](img/robot-model-white.png)

받침대는 제자리인데 막대는 하얗고, 격자 위에 서 있는 것처럼 보입니다. 정말 서 있을까요? 1단원에서처럼 왼쪽 버튼으로 그림 칸의 아래쪽을 누른 채 위로 끌어, 격자를 한 줄로 만들어 보세요.

![한 줄로 보이는 격자. 회색 받침대는 그 위에 있고, 흰 막대는 그 줄에서 아래로 매달려 있습니다.](img/robot-model-below.png)

막대는 격자의 한가운데에서 아래로 매달려 있습니다. **Start view**로 돌아오세요.

## 2. 막대가 하얀 까닭 읽기

받침대에 매달려야 할 막대가 왜 격자의 한가운데에 있을까요? 까닭은 **Status** 아래에 나와 있습니다.

| 줄 | 적힌 말 | 뜻 |
| --- | --- | --- |
| **Topic** | `1 messages received …` | URDF가 왔습니다. 한 번만 보내므로 1에 멈춰 있어야 맞습니다. |
| **URDF** | `URDF parsed OK` | 세 부품의 모양을 알아냈습니다. |
| **base** | `Transform OK` | 기준 프레임 자신이라 잴 것이 없습니다. |
| **arm**, **tip** | `No transform from [arm] to [base]`. **tip** 줄에서는 `[tip]` | `base`에서 잰 자리, 즉 TF가 없습니다. `arm`에 딸린 `tip`의 자리도 함께 알 수 없습니다. |

**자리를 한 번도 듣지 못한 부품은 사라지지 않고, 기준 프레임의 원점에 하얗게 그려집니다. 모양은 URDF에서, 자리는 TF에서 옵니다.**

흰 막대의 위쪽 끝이 둥근 것은 아래쪽 끝에 있어야 할 공이 거기에 있기 때문입니다. `arm`의 원점은 관절이 있는 위쪽 끝이고 `tip`의 원점은 공의 중심입니다. 두 원점이 `base`의 원점, 즉 격자의 한가운데에 놓여 겹쳤습니다.

자리를 들은 적이 있는 부품은 3단원에서 `map`을 적었을 때처럼 마지막 자리에 하얗게 남습니다. 흰 부품이 있는 로봇도 있으니 **Status**의 빨간 줄로 확인하세요.

## 3. 슬라이더로 각도 알려 주기

시뮬레이터가 없어도, 각도만 알려 주면 막대가 제자리로 갈까요? `joint_state_publisher_gui`는 URDF를 듣고, 움직일 수 있는 관절마다 슬라이더를 보여 주는 프로그램입니다. 손으로 정한 각도를 `/joint_states`로 1초에 열 번 보냅니다.

**터미널 2**

```bash
ros2 run joint_state_publisher_gui joint_state_publisher_gui
```

작은 창 **Joint State Publisher**가 열리고, 막대가 파란색으로 바뀌어 받침대에 매달립니다. 주황색 공도 막대의 끝으로 갑니다. **Displays** 칸에 빨간색이 하나도 없으면 맞습니다.

`pivot` 아래의 손잡이를 오른쪽으로 끌어 0.5쯤에 놓으려고 합니다. 손을 놓으면 막대는 늘어질까요, 그대로 있을까요? 예상한 뒤 끌어 보세요.

막대는 왼쪽으로 기울고(각도가 양수이면 왼쪽입니다), 손을 놓아도 그대로 있습니다. 슬라이더는 같은 각도를 되풀이해 보내고, `robot_state_publisher`는 그 각도로 자리를 구하고, RViz2는 그 자리에 그립니다. 중력을 계산하는 프로그램은 없습니다. 1절에는 아래 그림의 `/joint_states`가 없었습니다.

```mermaid
flowchart TB
    slider["터미널 2<br />슬라이더"] -->|"/joint_states<br />각도"| publisher["터미널 4<br />robot_state_publisher"]
    urdf[/"pendulum.urdf"/] --> publisher
    publisher -->|"/robot_description<br />모양"| rviz["터미널 1<br />RViz2"]
    publisher -->|"/tf, /tf_static<br />자리"| rviz
```

손잡이를 양쪽 끝까지 끌어 보세요. 수는 `1.000`과 `-1.000`에서 멈춥니다. 슬라이더는 URDF에 적힌 운동 범위 `<limit lower="-1" upper="1" .../>`을 지킵니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 4. URDF를 고쳐 막대를 길게 그리기

모양은 URDF에서 오므로, 복사본을 고쳐 20cm인 막대를 30cm로 그려 봅시다.

**터미널 3**

```bash
cp tutorials/07-rviz/pendulum.urdf logs/long.urdf
```

편집기에서 `logs/long.urdf`를 열고 24번째 줄의 링크 `arm`을 찾습니다.

```xml
  <link name="arm">
    <visual>
      <origin xyz="0 0 -0.1"/>
      <geometry>
        <box size="0.02 0.02 0.2"/>
      </geometry>
```

`<visual>`은 부품을 그릴 모양을 적는 태그입니다. 모양(`<geometry>`)은 상자이고, `size`의 셋째 수 0.2가 그 길이입니다. 위의 `origin`은 상자의 가운데를 둘 곳입니다. 관절에서 0.1m 아래이므로 상자의 위쪽 끝이 관절에 닿습니다. 길이를 0.3으로 고치고도 위쪽 끝을 관절에 두려면, 가운데는 관절에서 얼마나 내려야 할까요?

새 길이의 절반인 0.15m입니다. `origin`의 `-0.1`을 `-0.15`로, `size`의 `0.2`를 `0.3`으로 고쳐 저장하세요. 그러면 주황색 공은 어디에 보일까요? 예상한 뒤, 제어기의 설정을 바꾸던 `ros2 param set`으로 새 URDF를 `robot_state_publisher`에 넘기세요.

**터미널 3**

```bash
ros2 param set /robot_state_publisher robot_description "$(cat logs/long.urdf)"
```

`Set parameter successful`이 나오고 막대가 길어지면 맞습니다. 슬라이더도 새 URDF를 듣고 0으로 돌아갑니다.

그런데 공이 보이지 않습니다. **RobotModel** 아래의 **Alpha**를 `0.5`로 바꿔 보세요. 2단원의 `a`와 같은 불투명한 정도입니다. 막대가 흐려지고 그 속에 있던 공이 비칩니다. 공은 새 막대의 끝보다 10cm 위, 고치기 전과 같은 곳에 있습니다.

공의 자리는 36번째 줄의 관절 `tip_fixed`가 정합니다.

```xml
  <joint name="tip_fixed" type="fixed">
    <parent link="arm"/>
    <child link="tip"/>
    <origin xyz="0 0 -0.2"/>
  </joint>
```

`-0.2`도 `-0.3`으로 고쳐 저장합니다. 막대와 공 가운데 무엇이 움직일까요? 예상한 뒤 터미널 3에서 `↑`와 `Enter`로 다시 넘기세요.

공만 막대의 끝으로 내려갑니다.

![막대 네 개. 고치기 전에는 끝에 공이 있고, 상자를 고치면 길어진 막대에 공이 보이지 않고, Alpha가 0.5이면 속에 비치고, 관절까지 고치면 끝에 있습니다.](img/robot-model-longer.png)

| 고친 곳 | 쓰는 프로그램 | 달라진 것 |
| --- | --- | --- |
| `arm`의 `<visual>` | RViz2 | 그림의 막대 |
| 관절 `tip_fixed` | <code>robot_<wbr>state_<wbr>publisher</code> | TF로 알리는 `tip`의 자리 |

막대의 길이는 그릴 때 쓰는 수와 자리를 계산할 때 쓰는 수로 따로 적혀 있고, 두 곳이 어긋나도 오류는 나오지 않습니다. **Alpha**를 `1`로 되돌리세요.

## 5. 창의 설정을 저장하고 시뮬레이터의 막대와 비교하기

그림의 막대는 30cm가 됐습니다. 시뮬레이터의 막대도 길어질까요?

먼저 창의 설정을 저장합니다. 손으로 더한 **RobotModel**은 설정을 저장하지 않으면 창과 함께 사라집니다. 창의 제목 `logs/empty.rviz* - RViz`에서 `*`는 저장하지 않은 것이 있다는 표시입니다. **File** → **Save Config**를 클릭하고 `*`가 없어졌는지 보세요.

그다음 터미널 2, 4, 1의 프로그램을 `Ctrl+C`로 끝냅니다. 컴퓨터의 시계로 실행한 슬라이더나 창이 남아 있으면, 시뮬레이터의 각도는 57년 전의 것으로 여겨져 그림에 나타나지 않습니다.

**터미널 4**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml
```

`angle=+0.5000 rad`가 되풀이되면, 저장한 창을 시뮬레이터의 시계에 맞춰 엽니다. **RobotModel**은 돌아와 있을까요? 막대는 20cm일까요, 30cm일까요?

**터미널 1**

```bash
rviz2 -d logs/empty.rviz --ros-args -p use_sim_time:=true
```

**RobotModel**은 토픽 이름까지 그대로 있고, 막대는 20cm로 돌아왔습니다. 설정 파일에는 무엇을 들을지가 적혀 있고, 들은 것은 적혀 있지 않습니다. 새 `robot_state_publisher`는 저장소의 `pendulum.urdf`를 보냈습니다.

터미널 3에서 `↑`와 `Enter`를 눌러, 막대를 30cm로 고친 URDF를 다시 넘기세요. 창의 막대는 30cm가 됩니다. 터미널 4의 `torque`도 커질까요?

```text
[simulator-1] t=19.9 s  angle=+0.5000 rad  torque=+0.1411 N·m
[simulator-1] t=20.9 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

그대로입니다. 시뮬레이터는 URDF를 읽지 않고 `pendulum.xml`로 계산합니다(ROS 2 과정 6단원). 질량이 같은 막대가 정말 30cm라면 질량 중심이 관절에서 0.15m 떨어져 있어, 0.5rad에서 버티는 데 0.3 × 9.81 × 0.15 × 0.4794 = 0.2116N·m가 필요합니다. 모터의 한계 0.2N·m로는 모자랍니다. 창은 들은 모양을 그릴 뿐이고, 시뮬레이터의 막대와 같은지는 알려 주지 않습니다.

앞으로 터미널 4의 프로그램을 다시 실행하면 RViz2도 다시 실행하세요. 손으로 더한 것이 있으면 먼저 저장하고, 터미널 1에서 `Ctrl+C`, `↑`, `Enter`를 누릅니다. 시계가 0으로 돌아가면 창은 알던 자리를 모두 지웁니다. `tip`의 자리는 시작할 때 한 번만 오므로, 지우기 전에 왔다면 ROS 2 과정 7단원에서처럼 공만 하얗게 남습니다.

## 6. 공이 떨어져 나간 까닭 찾기

친구가 `pendulum.urdf`의 복사본에서 숫자 하나만 고쳐 넘겼더니 이렇게 됐습니다. 4절에서 고친 세 수 가운데 어느 것일까요?

![왼쪽으로 기운 파란 막대. 주황색 공은 막대의 끝보다 더 아래 공중에 떠 있습니다.](img/robot-model-air.png)

`pendulum.urdf`를 `logs/air.urdf`로 복사해 같은 그림을 만들어 보세요. 나머지 두 수를 하나씩만 고치면 막대가 어떻게 그려질지도 예상하고, 편집기에서 파일을 닫은 뒤 새로 복사해 확인합니다.

<details>
<summary>풀이</summary>

관절 `tip_fixed`의 `-0.2`를 `-0.3`으로 고쳤습니다. TF로 알리는 공의 자리만 막대를 따라 10cm 더 내려갔습니다.

**터미널 3**

```bash
cp tutorials/07-rviz/pendulum.urdf logs/air.urdf
```

고쳐 저장한 뒤 넘깁니다.

```bash
ros2 param set /robot_state_publisher robot_description "$(cat logs/air.urdf)"
```

길이만 `0.3`으로 고치면 가운데는 그대로라서 위아래로 5cm씩 길어집니다. 가운데만 `-0.15`로 고치면 20cm인 막대가 통째로 5cm 내려가 받침대에서 떨어집니다. 두 그림 모두 공은 막대 속에 숨습니다.

</details>

마쳤으면 터미널 1과 4의 프로그램을 `Ctrl+C`로 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| **RobotModel** | URDF에 적힌 모양을 TF가 알려 준 자리에 그리는 표시 항목 | 1절에서 더한 줄 |
| 자리를 모르는 부품 | 흰색으로 그려지는 부품. 자리를 들은 적이 없으면 기준 프레임의 원점에, 들은 적이 있으면 마지막 자리에 있음 | 1절의 흰 막대와 공 |
| <code>joint_<wbr>state_<wbr>publisher_<wbr>gui</code> | 각도를 손으로 알려 주는 창 | 3절의 슬라이더 |
| `<visual>` | URDF에서 부품을 그릴 모양을 적는 태그 | 4절의 상자 |
| 설정 저장(**Save Config**) | 창의 표시 항목과 시점을 설정 파일에 적기. 들은 메시지는 적지 않음 | 5절의 `*` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| **RobotModel**이 파란색인데 그림 칸에는 격자뿐입니다. | **Description Topic**이 비어 있거나 철자가 다릅니다. 철자가 틀려도 **Status**는 **Ok**입니다. 칸을 클릭한 뒤 오른쪽 끝의 화살표로 목록을 열어 `/robot_description`을 고르세요. 목록에는 틀리게 적은 이름도 함께 나옵니다. 이름이 맞는데도 없으면 터미널 4의 프로그램이 실행 중인지 보세요. |
| 작은 창에 단추만 있고 슬라이더가 없습니다. | 터미널 4의 프로그램이 실행 중이 아니라서 URDF를 듣지 못했습니다. 1절의 명령으로 실행하면 슬라이더가 나타납니다. |
| 슬라이더가 있던 작은 창이 사라졌습니다. | RViz2의 창을 클릭해서 그 뒤로 숨었습니다. `Alt+Tab`으로 꺼내세요. |
| <code>Package 'joint_<wbr>state_<wbr>publisher_<wbr>gui' not found</code> | 슬라이더가 설치되지 않았습니다. [ROS 2 준비](../ros2.md#2-패키지-설치하기)의 **실습 패키지 설치**를 실행하세요. |
| `Set parameter successful`이 나왔는데 고친 것이 그림에 나타나지 않습니다. | 고친 파일을 저장하지 않았거나, 저장소의 `pendulum.urdf`를 고쳤거나, 명령에 다른 파일의 이름을 적었습니다. 저장소의 파일은 되돌려 저장하세요. 4–5절에서는 `logs/long.urdf`를, 6절에서는 `logs/air.urdf`를 고쳐 저장하고, 명령에도 그 이름을 적어 다시 넘기세요. |
| 4절에서 고친 막대의 위쪽 끝이 관절에 있지 않습니다. | 두 수 가운데 하나만 고쳤습니다. `-0.15`와 `0.3`이 모두 있는지 보고, 고쳐 저장한 뒤 다시 넘기세요. |
| `Setting parameter failed: Unable to initialize urdf::model from robot description` | 고치다가 태그나 따옴표를 지웠습니다. 옛 막대는 그대로 남습니다. `diff tutorials/07-rviz/pendulum.urdf logs/long.urdf`로 다른 줄을 찾으세요. 6절에서는 `logs/air.urdf`와 비교합니다. 터미널 4에 나오는 `Line number`는 파일의 줄과 맞지 않습니다. |
| `Setting parameter failed: Empty URDF is not allowed` | 파일 이름이 다릅니다. 그 윗줄에 찾지 못한 이름이 나옵니다. |
| `Node not found` | 노드를 아직 찾지 못했습니다. 한 번 더 실행하세요. 되풀이되면 터미널 4의 프로그램이 끝나 있는 것이니 다시 실행합니다. |
| 5절에서 연 창에 **RobotModel**이 없습니다. | 저장하지 않고 끝냈거나, `cp`를 다시 실행해 저장한 파일을 덮어썼습니다. 1절처럼 다시 더하고 저장하세요. 이번에는 각도가 오고 있으므로, **RobotModel**이 파란색 그대로이고 막대가 받침대에 매달려 나타나면 맞습니다. |
| 5절에서 다시 연 창의 제목에 `*`가 또 붙어 있습니다. | 고장이 아닙니다. RViz2는 창을 열거나 URDF를 새로 받기만 해도 설정이 바뀐 것으로 여길 때가 있습니다. **Displays** 칸에 **RobotModel**이 있으면 저장된 것입니다. |
| 막대 끝의 공만 하얗고 **RobotModel**이 빨간색입니다. | 터미널 4만 다시 실행했거나, 창 왼쪽 아래의 **Reset**을 클릭했습니다. 지금 버전의 **Reset**은 한 번만 보내는 자리까지 지웁니다. 5절 끝에 적은 대로 RViz2를 다시 실행하세요. |
| 5절에서 터미널 4에 `IndexError: array index out of range`가 나오고 막대가 늘어집니다. | 슬라이더가 아직 실행 중입니다. 슬라이더의 메시지에는 속도가 없어서 제어기가 끝났습니다. 터미널 2, 4, 1을 모두 끝내고 launch 파일부터 다시 실행하세요. |
| 5절에서 창의 막대가 0.5rad로 가지 않고 터미널 1에 `TF_OLD_DATA`가 쏟아집니다. | 1절에서 연 창이 아직 실행 중이라 새 자리를 옛것으로 여깁니다. 터미널 1에서 `Ctrl+C`를 누르고 5절의 명령으로 다시 여세요. |

## 확인하고 넘어가기

1. 슬라이더를 실행하기 전의 창에서 기준 프레임을 `arm`으로 바꾸면 무엇이 하얗게 될까요? (3단원)
2. 4절에서 상자의 두 수만 고치고 슬라이더가 0에 있을 때, `base`에서 `tip`을 재면 z는 얼마일까요? `tip_fixed`까지 고친 뒤에는 얼마일까요? (ROS 2 과정 6단원)
3. 터미널 4의 프로그램을 끝내고 저장한 창만 열면 **RobotModel**과 막대 가운데 무엇이 보일까요?
4. 1절에서 URDF는 창을 열기 전에 이미 보낸 메시지였습니다. 창은 어떻게 받았을까요? (ROS 2 과정 7단원)

<details>
<summary>답</summary>

1. 받침대입니다. `arm`에서 잰 `tip`의 자리는 알고 있으므로 막대는 파란색, 공은 주황색이 됩니다. 이번에 모르는 것은 `arm`에서 잰 `base`의 자리입니다. `base`에 딸린 격자는 사라집니다.
2. 0.35 − 0.2 = 0.15m입니다. 상자의 두 수는 그림만 바꿉니다. `tip_fixed`까지 고치면 0.35 − 0.3 = 0.05m입니다. `ros2 run tf2_ros tf2_echo base tip -p 4`로 확인할 수 있습니다.
3. **RobotModel**만 **Displays** 칸에 있고 막대는 없습니다. 들은 URDF가 없으니 그릴 모양을 모릅니다. 터미널 4의 프로그램을 다시 실행하면 나타납니다.
4. `/robot_description`은 보내는 쪽이 마지막 메시지를 보관했다가 새로 듣는 쪽에 들려주는 토픽입니다.

</details>

이제 로봇의 모양과 자리가 어디에서 오는지 가려내고, URDF를 고쳐 그림을 바꾸고, 창의 설정을 저장할 수 있습니다. 이 저장소의 로봇팔은 MJCF로만 적혀 있어서 이렇게 그리지 못합니다. 로봇팔을 만든 곳이 공개한 [URDF](https://github.com/TheRobotStudio/SO-ARM100/tree/main/Simulation/SO101)가 있지만, 이 저장소에서는 아직 써 보지 않았습니다.

다음 단원에서는 0.5rad에 멈춰 선 막대를 다시 봅니다. 막대는 조금도 움직이지 않습니다. 모터는 지금 이 막대를 밀고 있을까요? 민다면 어느 쪽일까요? 예상을 적어 두세요. [다음 단원](05-torque-arrow.md)에서 화살표로 그려 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**2.5rad 보내기** · 슬라이더는 1rad에서 끝났습니다. RViz2도 그 한계를 지킬까요? 1절의 첫 명령과 마지막 명령으로 `robot_state_publisher`와 저장한 창을 실행하고, 슬라이더 대신 각도를 직접 보냅니다.

**터미널 2**

```bash
ros2 topic pub --rate 10 --print 0 /joint_states sensor_msgs/msg/JointState '{header: {stamp: now}, name: [pivot], position: [2.5]}'
```

막대가 받침대보다 높이 올라가 왼쪽 위를 가리킵니다. 끝이 그림 칸 밖에 있으면 휠을 아래로 굴려 멀리서 보세요. 한계를 넘었는데 어디에도 오류가 없습니다. 운동 범위를 지킨 것은 슬라이더뿐입니다. `robot_state_publisher`는 들은 각도로 자리를 구하고, RViz2는 그 자리에 그립니다. `stamp: now`는 보내는 순간의 시각을 적으라는 뜻입니다. 시각이 없는 메시지는 `robot_state_publisher`가 말없이 버립니다. 다 봤으면 세 프로그램을 끝내세요.
