# 7 · 화면에 보이는 막대는 지금도 움직이고 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 막대 끝의 위치](06-frames.md) · [다음 장 · Gazebo](../06-gazebo/README.md) · [용어 사전](../00-mujoco/words.md)

이 과정에서 숫자로만 보던 막대를 이제 창을 열어 그림으로 봅니다. 그런데 창에 막대가 서 있으면, 지금도 서 있다고 믿어도 될까요? 프로그램을 모두 명령 하나로 실행하고, 창을 열어 둔 채 시뮬레이터만 끝내서 알아봅니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [pendulum.launch.yaml](pendulum.launch.yaml) | 함께 실행할 프로그램 네 개와 설정이 적혀 있습니다. |
| [listen_class.py](listen_class.py) | 2단원의 `listen.py`를 다른 방식으로 쓴 프로그램입니다. 맨 끝에서 읽습니다. |

터미널 세 개를 열고 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. 터미널 2는 5절에서 씁니다. 창은 화면이 있는 Ubuntu에서만 열립니다. Docker에서는 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하고, 창은 그림으로 보세요. 나머지는 모두 할 수 있습니다.

## 1. 함께 실행할 프로그램의 목록 읽기

6단원에서는 시뮬레이터, 제어기, `robot_state_publisher`를 터미널마다 하나씩 실행했습니다. 실행할 프로그램과 설정을 **launch 파일**(launch file)에 적어 두면 명령 하나로 모두 실행할 수 있습니다. [pendulum.launch.yaml](pendulum.launch.yaml)을 여세요. 위쪽은 창을 여는 RViz2이고 3절에서 읽습니다. 그 아래에 시뮬레이터가 이렇게 적혀 있습니다.

```yaml
  # The bar.
  - executable:
      name: simulator
      cmd: python3 tutorials/00-ros2/simulator.py
      output: screen
```

`executable`은 실행할 명령을 적는 항목이고, `cmd`가 터미널 1에 입력하던 그 명령입니다. `output: screen`은 이 프로그램의 출력을 화면에 보여 주라는 뜻이고, `name`은 그 출력 앞에 붙습니다. `이름: 값`을 한 줄에 하나씩 적고 딸린 줄을 들여 쓰는 이 표기법을 **YAML**이라고 합니다. `-`에서 목록의 새 항목이 시작됩니다.

제어기도 그 아래에 같은 방식으로 적혀 있습니다. `ros2 run`으로 실행하던 프로그램은 `node`로 적습니다.

```yaml
  # Turns the angle into the places of all parts, sent on /tf and /tf_static.
  - node:
      pkg: robot_state_publisher
      exec: robot_state_publisher
      param:
        - name: robot_description
          value: $(file-content tutorials/07-rviz/pendulum.urdf)
          type: str
        - name: use_sim_time
          value: true
```

`pkg`는 패키지, `exec`는 그 안의 프로그램, `param`은 `-p`로 주던 매개변수입니다. `$(file-content ...)`는 6단원의 `$(cat ...)`처럼 그 자리에 파일의 내용을 넣고, `type: str`은 그 내용을 글자로 넘기라는 뜻입니다.

네 프로그램은 토픽으로 이렇게 이어집니다. 시각을 알리는 `/clock`과 모양을 알리는 `/robot_description`은 뺐습니다.

```mermaid
flowchart TB
    simulator["노드 simulator<br />막대를 움직임"] -->|"/joint_states<br />각도"| controller["노드 controller<br />토크를 정함"]
    controller -->|"/joint_command<br />토크"| simulator
    simulator -->|"/joint_states<br />각도"| publisher["노드 robot_state_publisher<br />부품의 위치를 구함"]
    publisher -->|"/tf, /tf_static<br />위치와 방향"| rviz["RViz2<br />그림으로 보여 줌"]
```

## 2. 명령 하나로 실행하고 한 번에 끝내기

막대는 0.5rad에서 출발하고 제어기의 목표도 0.5rad입니다. 세 프로그램을 한꺼번에 시작하면 막대는 떨어질까요, 그대로 서 있을까요?

