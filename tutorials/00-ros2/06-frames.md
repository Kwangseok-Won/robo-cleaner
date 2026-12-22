# 6 · 각도 하나로 막대 끝의 위치를 어떻게 알 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 서비스와 액션](05-service-action.md) · [다음 단원 · RViz2와 launch 파일](07-rviz-launch.md) · [용어 사전](../00-mujoco/words.md)

로봇이 블록을 집으려면 손끝이 어디에 있는지 알아야 합니다. 그런데 `/joint_states`에는 관절의 각도는 있어도 끝점의 위치는 없습니다. 이 단원에서는 각도를 듣고 막대 끝의 위치를 알려 주는 노드를 실행해, 손으로 계산한 위치와 비교합니다. 그다음 시뮬레이터를 끄고, 터미널에 나오는 위치가 지금의 것인지 가려냅니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [simulator.py](simulator.py), [controller.py](controller.py) | 5단원의 시뮬레이터와 4단원의 제어기입니다. |
| [07-rviz/pendulum.urdf](../07-rviz/pendulum.urdf) | 막대의 길이와 연결을 적은 파일입니다. |

터미널 네 개를 열고 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Docker에서도 [컨테이너에 들어간 뒤](README.md#docker를-쓸-때) 실행하면 이 단원을 모두 할 수 있습니다.

## 1. 끝점의 위치를 손으로 계산하기

시뮬레이터와 제어기로 막대를 0.5rad에 세웁니다.

**터미널 1**

```bash
python3 tutorials/00-ros2/simulator.py
```

**터미널 2**

```bash
python3 tutorials/00-ros2/controller.py --ros-args -p kd:=0.08 -p gravity:=0.2943
```

터미널 1에 +0.5000이 되풀이되면 끝점의 x와 높이 z를 계산해 적으세요. MuJoCo 과정 6단원에서처럼 막대의 길이는 0.2m, 관절의 높이는 0.35m입니다. 0.5rad의 사인은 0.4794, 코사인은 0.8776입니다.

끝점은 관절에서 옆으로 0.2 × 0.4794 = 0.0959m 떨어져 있고, 높이는 0.35 − 0.2 × 0.8776 = 0.1745m입니다. 각도가 양수이면 왼쪽으로 가므로 x는 −0.0959m입니다.

계산에 쓴 0.5, 0.2, 0.35 가운데 `/joint_states`에서 들을 수 있는 수는 무엇일까요? 5단원 끝에서 적은 예상도 다시 보세요.

0.5뿐입니다. 0.2와 0.35는 시뮬레이터가 불러온 `pendulum.xml`에 있고 메시지에는 없으므로, 0.5만 받은 프로그램은 끝점의 높이를 계산할 수 없습니다. 시뮬레이터가 `xpos`도 보내면 될 것 같지만, 실제 로봇에는 그런 값이 없고 관절의 센서가 각도만 알려 줍니다. 그래서 위치를 계산할 노드에는 길이를 적은 파일을 따로 줍니다.

## 2. URDF에서 두 길이 찾기

ROS 2에서는 로봇의 부품과 관절을 **URDF**라는 XML 형식으로 적습니다. 부품 하나를 **링크**(link)라고 하며, 막대를 적은 [pendulum.urdf](../07-rviz/pendulum.urdf)에는 받침대 `base`, 막대 `arm`, 끝점 `tip`이 있습니다. 파일을 열고 15번째 줄의 관절 `pivot`을 보세요.

```xml
  <joint name="pivot" type="revolute">
    <parent link="base"/>
    <child link="arm"/>
    <origin xyz="0 0 0.35"/>
    <axis xyz="0 1 0"/>
```

부모 `base`에서 위로 0.35m 간 곳에 자식 `arm`을 잇고, `arm`이 y축을 중심으로 돌게(`revolute`) 합니다. 그 아래의 운동 범위(`limit`)와 감쇠(`dynamics`)는 위치를 구할 때 쓰지 않습니다. 막대의 길이 0.2는 어느 관절에 적혀 있을까요? 찾은 뒤 표와 비교하세요.

| 적은 것 | [MJCF](../01-mujoco/pendulum.xml) | [URDF](../07-rviz/pendulum.urdf) |
| --- | --- | --- |
| 관절의 높이 | `arm`의 `pos="0 0 0.35"` | `pivot`의 `xyz="0 0 0.35"` |
| 끝점까지의 길이 | `tip`의 `pos="0 0 -0.2"` | `tip_fixed`의 `xyz="0 0 -0.2"` |
| 부모와 자식 | 부모 안에 자식을 넣음 | 관절에 `parent`와 `child`를 적음 |
| 막대의 크기 | 반길이 `0.01 0.01 0.1` | 전체 길이 `0.02 0.02 0.2` |
| 질량과 모터 | 있음 | 없음 |

URDF에는 표식이 없어서 끝점 `tip`도 링크로 적고, 움직이지 않는(`fixed`) 관절로 막대에 붙였습니다. 막대의 움직임은 여전히 시뮬레이터가 계산합니다.

링크에는 MuJoCo의 몸체처럼 좌표계가 하나씩 있고, 이름은 링크와 같습니다. ROS 2에서는 이름을 붙인 좌표계를 **프레임**(frame)이라고 합니다. `base`의 원점은 높이 0에 있는 월드 원점과 같고, `arm`의 원점은 관절, `tip`의 원점은 끝점입니다.

## 3. 각도와 URDF를 합치는 노드 실행하기

각도를 듣고, URDF에 맞춰 프레임의 위치와 방향을 알리는 노드는 ROS 2에 이미 들어 있습니다. 이런 프로그램은 **패키지**(package)로 묶여 있고, `ros2 run` 뒤에 패키지와 프로그램의 이름을 차례로 적어 실행합니다. 이번에는 두 이름이 같습니다. 메시지 형식도 패키지에 들어 있고, 맨 앞에 적던 `sensor_msgs`가 그 이름입니다.

**터미널 4**

```bash
ros2 run robot_state_publisher robot_state_publisher --ros-args -p robot_description:="$(cat tutorials/07-rviz/pendulum.urdf)" -p use_sim_time:=true
```

```text
[INFO] [1797943687.485996088] [robot_state_publisher]: Robot initialized
```

`Robot initialized`가 나오면 준비된 것입니다. 앞의 긴 수는 실행할 때마다 다릅니다.

| 적은 것 | 뜻 |
| --- | --- |
| `robot_description:="$(cat ...)"` | `$(cat 파일)`, 즉 URDF의 내용을 통째로 넘깁니다. |
| `use_sim_time:=true` | 시뮬레이터의 시계를 봅니다. 까닭은 6절과 7절에서 찾습니다. |

이 노드는 `/joint_states`를 듣고 어떤 토픽으로 말할까요?

**터미널 3**

```bash
ros2 topic list
```

```text
/clock
/joint_command
/joint_states
/parameter_events
/robot_description
/rosout
/tf
/tf_static
```

처음 보는 이름은 셋입니다. 빠진 이름이 있으면 3초 뒤에 한 번 더 실행하세요. `/robot_description`은 7단원에서 봅니다.

나머지 둘은 한 프레임에서 잰 다른 프레임의 위치와 방향, 즉 **TF**(transform)를 알리는 토픽입니다. `base`에서 잰 `arm`은 각도에 따라 바뀌므로 `/tf`로 계속 알리고, `arm`에서 잰 `tip`은 바뀌지 않아서 `/tf_static`으로 알립니다.

```mermaid
flowchart TB
    controller["터미널 2<br />노드 controller"] -->|"/joint_command<br />토크"| simulator["터미널 1<br />노드 simulator"]
    simulator -->|"/joint_states<br />각도"| controller
    simulator -->|"/joint_states<br />각도"| publisher["터미널 4<br />노드 robot_state_publisher"]
    urdf[/"pendulum.urdf<br />길이와 연결"/] --> publisher
    publisher -->|"/tf, /tf_static<br />위치와 방향"| look["터미널 3<br />살펴보는 곳"]
```

## 4. 끝점을 base에서 재기

TF를 듣고 두 프레임 사이를 재는 프로그램은 패키지 `tf2_ros`의 `tf2_echo`입니다. `base`에서 `tip`을 재면 1절에서 계산한 위치가 나올까요?

**터미널 3**

```bash
ros2 run tf2_ros tf2_echo base tip -p 4 --ros-args -p use_sim_time:=true
```

```text
At time 43.120000000
- Translation: [-0.0959, 0.0000, 0.1745]
- Rotation: in Quaternion (xyzw) [0.0000, 0.2474, 0.0000, 0.9689]
- Rotation: in RPY (radian) [0.0000, 0.5000, 0.0000]
- Rotation: in RPY (degree) [0.0000, 28.6479, 0.0000]
- Matrix:
 0.8776 0.0000 0.4794 -0.0959
 0.0000 1.0000 0.0000 0.0000
 -0.4794 0.0000 0.8776 0.1745
 0.0000 0.0000 0.0000 1.0000
```

1초마다 열 줄이 나옵니다. `Translation`이 위와 같으면 다음으로 넘어가세요. 처음 몇 줄은 기다린다는 뜻의 `Waiting for transform`일 수 있습니다. 앞의 `-p 4`는 소수점 아래 네 자리까지 적으라는 뜻이고, `--ros-args` 뒤의 `-p`는 매개변수입니다(4단원).

| 줄 | 뜻 |
| --- | --- |
| `At time` | 언제의 위치인지 나타내는 시각(초). 점 다음의 0은 빠지기도 하니 점 앞의 수만 읽으세요. |
| `Translation` | `base`에서 잰 `tip`의 x, y, z(m) |
| `RPY (degree)` | x, y, z축을 중심으로 돌아간 각도. 둘째 수 28.6도가 0.5rad입니다. |
| 나머지 | 같은 위치와 방향을 쿼터니언, 라디안, 숫자표로 적은 것. 읽지 않아도 됩니다. |

1절의 답과 같습니다. 터미널 4의 노드가 알린 것은 `base`에서 잰 `arm`과 `arm`에서 잰 `tip`이고, 둘을 `tf2_echo`가 이어 붙였습니다. 위로 0.35m를 간 다음, 기운 막대를 따라 0.2m를 내려간 셈입니다.

**각도 하나에 URDF의 길이와 연결을 더하면 막대 끝의 위치가 나옵니다.** 관절이 여섯 개인 로봇팔도 각도 여섯 개와 그 팔의 URDF가 있으면 됩니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다. 터미널을 새로 열었다면 `source`부터 하고, 1절과 3절의 세 프로그램을 다시 실행해 두세요.

## 5. 같은 끝점을 arm에서 재기

`tf2_echo`는 `Ctrl+C`로 끝냅니다. `signal_handler`가 든 줄은 끝났다는 뜻입니다. 끝내지 않고 입력한 명령은 사라지므로, 앞으로도 먼저 끝내세요.

막대가 28.6도 기울어 있는 지금 `arm`에서 `tip`을 재면 세 수는 무엇일까요? 예상해 적고 실행하세요.

**터미널 3**

```bash
ros2 run tf2_ros tf2_echo arm tip -p 4 --ros-args -p use_sim_time:=true
```

`Translation`은 `[0.0000, 0.0000, -0.2000]`, URDF에 적힌 그대로입니다. x를 −0.0959로 예상했다면 `base`의 축을 따라 잰 것입니다. `arm`의 프레임은 막대에 붙어 있어 축도 함께 기울었고, 그 z축을 따라 0.2m 내려가면 끝점입니다. 바뀌지 않는 TF라서 `At time`은 0.0으로 나옵니다.

목표를 −0.5로 바꿔 막대를 반대쪽으로 보내면, 두 프레임에서 잰 위치 가운데 어느 것이 달라질까요? 예상한 뒤 `tf2_echo`를 끝내고 바꾸세요.

**터미널 3**

```bash
ros2 param set /controller goal -0.5
```

`↑`로 `base`와 `arm`에서 재는 명령을 불러 하나씩 다시 실행하세요. `base`에서 잰 월드 좌표는 x가 0.0959로 바뀌고, `arm`에서 잰 로컬 좌표는 그대로입니다(MuJoCo 과정 4단원).

![0.5rad와 −0.5rad에 세운 막대. base의 축은 그대로이고 arm의 축은 막대와 함께 돕니다. tip의 x는 base에서 재면 부호가 바뀌고 arm에서 재면 늘 0입니다.](img/frames-two-goals.png)

## 6. 두 시계로 지연 재기

4절의 `At time`은 터미널 1의 `t`와 함께 커지는 시뮬레이션 시간입니다. 컴퓨터에는 시계가 따로 있고, 4단원의 `ros2 topic delay`에서 `-s`를 빼면 그 시계로 지금 시각을 읽습니다. 방금 온 `/joint_states`의 지연은 몇 초로 나올까요?

**터미널 3**

```bash
ros2 topic delay /joint_states
```

```text
average delay: 1797943657.594
	min: 1797943657.590s max: 1797943657.604s std dev: 0.00325s window: 21
```

컴퓨터의 시계는 1970년이 시작될 때부터 초를 셉니다. 여기에서 메시지에 적힌 시뮬레이션 시간을 빼서 57년쯤 되는 수가 나왔습니다(1년은 3156만 초쯤). 잴 때마다 다르고, 점 앞이 열 자리이면 맞습니다.

`-s`를 붙이면 몇 초가 나올까요?

**터미널 3**

```bash
ros2 topic delay /joint_states -s
```

`average delay`가 0.000이거나 거의 0입니다. `-s`를 붙이면 3단원의 토픽 `/clock`을 듣고 시뮬레이터의 시계로 지금 시각을 읽습니다. 노드도 따로 정하지 않으면 컴퓨터의 시계를 보고, 매개변수 `use_sim_time`을 켜면 시뮬레이터의 시계를 봅니다. **시뮬레이터가 보낸 시각을 지금 시각과 비교하는 노드에는 `use_sim_time:=true`를 적습니다.**

## 7. 시뮬레이터를 끄고 위치 지켜보기

터미널 3에서 4절의 명령을 다시 실행해 둡니다. 터미널 1에서 `Ctrl+C`를 눌러 시뮬레이터를 끄면 터미널 3은 조용해질까요, 오류를 낼까요, 위치를 계속 적을까요? 예상한 뒤 누르세요.

계속 적습니다. 열 줄에서 앞의 두 줄만 옮겼습니다. `At time`이 더 커지지 않으면 맞습니다.

```text
At time 104.880000000
- Translation: [0.0959, 0.0000, 0.1745]
At time 104.880000000
- Translation: [0.0959, 0.0000, 0.1745]
```

막대의 움직임을 계산하는 프로그램이 없는데도 막대가 서 있는 것처럼 보입니다. `tf2_echo`는 들은 위치를 보관해 두고 1초마다 마지막 것을 다시 적습니다. **`base`에서 잰 위치가 지금의 것인지는 `At time`이 커지는지 보면 압니다.**

이제 `tf2_echo`를 끝내고 다시 실행하세요. 같은 위치가 나올까요?

아무것도 나오지 않습니다. 들은 위치는 프로그램마다 따로 보관하고, 각도가 끊긴 지금은 터미널 4도 `/tf`를 보내지 않습니다. 기다린다는 줄(4절)은 시뮬레이터의 시계로 1초마다 적는데, 그 시계도 멈춰 있습니다.

그대로 두고 터미널 1에서 시뮬레이터를 다시 실행하세요. 터미널 3에 위치가 다시 나오고, 터미널 4에는 `Moved backwards in time`이 나옵니다. 시계가 0으로 돌아간 것을 알아챘다는 뜻이고 고칠 것은 없습니다. `use_sim_time`이 없으면 터미널 4는 이것을 모르고, 새 각도를 옛것으로 여겨 쓰지 않습니다.

## 8. 처진 막대의 끝점 계산하기

목표를 0.5로 되돌리고 `gravity`를 0.0으로 바꾸면, 4단원에서처럼 막대가 0.3677rad까지 처집니다. 이때 끝점의 x와 z를 계산해 적고, 터미널 3에서 설정을 바꾼 뒤 재서 확인하세요.

<details>
<summary>풀이</summary>

x는 −0.2 × sin(0.3677) = −0.0719, z는 0.35 − 0.2 × cos(0.3677) = 0.1634입니다.

**터미널 3**

```bash
ros2 param set /controller gravity 0.0 goal 0.5
```

```bash
ros2 run tf2_ros tf2_echo base tip -p 4 --ros-args -p use_sim_time:=true
```

```text
- Translation: [-0.0719, 0.0000, 0.1634]
```

</details>

마쳤으면 네 터미널의 프로그램을 모두 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| URDF | 로봇의 링크와 관절을 XML로 적는 ROS 2의 형식 | 2절의 파일 |
| 링크(link) | 로봇의 부품 하나. MuJoCo의 몸체에 해당함 | `base`, `arm`, `tip` |
| 프레임(frame) | 이름을 붙인 좌표계. 링크마다 하나씩 있고 링크와 함께 움직임 | `arm`에서 잰 −0.2 |
| 패키지(package) | ROS 2의 프로그램과 메시지 형식을 묶은 것. 설치할 때 쓰는 apt의 패키지와는 다름 | `ros2 run` 뒤의 첫 이름 |
| `robot_state_publisher` | 각도와 URDF로 부모와 자식 사이의 TF를 계산해 알리는 노드 | 터미널 4 |
| TF(transform) | 한 프레임에서 잰 다른 프레임의 위치와 방향 | `base`에서 잰 `tip` |
| `/tf`, `/tf_static` | 바뀌는 TF를 알리는 토픽, 바뀌지 않는 TF를 알리는 토픽 | `base`에서 잰 `arm`, `arm`에서 잰 `tip` |
| `tf2_echo` | 두 프레임 사이의 TF를 1초마다 적는 프로그램 | 터미널 3 |
| `/clock`, `use_sim_time` | 시뮬레이터의 시계를 알리는 토픽, 그 시계로 지금 시각을 읽게 하는 매개변수 | 0.000초 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 터미널 3에 명령을 입력했는데 열 줄씩 계속 나오고 막대도 그대로입니다. | 앞의 `tf2_echo`가 아직 실행 중이라 새로 입력한 줄은 실행되지 않았습니다. `Ctrl+C`로 끝내고 다시 입력하세요. |
| `tf2_echo`가 아무것도 적지 않습니다. | 시뮬레이터가 꺼져 시계가 멈춰 있습니다. 터미널 1에서 다시 실행하세요. |
| `Waiting for transform`과 `Invalid frame ID "base"`가 든 줄이 계속 나옵니다. | 터미널 4의 노드가 실행 중이 아닙니다. 3절의 명령을 실행하세요. |
| `Invalid frame ID "bsae"`처럼 따옴표 안에 모르는 이름이 있습니다. | 프레임의 이름을 잘못 적었습니다. `base`, `arm`, `tip` 가운데 하나로 고치세요. |
| 4절의 `Translation`이 `[-0.0719, 0.0000, 0.1634]`입니다. | 제어기를 `-p` 설정 없이 실행해 막대가 처졌습니다. 1절의 명령으로 다시 실행하세요. |
| `Translation`의 x가 0이고 z가 0.1500입니다. | 제어기가 꺼져서 막대가 늘어져 있습니다. 터미널 2를 보세요. |
| `Failure at`과 `Static cache is empty`가 되풀이됩니다. | `tf2_echo`를 실행해 둔 채 시뮬레이터를 다시 시작했습니다. `tf2_echo`를 끝내고 다시 실행하세요. |
| 시뮬레이터를 다시 실행한 뒤 `Waiting for transform`이 한참 나오다가 위치가 나옵니다. | 3절의 명령에서 `use_sim_time:=true`가 빠졌습니다. 터미널 4는 시뮬레이터가 앞서 실행된 시간만큼 지나야 새 각도를 씁니다. |
| 8절에서 계산한 x가 −0.0013입니다. | 계산기가 도 단위입니다. 라디안(RAD)으로 바꾸거나 파이썬의 `math.sin`을 쓰세요. |
| `cat: tutorials/07-rviz/pendulum.urdf: No such file or directory` | 다른 폴더에서 실행했습니다. 저장소 루트로 이동하세요. |
| `Package 'tf2_echo' not found` | 패키지 이름이 빠졌습니다. `ros2 run tf2_ros tf2_echo`로 적으세요. |

## 확인하고 넘어가기

1. 거꾸로 `tip`에서 `arm`을 재면(`tf2_echo tip arm`) 세 수는 무엇일까요? 막대가 기울면 달라질까요?
2. `pendulum.urdf`의 복사본에서 `tip_fixed`의 `-0.2`를 `-0.3`으로 고치고, 그 파일로 `robot_state_publisher`만 다시 실행합니다. 막대가 0.5rad일 때 `base`에서 잰 `tip`은 어디일까요? 시뮬레이터의 막대도 길어질까요?
3. `tf2_echo`가 1분째 같은 위치를 적습니다. 막대가 멈춘 것인지 시뮬레이터가 꺼진 것인지 어떻게 가릴까요?
4. 시뮬레이터에도 `use_sim_time`을 켜면 어떻게 될까요? `tick`을 누가 부르는지 떠올려 보세요. (3단원)

<details>
<summary>답</summary>

1. (0, 0, 0.2)입니다. `tip`의 프레임도 막대와 함께 돌므로, 관절은 언제나 `tip`의 z축을 따라 0.2m 떨어진 곳에 있습니다.
2. (−0.1438, 0, 0.0867)입니다. 1절의 계산에서 0.2가 0.3으로 바뀝니다. 시뮬레이터는 `pendulum.xml`을 불러오므로 막대는 그대로입니다. 두 파일이 어긋나도 오류는 나오지 않습니다.
3. `At time`을 봅니다. 커지고 있으면 막대가 멈춘 것이고, 그대로이면 시뮬레이터나 `robot_state_publisher`가 꺼진 것입니다.
4. 막대도 시계도 멈춥니다. `tick`을 부르는 타이머가 `/clock`을 기다리는데, `/clock`은 `tick`이 보냅니다. 그래서 시계를 보내는 시뮬레이터에는 켜지 않습니다. `ros2 param set /simulator use_sim_time true`로 해 볼 수 있고, `false`로 되돌리면 이어서 움직입니다.

</details>

이제 각도와 URDF로 부품의 위치를 읽고, 그 위치가 지금의 것인지 확인할 수 있습니다. 다음 단원에서는 세 프로그램을 명령 하나로 실행하고, 이 위치를 그림으로 보여 주는 창을 엽니다. 막대가 서 있을 때 시뮬레이터만 끄면 창 속의 막대는 사라질까요, 빨간 오류가 나올까요, 그대로 서 있을까요? 예상을 적어 두세요. [다음 단원](07-rviz-launch.md)에서 확인합니다.
