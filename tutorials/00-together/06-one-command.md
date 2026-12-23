# 6 · 낱말 하나로 시뮬레이터를 바꿀 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 무게를 모르는 짐](05-unknown-load.md) · [다음 장 · Gazebo](../06-gazebo/README.md) · [용어 사전](../00-mujoco/words.md)

지금까지는 시뮬레이터와 제어기를 터미널 두 개에서 따로 실행했습니다. 이번에는 모두 명령 하나로 실행하고, 그 끝에 낱말 하나를 더해 시뮬레이터를 바꿉니다. 그다음에는 시간을 멈춰 두고 한 걸음씩만 진행해, 제어기의 답이 한 번도 늦지 않으면 무엇이 달라지는지 봅니다. 마지막에는 5단원의 짐을 든 막대를 명령 한 줄로 목표에 세웁니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [robot.launch.yaml](robot.launch.yaml) | 시뮬레이터 하나를 골라 제어기와 함께 실행합니다. |
| [model_controller.py](model_controller.py) | 버티는 토크를 MuJoCo로 계산하는 5단원의 제어기입니다. |
| [simulator.py](../00-ros2/simulator.py) | MuJoCo로 막대를 움직이는 ROS 2 과정의 시뮬레이터입니다. |

터미널 세 개를 열고, 창으로도 보려면 터미널 4까지 엽니다. 터미널마다 `source tutorials/00-gazebo/gz.sh`를 실행하세요. 터미널 2는 5절에서 씁니다. 창이 없어도 결과는 모두 터미널의 숫자로 볼 수 있습니다.

## 1. launch 파일에서 로봇의 자리 찾기

[robot.launch.yaml](robot.launch.yaml)을 여세요. 막대를 세우고 보여 주는 프로그램이 모두 적혀 있고, 막대를 움직이는 시뮬레이터는 두 가지입니다. 어느 쪽을 실행할지는 맨 위의 `sim`이 정합니다.

```yaml
  - arg:
      name: sim
      default: gazebo
      choice:
        - value: gazebo
        - value: mujoco
```

`default`는 명령에 `sim`을 적지 않았을 때 쓰는 값이고, `choice`는 적을 수 있는 값의 목록입니다. 아래쪽에서 `sim`을 보는 항목은 두 개뿐입니다.

```yaml
  # The robot is the bar of Gazebo, with its bridge and its motor, as in lesson 2 ...
  - include:
      file: tutorials/00-together/gazebo.launch.yaml
      if: $(equals $(var sim) gazebo)

  # ... or the bar of MuJoCo, as in the ROS 2 course.
  - executable:
      name: simulator
      cmd: python3 tutorials/00-ros2/simulator.py
      output: screen
      if: $(equals $(var sim) mujoco)
```

`$(var sim)`은 `sim`의 값이고, `$(equals ...)`는 뒤에 적은 두 값이 같은지 봅니다. 같을 때만 `if`가 그 항목을 실행합니다(ROS 2 과정 7단원). 그래서 2단원의 세 프로그램(서버, 브리지, 모터 노드)과 MuJoCo의 `simulator.py` 가운데 한쪽만 실행됩니다. 막대를 움직이는 쪽이 들어가는 이 자리를 **로봇의 자리**라고 부르겠습니다.

```mermaid
flowchart TB
    subgraph robot["로봇의 자리 · 한쪽만 실행"]
        gazebo["sim:=gazebo<br />서버, 브리지, 모터 노드"]
        mujoco["sim:=mujoco<br />simulator.py"]
    end
    robot -->|"/joint_states<br />각도"| controller["제어기"]
    controller -->|"/joint_command<br />토크"| robot
    robot -->|"/joint_states<br />각도"| rviz["robot_state_publisher<br />RViz2"]
```

나머지 항목은 로봇의 자리에 무엇이 있든 똑같이 실행됩니다. 5단원의 제어기, 부품의 위치를 구하는 `robot_state_publisher`, `rviz:=true`일 때의 RViz2입니다.

## 2. 명령 하나로 실행하기

명령에는 목표 각도를 적지 않습니다. 막대는 늘어져 있을까요, 어딘가에 설까요? 화면이 있으면 명령 끝에 한 칸 띄고 `rviz:=true`를 더하세요.

**터미널 1**

```bash
ros2 launch tutorials/00-together/robot.launch.yaml
```