**터미널 1**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml
```

실행 기록에 관한 두 줄 다음에 이렇게 나옵니다.

```text
[INFO] [simulator-1]: process started with pid [100]
[INFO] [controller-2]: process started with pid [101]
[INFO] [robot_state_publisher-3]: process started with pid [102]
[robot_state_publisher-3] [INFO] [1797945784.376298817] [robot_state_publisher]: Robot initialized
[simulator-1] t=0.0 s  angle=+0.5000 rad  torque=+0.0000 N·m
[simulator-1] t=1.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

`process started`는 프로그램을 시작했다는 뜻이고, `pid`는 컴퓨터가 붙인 번호라 실행할 때마다 다릅니다. 그 뒤로는 맨 앞의 대괄호가 누구의 출력인지 알려 줍니다.

막대는 잠깐 떨어지다가 다시 올라와 섭니다. 시뮬레이터와 제어기가 서로를 찾을 때까지는(2단원) 토크가 오지 않습니다. 이 일은 대개 1초 안에 끝나서 위의 줄에는 보이지 않습니다. +0.5000이 되풀이되면 다음으로 넘어가세요. 늦게 찾으면 막대가 몇 초 늘어졌다가 올라옵니다.

명령은 하나였습니다. 노드도 하나일까요?

**터미널 3**

```bash
ros2 node list
```

```text
/controller
/robot_state_publisher
/simulator
```

셋입니다. 모자라면 3초 뒤에 한 번 더 실행하세요. launch는 프로그램을 대신 시작하고 끝낼 뿐이라, 앞 단원의 명령이 그대로 통합니다. 목표를 반대쪽으로 옮겨 보세요.

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

터미널 1의 각도가 −0.5000rad가 되면 맞습니다. `Node not found`가 나오면 한 번 더 실행하세요.

이제 터미널 1에서 `Ctrl+C`를 한 번 누르면 프로그램은 몇 개 끝날까요? 예상한 뒤 누르세요.

셋이 모두 끝나고 `process has finished cleanly`가 한 줄씩 나옵니다.

## 3. 창을 열고 막대 보기

**RViz2**는 ROS 2의 메시지를 창에 그림으로 보여 주는 프로그램입니다. launch 파일의 위쪽에 이렇게 적혀 있습니다.

```yaml
  # The window. With rviz:=true but no RViz2, launch stops here, before anything runs.
  - node:
      pkg: rviz2
      exec: rviz2
      args: -d tutorials/07-rviz/pendulum.rviz
      if: $(var rviz)
      param:
        - name: use_sim_time
          value: true
```

`-d` 뒤에는 무엇을 어떻게 그릴지 정한 설정 파일을 적습니다. `if`는 `rviz`의 값이 `true`, 즉 '그렇다'일 때만 실행하라는 뜻입니다. 파일 맨 위의 `arg`에 기본값이 `"false"`로 적혀 있어서 2절에서는 창이 열리지 않았습니다. 이번에는 명령 끝에 값을 적습니다. Docker에서는 2절의 명령을 그대로 씁니다.

새로 실행하면 목표는 다시 0.5rad입니다. 이때 끝점의 x는 −0.0959m였습니다(6단원). 처음 화면에서 +x는 오른쪽입니다. 막대의 끝은 어느 쪽에 보일까요?