Gazebo의 창으로도 보려면 터미널 4에서 `gz sim -g`를 실행하고, 두 창을 나란히 놓습니다. 터미널 1에서 서버가 시작하는 줄과 각도가 나오는 줄만 옮겼습니다.

```text
[INFO] [gazebo-1]: process started with pid [223]
...
[motor-3] t=2.14 s  angle=+0.5000 rad  asked=+0.1411 N·m
[motor-3] t=3.14 s  angle=+0.5000 rad  asked=+0.1411 N·m
```

+0.5000과 +0.1411이 되풀이되면 다음으로 넘어가세요. `rviz:=true`를 적었다면 RViz2가 1번이 되어, `motor-3` 대신 `motor-4`가 나옵니다. 목표를 적지 않아도 막대가 선 것은 제어기의 파일에 처음 목표 0.5rad가 적혀 있기 때문입니다. 이제 막대를 반대쪽으로 보냅니다. 몇 rad에 설까요?

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

−0.5000rad가 되풀이되면 맞습니다. 창이 있으면 두 창의 막대가 함께 오른쪽으로 넘어갑니다. Gazebo의 창은 서버가 알려 준 대로, RViz2는 `/tf`로 들은 대로 그립니다. 창이 없으면 끝점의 위치를 재 보세요([ROS 2 과정 6단원](../00-ros2/06-frames.md#4-끝점을-base에서-재기)).

**터미널 3**

```bash
ros2 run tf2_ros tf2_echo base tip -p 4 --ros-args -p use_sim_time:=true
```

`Translation`이 `[0.0959, 0.0000, 0.1745]`이면 맞습니다. `Ctrl+C`로 끝내세요.

## 3. 낱말 하나를 더해 시뮬레이터 바꾸기

같은 명령 끝에 `sim:=mujoco`를 더하면 2절에서 본 것 가운데 무엇이 달라질까요? 빈칸에 예상을 적으세요.

| 볼 것 | `sim:=gazebo` | `sim:=mujoco` |
| --- | --- | --- |
| 막대가 처음 서는 각도 | +0.5000rad | |
| 목표를 −0.5로 바꾼 뒤의 각도 | −0.5000rad | |
| RViz2의 막대와 `tf2_echo`의 끝점 | 오른쪽, x가 0.0959m | |
| 터미널 1에 각도를 적는 프로그램 | `motor-3` | |

이번에는 Gazebo의 서버가 없으니 그 창은 닫고, 터미널 1의 프로그램을 끝낸 뒤 실행하세요. RViz2로 보려면 `rviz:=true`도 적습니다.

**터미널 1**

```bash
ros2 launch tutorials/00-together/robot.launch.yaml sim:=mujoco
```

```text
[INFO] [simulator-1]: process started with pid [433]
[INFO] [controller-2]: process started with pid [434]
[INFO] [robot_state_publisher-3]: process started with pid [435]
...
[simulator-1] t=1.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
[simulator-1] t=2.0 s  angle=+0.5000 rad  torque=+0.1411 N·m
```

+0.5000이 되풀이되면 2절의 명령으로 목표를 −0.5로 바꾸세요. 이 막대도 −0.5000rad에 서고, RViz2의 그림과 끝점의 위치도 2절과 같습니다. 네 칸 가운데 마지막 칸만 `simulator-1`로 달라집니다.

![RViz2의 창을 나란히 놓은 그림. sim:=gazebo와 sim:=mujoco의 막대가 똑같이 오른쪽으로 기울어 있습니다. 아래에 옮긴 터미널 1의 줄에서는 적는 프로그램이 motor-4와 simulator-2로, 토크의 이름이 asked와 torque로 다릅니다.](img/one-command-views.png)

**낱말 하나로 시뮬레이터를 바꿀 수 있습니다. 로봇의 자리에 무엇이 있든 2단원의 약속대로 말하고 듣기 때문입니다.** 제어기가 듣는 각도는 어느 쪽에서 오든 이름, 형식, 단위, 부호, 0rad인 자세가 같습니다. 누가 막대를 움직이는지는 터미널 1을 보면 압니다.

실제 로봇도 이 자리에 들어갈 수 있습니다. 모터를 움직이는 프로그램인 **드라이버**(driver)가 같은 약속을 지키면 됩니다. 명령이 끊겼을 때 할 일도 드라이버가 맡아야 합니다. 2단원의 시간 제한은 Gazebo와 함께만 실행되는 모터 노드에 있기 때문입니다. 이 저장소의 로봇팔도 실물로 옮길 때 `simulator`의 자리에 [서보의 드라이버](../../docs/architecture.md#뒤-단계를-막지-않으려고-고른-것)를 넣도록 설계했습니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 4절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하세요.

## 4. 시간을 멈추고 한 걸음씩 진행하기

3단원에서 막대가 올라가는 길은 실행할 때마다 달랐습니다. 토크가 토픽을 지나는 동안에도 시뮬레이터의 시간이 흘러 몇 스텝씩 늦게 닿았기 때문입니다. 그러면 시간을 멈춰 두고 답을 기다리면 어떨까요?

Gazebo로 돌아갑니다. 터미널 1의 프로그램을 끝내고 2절의 명령을 `rviz:=true` 없이 다시 실행하세요. 시계를 0으로 되돌리면 RViz2가 막대의 끝점을 잃기 때문입니다(ROS 2 과정 7단원). 창으로는 `gz sim -g`만 엽니다. 막대가 서면 월드를 되돌리고 멈춥니다(Gazebo 과정 2단원). 늘어진 막대를 보고 제어기는 얼마를 부탁할까요? `kp`는 0.8입니다.

**터미널 3**

```bash
gz service -s /world/lab/control --req 'pause: true, reset: {all: true}'
```

터미널 1에는 시계가 0으로 돌아갔다는 `Moved backwards in time` 다음에 이 줄이 되풀이됩니다.

```text
[motor-3] t=0.00 s  angle=+0.0000 rad  asked=+0.4000 N·m
```

0.8 × 0.5 = 0.4N·m입니다. 답은 이미 왔지만 시간이 멈춰 있어서 막대는 움직이지 않습니다. 이제 한 걸음, 즉 열 스텝(0.02초)만 진행합니다. 4단원에서 본 답하는 간격입니다.

**터미널 3**

```bash
gz service -s /world/lab/control --req 'pause: true, multi_step: 10'
```

터미널 1에 새 시각이 나오면 `↑`와 `Enter`로 다시 부탁하세요. 모두 여덟 번 진행합니다. 창의 막대도 한 걸음씩 올라갑니다. 되풀이되는 줄은 한 번씩만 옮겼습니다.

```text
[motor-3] t=0.02 s  angle=+0.0105 rad  asked=+0.3195 N·m
[motor-3] t=0.04 s  angle=+0.0386 rad  asked=+0.2392 N·m
[motor-3] t=0.06 s  angle=+0.0818 rad  asked=+0.1615 N·m
[motor-3] t=0.08 s  angle=+0.1355 rad  asked=+0.1036 N·m
[motor-3] t=0.10 s  angle=+0.1926 rad  asked=+0.0748 N·m
[motor-3] t=0.12 s  angle=+0.2472 rad  asked=+0.0641 N·m
[motor-3] t=0.14 s  angle=+0.2963 rad  asked=+0.0640 N·m
[motor-3] t=0.16 s  angle=+0.3387 rad  asked=+0.0698 N·m
```

여덟 줄이 위와 같으면 맞습니다. 월드를 되돌리고 여덟 번을 다시 진행하면 같은 수가 나올까요? 5단원 끝에서 적은 예상을 다시 보고 해 보세요.

모두 같습니다. 컴퓨터가 바빠도 같습니다. 한 걸음은 이렇게 지나갑니다.

1. Gazebo가 열 스텝을 진행해 각도를 알리고 시간을 멈춥니다.
2. 제어기가 ROS 2로 각도를 듣고, 그 각도에서 버티는 토크를 MuJoCo로 계산해 답합니다.
3. 답이 ROS 2를 지나 모터에 닿습니다. Gazebo는 다음 부탁이 올 때까지 그대로 있습니다.

![스텝을 네모로 그린 그림. 위쪽은 시간이 흐를 때 실제로 잰 것입니다. 답이 1, 3, 2스텝씩 늦어서 그동안은 앞의 답으로 진행합니다. 아래쪽은 멈추고 답을 기다릴 때입니다. 늦은 스텝이 없습니다.](img/one-command-steps.png)

**제어기의 답을 받은 다음에만 시간을 진행하면 늦는 토크가 없어서, 이 막대는 실행할 때마다 똑같이 움직입니다.** 이 방법을 **록스텝**(lockstep)이라고 합니다. 이렇게 시험하면, 제어기를 고친 뒤 움직임이 달라졌을 때 고친 것 때문이라고 말할 수 있습니다. 이 저장소의 로봇팔은 `simulator` 노드가 스스로 답을 기다리도록 [설계](../../docs/architecture.md#시뮬레이션과-시간)했습니다. 로봇팔에는 사진 요청처럼 때가 달라질 수 있는 일이 더 있어서, 결과가 같은지는 따로 대조합니다. ROS 2와 Gazebo 없이 MuJoCo만으로 계산해도 여덟 각도가 모두 같습니다(**더 해 보기**).

`'pause: false'`를 부탁해 시간을 다시 흐르게 하세요. 막대가 0.5rad에 섭니다.

## 5. 시계를 하나 더 실행하기

3단원에서 MuJoCo의 시뮬레이터를 함께 실행할 때는 각도뿐 아니라 시계의 이름도 `/mujoco/clock`으로 바꿨습니다. 각도의 이름만 바꾸면 안 될까요? 4절의 프로그램 옆에 그런 시뮬레이터를 하나 더 실행합니다.

**터미널 2**

```bash
python3 tutorials/00-ros2/simulator.py --ros-args -r joint_states:=mujoco/joint_states
```

`/clock`으로 말하는 쪽은 몇일까요? 터미널 2에 각도가 나오면 세어 보세요.

**터미널 3**

```bash
ros2 topic info /clock
```

```text
Type: rosgraph_msgs/msg/Clock
Publisher count: 2
Subscription count: 2
```

1이 나왔다면 3초 뒤에 다시 세어 보세요. 두 프로그램이 `/clock`으로 말합니다. 그러면 지금은 몇 초라고 들릴까요? `--field`를 적으면 메시지에서 필드 하나, 여기서는 시각의 초(`sec`)만 나옵니다. 숫자가 나오기 시작하면 3초쯤 뒤에 `Ctrl+C`로 끝내고 화면에 남은 줄을 보세요.

```bash
ros2 topic echo /clock rosgraph_msgs/msg/Clock --field clock.sec
```

```text
18
---
9
---
18
---
```

두 시각이 섞여 나옵니다. 터미널 1과 2의 `t`와 비교하면 18은 Gazebo의, 드문드문 나오는 9는 `simulator.py`의 시계입니다. 숫자는 실행할 때마다 다릅니다.

모터 노드도 이 시계로 0.5초를 셉니다(2단원). 제어기가 0.02초마다 답하고 있어도, 9초 다음에 18초를 들으면 그동안 명령이 없었던 것으로 알고 모터를 끕니다. 그래서 터미널 1의 막대가 처지거나 흔들릴 때가 많습니다. 그대로 서 있을 때도 있어서 까닭을 찾기가 더 어렵습니다. `Moved backwards in time`이 되풀이되기도 합니다.

**`/clock`으로 말하는 프로그램은 하나만 둡니다.** 제어기가 듣는 `/joint_states`도 마찬가지입니다(3단원). 터미널 2의 프로그램을 끝내면 `Publisher count`가 다시 1이 되고 막대는 0.5rad에 섭니다.

## 6. 짐을 든 막대를 명령 한 줄로 세우기

`robot.launch.yaml`에 줄 수 있는 낱말은 두 개 더 있습니다. `world:=` 뒤에는 Gazebo의 월드를, `model:=` 뒤에는 제어기가 불러올 MuJoCo 모델을 적습니다. 5단원에서 `-p file:=`로 알려 주던 그 파일입니다.

1. 창이 열려 있으면 닫고 터미널 1의 프로그램을 끝낸 뒤, 5단원의 짐이 달린 `tutorials/00-together/robot.sdf`로 실행하세요. 막대는 몇 rad에 설까요?
2. 낱말을 하나 더 적어 막대를 +0.5000rad에 세우세요. 짐을 넣은 MuJoCo 모델은 5단원에서 만든 `logs/bar_motor.xml`입니다.
3. 2번의 명령에 `sim:=mujoco`까지 더하면 막대는 어디에 설까요?

<details>
<summary>풀이</summary>

1번의 막대는 +0.4470rad에 섭니다. 제어기가 짐을 모르므로, 짐을 버틸 만큼 오차가 남습니다(5단원).

**터미널 1**

```bash
ros2 launch tutorials/00-together/robot.launch.yaml world:=tutorials/00-together/robot.sdf
```

2번에서는 제어기도 짐을 압니다.

```bash
ros2 launch tutorials/00-together/robot.launch.yaml world:=tutorials/00-together/robot.sdf model:=logs/bar_motor.xml
```

```text
[motor-3] t=6.32 s  angle=+0.5000 rad  asked=+0.1881 N·m
```

3번의 막대는 목표보다 높은 +0.5657rad에 섭니다. `world`는 Gazebo만 쓰므로 MuJoCo의 막대에는 짐이 없습니다. 그런데 제어기는 있지도 않은 짐까지 버팁니다(5단원). 쓰이지 않은 낱말이 있다는 말은 어디에도 나오지 않습니다.

</details>

마쳤으면 실행 중인 프로그램을 모두 끝내고 창도 닫으세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 로봇의 자리 | 각도를 말하고 토크를 듣는 쪽. 시뮬레이터나 실제 로봇이 들어감 | 1절의 두 항목 |
| `choice` | 명령의 `:=` 뒤에 적을 수 있는 값의 목록. 목록에 없는 값을 적으면 아무것도 실행되지 않음 | 1절의 `sim` |
| `$(equals ...)` | 두 값이 같은지 보는 표시. `if`와 함께 써서 같을 때만 실행함 | 1절의 두 항목 |
| `sim:=`, `model:=` | 이 launch 파일에 주는 낱말. `sim`은 로봇의 자리에 넣을 시뮬레이터, `model`은 제어기가 불러올 MuJoCo 모델 | 3절과 6절의 명령 |
| 드라이버(driver) | 실제 모터를 움직이는 프로그램 | 3절의 끝 |
| 록스텝(lockstep) | 답을 받은 다음에만 시간을 진행하는 방법 | 4절의 여덟 줄 |
| `--field` | `ros2 topic echo`가 메시지에서 필드 하나만 보여 주게 하는 표시 | 5절의 두 시각 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 2절의 막대가 0.5rad에 서지 않고 0.53rad 근처에서 계속 움직입니다. | 5단원의 제어기가 터미널 2에 남아 있어 제어기가 둘입니다. `Ctrl+C`로 끝내세요. |
| 2절에서 `waiting for the angle of the bar`가 열 번 넘게 나옵니다. | 컴퓨터를 켜고 처음 실행하면 서버가 시작하는 데 10초 넘게 걸리기도 합니다. 각도가 나올 때까지 기다리세요. |
| 3절의 명령을 입력했는데 `[motor-3]`으로 시작하는 줄만 계속 나옵니다. | 2절의 launch가 아직 실행 중이라 새로 입력한 줄은 실행되지 않았습니다. `Ctrl+C`로 끝내고 다시 입력하세요. |
| 3절에서 launch가 새로 시작했는데도 `[motor-3]`이 나옵니다. | `sim`의 철자가 다릅니다. launch는 `sin:=mujoco`처럼 모르는 이름을 적어도 알려 주지 않습니다. |
| `Argument "sim" provided value "mujco" is not valid` | `sim:=` 뒤의 철자가 다릅니다. 끝의 `Valid options` 뒤에 적을 수 있는 값이 나옵니다. |
| `malformed launch argument` | `sim=mujoco`처럼 `:`이 빠졌습니다. `sim:=`로 적으세요. |
| 3절에서 Gazebo의 창을 열었더니 검은색입니다. | `sim:=mujoco`에는 창에 알려 줄 서버가 없습니다. MuJoCo의 막대는 RViz2로 보세요. |
| 4절에서 `No service providers on service`가 나옵니다. | 터미널 1에 아직 `sim:=mujoco`가 실행 중입니다. 끝내고 2절의 명령으로 실행하세요. |
| 4절에서 RViz2의 공이 하얗게 변하고 막대에서 떨어집니다. | `rviz:=true`로 실행한 채 시계를 되돌렸습니다. 터미널 1의 프로그램을 끝내고 `rviz:=true` 없이 다시 실행하세요. |
| 4절에서 진행했는데 각도가 +0.5000 그대로입니다. | 되돌리지 않고 진행했습니다. 월드를 되돌린 다음에 다시 진행하세요. |
| 4절에서 `t`가 멈추지 않고 계속 커집니다. | 부탁에서 `pause: true`를 빠뜨렸습니다. 되돌리기부터 다시 하세요. |
| 5절에서 다시 세어도 `Publisher count`가 1입니다. | 터미널 2에서 3단원처럼 시계의 이름까지 바꿨습니다. 명령에서 `/clock`이 든 부분을 빼고 다시 실행하세요. |
| 5절에서 한 가지 시각만 나옵니다. | 터미널 1과 2의 `t`가 우연히 거의 같습니다. 터미널 2의 프로그램을 끝내고 다시 실행하면 그 시계만 0부터 다시 시작합니다. |
| 5절에서 시각 하나가 0에서 커지지 않고 터미널 1의 막대도 움직이지 않습니다. | 4절 끝에서 시간을 다시 흐르게 하지 않았습니다. 터미널 3에서 `'pause: false'`를 부탁하세요. |
| 6절의 1번에서 막대가 +0.5000rad에 섭니다. | `world:=`의 철자가 달라서 짐이 없는 `bar.sdf`가 실행되었습니다. |
| 6절의 2번에서 막대가 +0.4470rad에 그대로 있습니다. | `model:=`의 철자가 다르거나, `logs/bar_motor.xml`에 짐이 들어 있지 않습니다. |
| 6절의 2번에서 막대가 늘어져 있고 `Error opening file`이 나옵니다. | 그 뒤에 적힌 파일이 없어서 제어기만 끝났습니다. 이름을 확인하고, 이름이 맞으면 5단원처럼 `bar_motor.xml`을 복사해 짐을 넣으세요. |
| 6절에서 긴 `Traceback`이 나오고 모두 끝납니다. 그 위에 `Unable to find or download file`이 있습니다. | `world:=` 뒤에 적은 파일이 없습니다. 이름을 확인하세요. `Traceback`은 함께 끝난 프로그램들의 것이니 읽지 않아도 됩니다. |
| 창이 닫히고 터미널 4에 `Segmentation fault`가 나옵니다. | 창을 열어 둔 채 서버만 다시 실행했습니다. 서버가 실행 중이면 `gz sim -g`로 창만 다시 여세요. |
| 터미널 1에 `Another world of the same name is running`이 나옵니다. | 앞에서 실행한 서버가 남아 있습니다. 두 서버를 모두 끝내고 하나만 다시 실행하세요. 남은 서버를 찾는 방법은 Gazebo 과정 2단원의 같은 표에 있습니다. |

## 확인하고 넘어가기

1. `sim:=gazebo`와 `sim:=mujoco`로 실행하고 목표를 0.9로 바꿉니다. 터미널 1의 각도와 토크는 양쪽이 같을까요? (2단원)
2. 4절에서 10스텝씩 여덟 번 대신 20스텝씩 네 번 진행해도 0.16초의 각도는 언제나 0.3387rad일까요?
3. 막대가 0.5rad에 서 있을 때 시간을 멈추고 `pkill -INT -f model_controller.py`로 제어기만 끝냅니다. 막대는 떨어질까요? 시간을 다시 흐르게 하면요? (2단원)
4. 실제 로봇팔의 드라이버를 실행하는 명령이 생겼습니다. `sim:=real`로 실행하려면 launch 파일에 무엇을 더할까요? 제어기도 고쳐야 할까요?

<details>
<summary>답</summary>

1. 각도는 모두 0.7472rad이고 토크는 다릅니다. Gazebo의 `asked`는 부탁한 토크라서 +0.3222이고, MuJoCo의 `torque`는 모터가 실제로 낸 토크라서 +0.2000입니다.
2. 언제나 그렇지는 않습니다. Gazebo는 열째 스텝에서 각도를 알리고, 답을 기다리지 않은 채 열한째 스텝으로 갑니다. 답이 그 전에 닿으면 0.3387rad이고, 늦으면 막대가 조금 더 올라갑니다. 여러 번 재어 보니 0.3387rad부터 0.3449rad까지 나왔습니다. 그래서 답하는 간격마다 멈춰야 합니다.
3. 시간이 멈춰 있는 동안에는 그대로 서 있고 `asked`도 바뀌지 않습니다. 시간을 흐르게 하면 0.5초 뒤에 모터 노드가 모터를 꺼서 떨어집니다. 모터 노드는 0.5초를 Gazebo의 시간으로 셉니다.
4. `choice`에 `- value: real`을 더하고, 그 명령을 적은 `executable` 항목에 `if: $(equals $(var sim) real)`을 붙입니다. 드라이버가 약속을 지키고 시간 제한도 맡으면 제어기는 그대로 둡니다. 실제 로봇은 `/clock`으로 말하지 않으므로 다른 항목의 `use_sim_time`은 꺼야 합니다(2단원).

</details>

이제 시뮬레이터와 제어기를 명령 하나로 실행하고, 낱말 하나로 시뮬레이터를 바꾸고, 답이 늦지 않게 한 걸음씩 진행할 수 있습니다.

## 더 해 보기

건너뛰고 다음에 할 일을 골라도 됩니다.

**MuJoCo만으로 계산한 각도와 비교하기** · 4절의 여덟 각도는 세 도구가 일을 나눠 맡아 얻은 것입니다. 프로그램 하나가 같은 규칙으로 계산하면 몇째 줄까지 같을까요? 4단원의 `try_gains.py`를 새로 복사해 고칩니다.

**터미널 3**

```bash
cp tutorials/00-together/try_gains.py logs/try_gains.py
```

`logs/try_gains.py`의 `HOLD`를 `10`으로, `GAINS`를 `[(0.8, 0.08)]`로 고칩니다. `model_controller.py`가 쓰는 두 이득입니다. 그다음 `drive.ctrl[0]`이 든 줄을 아래의 세 줄로 바꿉니다. 지금 각도에서 버티는 토크를 더합니다(5단원).

```python
        mujoco.mj_forward(model, data)
        lift = pivot.qfrc_bias[0]
        drive.ctrl[0] = push - brake + lift
```

그 아래의 `mj_step` 줄 다음에는 각도를 적는 줄을 더하고 저장합니다.

```python
        print(f"t={data.time:.2f} s  angle={pivot.qpos[0]:+.4f} rad")
```

```bash
python3 logs/try_gains.py
```

500줄이 넘게 나오니 맨 위로 올라가 보세요. 첫 줄 다음의 여덟 줄이 4절의 각도와 모두 같으면 맞습니다. 답이 늦지 않으면 ROS 2와 Gazebo를 거쳐도 프로그램 하나로 계산할 때와 똑같이 움직입니다.

## 다음에 할 일 고르기

이제 세 도구를 모두 함께 써 보았습니다. MuJoCo 과정을 11단원까지만 했다면 [12단원](../00-mujoco/12-sensors.md)과 [13단원](../00-mujoco/13-robot-arm.md)이 남아 있습니다. 13단원에서는 이 저장소의 로봇팔 SO-101의 파일을 읽고, 그 팔이 들 수 있는 무게를 계산합니다. 그다음은 하고 싶은 일에 따라 볼 곳이 다릅니다.

| 하고 싶은 일 | 볼 곳 | 알아 둘 것 |
| --- | --- | --- |
| 이 저장소의 로봇팔 프로그램 읽기 | [시스템 설계의 ROS 2 절](../../docs/architecture.md#ros-2-설계) | 로봇의 자리, 시계 하나, 록스텝이 그대로 나옵니다. 제어기의 이름은 `arm`이고, 토크 대신 목표 각도를 보냅니다. 읽을 부분과 처음 보는 말은 [ROS 2 과정 7단원의 끝](../00-ros2/07-rviz-launch.md#다음에-읽을-과정)에 적어 두었습니다. |
| 같은 막대로 더 실습하기 | [06 · Gazebo](../06-gazebo/README.md), [07 · RViz2](../07-rviz/README.md), [08 · Gazebo와 RViz2 연결](../08-bridge/README.md) | 6장에서는 각속도를 정하는 제어기로 막대를 세웁니다. 7장에서는 RViz2에 그릴 것을 고릅니다. 8장에서는 토크 대신 목표 각도를 브리지로 보내고, launch 파일로 묶었던 프로그램을 터미널마다 하나씩 실행합니다. |
| 공개된 프로젝트에서 두 시뮬레이터의 쓰임 보기 | [이 과정의 목차](README.md#두-시뮬레이터를-함께-쓰는-까닭) | 제어기를 다른 시뮬레이터에서 확인하는 예와, 실제 로봇팔의 버티는 토크를 MuJoCo로 계산하는 예가 있습니다. |
| 로봇의 파일을 하나로 줄이기 | [MuJoCo 문서의 URDF 절](https://mujoco.readthedocs.io/en/4.1.0/modeling.html#urdf-extensions) | ROS 2가 쓰는 URDF에 질량, 관성 모멘트, `world` 링크까지 적으면 MuJoCo와 Gazebo도 그 파일을 불러올 수 있습니다. 모터는 따로 적습니다. |
| 모터 노드 대신 설정 파일 쓰기 | [ros2_control 문서의 시뮬레이터 목록](https://control.ros.org/lyrical/doc/simulators/simulators.html) | Gazebo에는 `gz_ros2_control`을, MuJoCo에는 `mujoco_ros2_control`을 씁니다. 제어기를 정하는 설정 파일은 양쪽이 함께 쓸 수 있습니다. 다만 토크를 그대로 전하는 제어기는 `JointState` 대신 `Float64MultiArray`를 듣고, 시간 제한이 없습니다. |
| 여러 시뮬레이터에 같은 서비스로 부탁하기 | [Gazebo 문서의 ROS 2 시뮬레이션 서비스 절](https://gazebosim.org/docs/jetty/ros2_sim_interfaces/) | 멈추기, 진행하기, 되돌리기를 정해 둔 ROS 2 서비스로 부탁합니다. Gazebo는 아래의 예제처럼 ROS 2 노드로 실행할 때만 이 서비스를 엽니다. 문서에서 `/gzserver`로 시작하는 이름은 이 예제에서는 `/gz_server`로 시작합니다. |
| Gazebo의 물리 엔진으로 MuJoCo 쓰기 | [Gazebo의 개발 계획](https://gazebosim.org/docs/all/roadmap/) | 2026년 12월의 Jetty에는 없습니다. 2027년 3월로 [예정된 다음 배포판](https://gazebosim.org/docs/all/releases/)에 들어갈 계획입니다. |

모델 파일의 형식을 바꿔 주는 프로그램은 감쇠나 운동 범위를 말없이 빠뜨리기도 하므로, 바꾼 모델은 이 과정에서처럼 움직여 보고 비교하세요. 이름이 `mujoco_ros2_control`인 프로젝트는 여럿이고, apt로 설치하는 것은 `ros2_control`을 만드는 단체 ros-controls의 것입니다.

**이미 설치된 예제 실행하기** · 처음 보는 launch 파일에도 지금까지 쓴 방법이 통하는지 확인해 보세요. 아래의 launch 파일은 Gazebo와 함께 설치되어 있고, 서버, 브리지, 창 두 개를 한꺼번에 실행합니다.

**터미널 1**

```bash
ros2 launch ros_gz_sim_demos diff_drive.launch.xml
```

고장이 아니어도 100줄이 넘게 나옵니다. 창 두 개가 겹치면 나란히 놓으세요. 화면이 없으면 창은 오류를 내며 끝나지만 나머지는 실행됩니다. 위로 올라가 `Bridge:`가 든 여섯 줄을 찾고, 초록 차 `vehicle_green`이 명령을 듣는 토픽과 형식을 읽으세요(1단원). Gazebo 과정 8단원에서는 파란 차에 곧게 가는 속도를 보냈습니다. 초록 차를 제자리에서 돌게 하려면 터미널 3에서 무엇을 보내야 할까요?

<details>
<summary>답</summary>

화살표가 `ROS->GZ`인 두 줄 가운데 하나에 `/model/vehicle_green/cmd_vel`과 `geometry_msgs/msg/Twist`가 있습니다. 위를 향하는 z축을 중심으로 돌게 하려면 `angular`의 z에 각속도(rad/s)를 적습니다.

**터미널 3**

```bash
ros2 topic pub --rate 1 /model/vehicle_green/cmd_vel geometry_msgs/msg/Twist '{angular: {z: 0.5}}'
```

위에서 보면 차가 시계 반대 방향으로 돌고, RViz2에는 차가 향했던 방향이 붉은 화살표로 남습니다. 창이 없으면 `gz model -m vehicle_green -p`를 두 번 실행해 끝줄의 셋째 수가 바뀌는지 보세요. 그 윗줄의 x와 y도 바뀝니다. 차는 두 바퀴의 가운데를 중심으로 도는데, 모델의 원점은 거기에서 0.55m 뒤에 있기 때문입니다. 보내던 프로그램을 끝내도 차는 계속 돕니다. `z: 0.0`을 보내면 멈춥니다.

</details>

다 봤으면 터미널 1의 프로그램을 끝내세요. 창 두 개도 함께 닫힙니다.

마지막으로 하나를 예상해 보세요. 이 저장소의 로봇팔처럼 `simulator`가 답을 기다린다면, 제어기가 갑자기 꺼졌을 때 시뮬레이터는 끝없이 기다릴까요? 답은 [시스템 설계](../../docs/architecture.md#시뮬레이션과-시간)의 **명령 단절**에 있습니다. 거기에 나오는 에피소드는 책상 정리 한 번, 벽시계는 실제로 흐르는 시간을 뜻합니다. `task`는 다음 행동을 고르는 노드이고, `STOP`과 `FINISH`는 그 노드가 거치는 상태의 이름입니다.