**터미널 1**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml rviz:=true
```

![RViz2 창. 회색 받침대에 매달린 파란 막대의 끝이 왼쪽 아래에 있습니다. 왼쪽 메뉴에 Global Status: Ok가 보입니다.](img/rviz-launch-window.png)

몇 초 뒤 창이 열리고 파란 막대의 끝이 왼쪽에 있으면 맞습니다. 회색 상자는 받침대, 막대 끝에 조금 보이는 주황색 공은 끝점이고, 격자는 높이 0에 있습니다. `base`, `arm`, `tip`은 6단원의 프레임이고, 빨강, 초록, 파랑 선이 차례로 x, y, z축입니다. 시점과 왼쪽 메뉴는 [07 · RViz2](../07-rviz/README.md) 장에서 배우니 그대로 두세요.

터미널 3에서 2절의 명령으로 목표를 −0.5로 바꾸세요. 막대가 오른쪽으로 넘어갑니다. 막대를 움직인 것은 시뮬레이터이고, RViz2는 듣고 그리기만 합니다.

## 4. 시뮬레이터만 끝내고 창 지켜보기

막대가 −0.5rad에 서 있을 때 시뮬레이터만 끝냅니다. 창의 막대는 사라질까요, 늘어질까요, 그대로 있을까요? 왼쪽 위의 **Global Status: Ok**는 어떻게 바뀔까요? 6단원 끝에서 적은 예상을 다시 보고 실행하세요.

**터미널 3**

```bash
pkill -INT -f "python3 tutorials/00-ros2/simulator.py"
```

`pkill`은 실행 중인 프로그램을 찾아 끝냅니다. `-f`는 따옴표 안의 글자가 든 명령을 찾으라는 뜻이고, `-INT`는 `Ctrl+C`를 누른 것처럼 끝내라는 뜻입니다. 터미널 1에 `simulator stopped`가 나오고 `t=` 줄이 멈춥니다. 창을 20초쯤 지켜보세요.

![창을 나란히 놓은 그림. 시뮬레이터가 실행 중일 때와 끝난 지 20초 뒤의 막대가 똑같이 서 있고 둘 다 Global Status: Ok입니다. 끝난 뒤에는 막대에 붙은 축과 이름만 없습니다.](img/rviz-launch-stopped.png)

막대도 **Ok**도 그대로이고, `arm`과 `tip`의 축과 이름만 없어졌습니다. 새 위치가 오지 않으면 RViz2는 축을 흐리게 그리다가 15초 뒤에 지우지만, 막대는 지우지 않습니다. 이때 목표를 0.5로 바꾸면 막대가 왼쪽으로 넘어갈까요?

**터미널 3**

```bash
ros2 param set /controller goal 0.5
```

`Set parameter successful`이라고 답하는데 막대는 움직이지 않습니다. 제어기는 새 목표를 받았지만 토크를 받을 시뮬레이터가 없습니다. 6단원에서는 `At time`이 멈춘 것을 보고 알았지만 이 창에는 시각이 없습니다. 그래서 메시지가 1초에 몇 개 오는지 재어 봅니다. 3단원에서 50개였던 `/joint_states`는 지금 몇 개일까요?

**터미널 3**

```bash
ros2 topic hz /joint_states
```

10초를 기다려도 숫자가 나오지 않습니다. `WARNING`이 한 줄 나올 때도 있습니다. `Ctrl+C`로 끝내고 말하는 쪽과 듣는 쪽을 세어 보세요. 몇 개씩일까요?

**터미널 3**

```bash
ros2 topic info /joint_states
```

```text
Type: sensor_msgs/msg/JointState
Publisher count: 0
Subscription count: 2
```

듣는 쪽은 제어기와 `robot_state_publisher` 둘인데 말하는 쪽이 없습니다. **RViz2는 마지막으로 들은 위치에 막대를 계속 그립니다. 화면의 막대가 지금의 막대인지는 메시지가 오는지 보면 압니다.** Ok는 기준이 되는 프레임 `base`를 찾았다는 뜻입니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 5. 시뮬레이터만 다시 실행하기

시뮬레이터를 다시 실행하면 창도 3절의 모습으로 돌아올까요? 목표가 0.5rad이니 막대는 왼쪽에 서야 합니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/simulator.py
```

![RViz2 창. 파란 막대는 왼쪽으로 기울어 있는데 흰 공 하나가 막대에서 떨어져 오른쪽 공중에 떠 있습니다. 왼쪽 메뉴의 RobotModel은 빨강, TF는 주황입니다.](img/rviz-launch-restarted.png)

막대는 왼쪽으로 갔지만 끝점의 공은 하얗게 변해 전에 있던 자리에 남았습니다. 시뮬레이터가 없을 때는 멀쩡하던 **RobotModel**에도 빨간 표시가 생겼습니다. 터미널 1에는 6단원에서 본 `Moved backwards in time`이 나옵니다. 창이 있으면 RViz2도 다음 두 줄을 적습니다.

```text
[rviz2-1] [WARN] [1797954741.371353761] [tf2_buffer]: Detected jump back in time. Clearing TF buffer.
[rviz2-1] [WARN] [1797954741.371439843] [rviz2]: Detected jump back in time. Resetting RViz.
```

시간이 거꾸로 가서, 모아 둔 위치를 지우고 처음부터 다시 모은다는 뜻입니다. 새 시뮬레이터는 시간을 0초부터 다시 세므로, 지우지 않으면 30초의 옛 위치가 1초의 새 위치보다 나중 것으로 보입니다.

지운 뒤에도 막대의 위치는 `/tf`로 계속 옵니다. 하지만 끝점이 막대의 어디에 붙어 있는지는 `robot_state_publisher`가 시작할 때 `/tf_static`으로 한 번만 보냈습니다. 창은 그것까지 지웠으므로, 위치를 모르게 된 공을 하얗게 그립니다. 시계가 뒤로 가면 이런 일이 생기므로 5단원의 `reset`은 막대만 되돌리고 시간은 이어 갔습니다.

## 6. 늦게 들어도 나오는 메시지 듣기

1단원에서는 늦게 들으면 지나간 메시지를 받지 못했습니다. `/tf_static`의 메시지도 시작할 때 한 번 지나갔습니다. 지금 들으면 나올까요? 나오지 않는다면 창을 새로 열어도 공은 막대에서 떨어져 있을 것입니다.

**터미널 3**

```bash
ros2 topic echo /tf_static tf2_msgs/msg/TFMessage --once
```

```text
transforms:
- header:
    stamp:
      sec: 0
      nanosec: 0
    frame_id: arm
  child_frame_id: tip
  transform:
    translation:
      x: 0.0
      y: 0.0
      z: -0.2
    rotation:
      x: 0.0
      y: 0.0
      z: 0.0
      w: 1.0
---
```

`arm`에서 잰 `tip`이 나옵니다. z가 −0.2m, 6단원에서 본 그 값입니다. 10초가 지나도 조용하면 `Ctrl+C`로 끝내고 한 번 더 실행하세요. `TFMessage`는 TF를 담는 메시지 형식입니다.

이 토픽은 보내는 쪽이 마지막 메시지를 보관했다가 새로 듣는 쪽에 들려주도록 정해져 있습니다. 메시지를 어떻게 전할지 정하는 이런 설정을 **QoS**라고 합니다. URDF를 알리는 `/robot_description`도 그렇고, RViz2는 여기에서 막대의 모양과 색을 얻습니다.

그러니 새로 연 창은 끝점의 위치도 받습니다. 이미 받은 창에는 다시 오지 않습니다. 터미널 2와 1의 프로그램을 끝낸 뒤 3절의 명령으로 한꺼번에 다시 실행하세요. 막대 끝에 `tip`이라는 이름과 주황색 공이 붙어 있으면 맞습니다.

## 7. 친구의 멈춘 창 고치기

친구도 목표를 바꾸고 `Set parameter successful`을 받았는데 창의 막대가 그대로입니다. 그런데 친구의 터미널 3에는 이렇게 나옵니다.

```text
3$ ros2 topic hz /joint_states
average rate: 50.099
	min: 0.015s max: 0.024s std dev: 0.00212s window: 49
```

시뮬레이터는 실행 중입니다. 그러면 어디가 끊겼을까요? 1절의 그림에서 RViz2로 들어가는 화살표부터 거꾸로 따라가며 무엇을 재어 볼지 정하세요. 그다음 같은 상태를 직접 만들어 확인하고 고쳐 보세요. 4절의 `pkill`에서 따옴표 안을 바꾸면 됩니다.

<details>
<summary>풀이</summary>

RViz2는 위치를 `/tf`에서 듣습니다. `ros2 topic hz /tf`에 숫자가 나오지 않으면 `/tf`를 보내는 `robot_state_publisher`가 끝난 것입니다. 정상이면 각도 세 개에 하나꼴로 보내서 1초에 17개쯤 옵니다. 같은 상태는 이렇게 만듭니다.

**터미널 3**

```bash
pkill -INT -f "robot_state_publisher"
```

목표를 −0.5로 바꾸면 터미널 1의 각도는 −0.5000rad가 되는데 창의 막대는 왼쪽에 그대로 있습니다. 터미널 1의 프로그램을 `Ctrl+C`로 끝내고 3절의 명령을 다시 실행하면 고쳐집니다.

</details>

마쳤으면 터미널 1에서 `Ctrl+C`를 누르세요. 창도 함께 닫힙니다.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| launch 파일(launch file) | 함께 실행할 프로그램과 설정을 적어 둔 파일 | 1절의 목록 |
| YAML | `이름: 값`과 들여쓰기로 적는 표기법 | launch 파일 |
| RViz2 | ROS 2의 메시지를 창에 그림으로 보여 주는 프로그램 | 파란 막대 |
| `pkill -INT -f` | 실행 중인 프로그램을 찾아 `Ctrl+C`처럼 끝내는 명령 | 4절 |
| QoS | 메시지를 어떻게 전할지 정하는 설정 | 마지막 메시지를 보관하는 `/tf_static` |
| `/robot_description` | 로봇의 모양을 적은 URDF를 알리는 토픽. 늦게 들어도 마지막 메시지를 받음 | RViz2가 그리는 모양과 색 |
| SDF | 시뮬레이터 Gazebo의 파일 형식 | 막대를 적은 세 파일 |
| 클래스(class) | 함께 쓰는 값과 함수를 묶어 이름을 붙인 것 | 맨 끝의 `Listener` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 2절의 목록에 경고가 나오고 같은 이름이 둘입니다. | 앞 단원의 프로그램이 다른 터미널에서 실행 중입니다. 그 터미널에서 `Ctrl+C`로 끝내세요. |
| 오류가 없는데 창이 열리지 않습니다. | `rviz:=true`의 철자가 다릅니다. launch는 `rvis:=true`처럼 모르는 이름을 적어도 알려 주지 않습니다. |
| `package 'rviz2' not found` | Docker 이미지에는 RViz2가 없습니다. `rviz:=true`를 빼고 다시 실행하세요. |
| `qt.qpa.xcb: could not connect to display` | 화면이 없는 곳에서 실행했습니다. 나머지 세 프로그램은 실행 중이니 창은 그림으로 보세요. 화면이 있는데도 나오면 [화면 확인](../ros2.md#4-화면을-열-수-있는지-확인하기)을 읽으세요. |
| `Could not open file: ... persistent_settings`, `Stereo is NOT SUPPORTED` | 고장이 아닙니다. 앞의 줄은 RViz2를 처음 열 때만 나옵니다. |
| 긴 오류가 `is not a valid package name`으로 끝납니다. | 다른 폴더에서 실행했습니다. 저장소 루트로 이동하세요. |
| `pkill`을 실행했는데 아무것도 끝나지 않습니다. | 따옴표 안의 글자가 다릅니다. `pkill`은 찾지 못해도 아무 말이 없습니다. |
| 막대가 깜빡이고 `Moved backwards in time`이 끝없이 나옵니다. | 시뮬레이터가 둘입니다. 터미널 2와 1의 프로그램을 모두 끝내고 launch만 다시 실행하세요. |
| 5절에서 `TF_OLD_DATA ignoring data from the past`가 여러 줄 나옵니다. | 고장이 아닙니다. RViz2는 시계가 0으로 돌아간 것을 알아챌 때까지 새 위치를 옛것으로 여겨 쓰지 않습니다. |
| 5절에서 하얀 공이 막대 끝에 그대로 붙어 있습니다. | 4절에서 목표를 0.5로 바꾸지 않아 막대가 같은 자리로 돌아왔습니다. 지금 바꾸면 공만 남습니다. |
| `Ctrl+C`를 누르거나 창을 닫자 `process has died`가 나옵니다. | 프로그램이 끝나면서 낸 오류입니다. 이미 끝났으니 이어서 하세요. |
| 창을 닫을 때 `There are unsaved changes.`가 나옵니다. | 저장하지 않고 닫는 단추 **Discard**나 **Close without Saving**을 클릭하세요. 저장하면 [07 · RViz2](../07-rviz/README.md) 장에서 쓸 설정 파일이 바뀝니다. |

## 확인하고 넘어가기

1. 3절에서 RViz2 창만 닫으면 막대도 멈출까요? 무엇으로 확인할까요?
2. 시뮬레이터가 끝난 뒤에 `/joint_states`와 `/robot_description`을 새로 들으면 어느 쪽의 메시지가 나올까요?
3. 창을 열어 둔 채 `ros2 service call /reset std_srvs/srv/Trigger`로 막대를 되돌리면 끝점의 공이 떨어져 나갈까요? (5단원)
4. 막대가 처음부터 −0.5rad로 가게 하려면 launch 파일의 복사본에서 어느 줄에 무엇을 더할까요? (4단원)

<details>
<summary>답</summary>

1. 멈추지 않습니다. RViz2는 듣기만 합니다. 터미널 1의 `t`가 계속 커지고 `ros2 topic hz /joint_states`도 50쯤입니다.
2. `/robot_description`만 나옵니다. 이 토픽을 보내는 `robot_state_publisher`가 실행 중이고 마지막 메시지를 보관하고 있습니다. `/joint_states`는 보관하지 않습니다. `ros2 topic echo /robot_description std_msgs/msg/String --once`로 확인할 수 있습니다.
3. 아닙니다. `reset`은 시간을 이어 가므로 RViz2가 모아 둔 위치를 지우지 않습니다.
4. 제어기의 `cmd` 줄 끝에 한 칸 띄고 `-p goal:=-0.5`를 더합니다. `logs/pendulum.launch.yaml`로 복사했다면 `ros2 launch logs/pendulum.launch.yaml`로 실행합니다.

</details>

이제 여러 노드를 명령 하나로 실행하고, 화면이 보여 주는 것이 지금의 일인지 확인할 수 있습니다.

## 다음에 읽을 장

입문 과정은 여기까지입니다. 6–8장에서는 같은 막대를 Gazebo와 RViz2에서 다시 만납니다. **Gazebo**는 MuJoCo처럼 움직임을 계산하는 시뮬레이터입니다. 저장소의 Docker 이미지에는 Gazebo도 RViz2도 없으니, 실습하려면 [ROS 2 준비](../ros2.md)에 따라 Ubuntu에 설치하세요. 세 장에 나오는 `source /opt/ros/lyrical/setup.bash`는 `ros.sh`에도 들어 있어서, 터미널은 `ros.sh`로 준비해도 됩니다.

| 읽을 곳 | 알아 둘 것 |
| --- | --- |
| [06 · Gazebo](../06-gazebo/README.md) | **월드**는 MuJoCo의 Scene에 해당하는 전체이고, **모델**은 그 안의 로봇 하나입니다. Jetty는 Gazebo의 배포판 이름, 물리 엔진은 움직임을 계산하는 부분, 플러그인은 기능을 더하는 부품, 충돌체는 부딪히는 형상입니다. 관성 모멘트는 돌리기 어려운 정도, JSON은 값에 이름을 붙여 적는 표기법입니다. 여러 줄짜리 명령은 그대로 복사해 실행하세요. |
| [07 · RViz2](../07-rviz/README.md) | 시뮬레이터 대신 손으로 각도를 보냅니다. `transient_local`은 마지막 메시지를 보관하는 QoS 설정, `reliable`은 전해지지 않은 메시지를 다시 보내는 설정입니다. 이 단원 6절의 `ros2 topic echo`는 적지 않아도 말하는 쪽의 설정을 따라 했습니다. |
| [08 · Gazebo와 RViz2 연결](../08-bridge/README.md) | 이 단원 1절의 그림에서 `simulator`와 `controller`의 자리에 Gazebo가 들어갑니다. launch 파일 대신 `run.sh`가 모두 실행합니다. `run.sh`와 `check.py`는 읽지 않아도 됩니다. |
| [시스템 설계의 ROS 2 절](../../docs/architecture.md#ros-2-설계) | 이 저장소의 책상 정리 로봇팔 프로그램을 여섯 노드로 나눈 설계입니다. **노드**의 표, **토픽, 서비스, 액션**의 첫 표, **시뮬레이션과 시간**의 첫 줄과 **록스텝**, **시뮬레이션 시각**을 읽으세요. 감싸는 모듈과 수업 코드를 적은 칸은 건너뜁니다. 에피소드는 책상 정리 한 번, 역기구학은 손끝의 위치에서 관절각을 구하는 계산입니다. 제어기의 이름은 `arm`이고, 토크 대신 목표 각도를 `position`에 보냅니다. 시뮬레이터는 명령을 받아야 다음 시각으로 진행합니다. |

**막대를 적은 세 파일** · 6단원의 표에 Gazebo의 파일 형식 SDF를 더하면 이렇습니다. 움직임을 계산하려면 질량이 필요하므로 MJCF와 SDF에는 적혀 있고, 이 URDF에는 없습니다.

| 형식 | 사용하는 프로그램 | 하는 일 | 상자의 크기 |
| --- | --- | --- | --- |
| [MJCF](../01-mujoco/pendulum.xml) | MuJoCo | 움직임 계산 | 반길이 |
| [URDF](../07-rviz/pendulum.urdf) | 6단원의 노드, RViz2 | 위치 계산, 그리기 | 전체 길이 |
| [SDF](../06-gazebo/pendulum.sdf) | Gazebo | 움직임 계산 | 전체 길이 |

**두 벌의 명령** · Gazebo는 ROS 2와 다른 방법으로 메시지를 주고받아서, `ros2 topic list`에는 Gazebo의 토픽이 나오지 않습니다. 똑같이 맞출 환경 변수도 `ROS_DOMAIN_ID` 대신 `GZ_PARTITION`입니다. 8장에서는 둘을 잇는 프로그램인 브리지를 씁니다.

| 하고 싶은 일 | ROS 2 | Gazebo |
| --- | --- | --- |
| 토픽의 이름 보기 | `ros2 topic list` | `gz topic -l` |
| 말하고 듣는 쪽 보기 | `ros2 topic info 토픽` | `gz topic -i -t 토픽` |
| 듣기 | `ros2 topic echo 토픽 형식` | `gz topic -e -t 토픽` |
| 보내기 | `ros2 topic pub 토픽 형식 '값'` | `gz topic -t 토픽 -m 형식 -p '값'` |
| 서비스에 부탁하기 | `ros2 service call 이름 형식` | `gz service -s 이름 ...` |

**클래스로 쓴 노드** · ROS 2 공식 문서의 [발행과 구독 예제](https://docs.ros.org/en/lyrical/ROS-Framework/client-libraries/Working-with-Client-Libraries/Writing-A-Simple-Py-Publisher-And-Subscriber.html)는 노드를 **클래스**(class)로 씁니다. 클래스는 함께 쓰는 값과 함수를 묶어 이름을 붙인 것입니다. 2단원의 [listen.py](listen.py)를 클래스로 바꾸면 [listen_class.py](listen_class.py)가 됩니다.

```python
class Listener(Node):
    def __init__(self):
        super().__init__("listener")
        self.create_subscription(Float64, "angle", self.heard, 10)

    def heard(self, message):
        print("heard", message.data)
```

`Listener(Node)`는 ROS 2의 노드에 여기 적은 함수를 더해 만든다는 뜻이고, `self`는 그 노드 자신입니다. 아래쪽의 `node = Listener()`를 실행하면 `__init__`이 불려 노드의 이름을 정하고 구독을 시작합니다.

**이 과정에서 다루지 않은 것** · 노드를 [패키지로 묶기](https://docs.ros.org/en/lyrical/ROS-Framework/client-libraries/Working-with-Client-Libraries/Creating-Your-First-ROS2-Package.html)(colcon과 workspace), 내 [메시지 형식 만들기](https://docs.ros.org/en/lyrical/ROS-Framework/client-libraries/Working-with-Client-Libraries/Custom-ROS2-Interfaces.html), 토픽을 [녹화했다가 다시 보내기](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/Working-with-interfaces/Recording-And-Playing-Back-Data/Recording-And-Playing-Back-Data.html)(bag)는 6–8장에 필요하지 않습니다.

마지막으로 하나를 예상해 보세요. 6장에서는 Gazebo의 막대에 목표 0.5rad를 한 번만 보냅니다. 이 과정의 시뮬레이터는 명령이 0.5초만 끊겨도 모터를 껐습니다. Gazebo의 막대도 곧 떨어질까요? 답은 [6장](../06-gazebo/README.md)의 3절에 있습니다.
