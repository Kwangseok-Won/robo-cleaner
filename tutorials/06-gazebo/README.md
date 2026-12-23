# 06 · Gazebo에 0.5를 보내면 진자가 어디까지 움직일까요?

[목차](../README.md) · [이전 장 · 진자의 운동](../05-dynamics/README.md) · [월드 파일](pendulum.sdf)

[1장의 진자](../01-mujoco/pendulum.xml)를 Gazebo에서 움직여 봅니다. 지지대에 매달린
파란 막대가 수직일 때를 0rad로 정했습니다. **목표 각도 0.5rad를 한 번 보낸 뒤,
관절이 실제로 그 각도에 도달했는지 읽고 주황색 끝점의 월드 좌표를 계산**합니다.

Gazebo **서버**는 월드 파일을 읽고 물리 계산을 반복합니다. **GUI**는 서버에서
받은 결과를 화면에 그립니다. 터미널에서도 서버와 메시지를 주고받을 수 있어
화면 없이 끝까지 실습할 수 있습니다. 이 장의 메시지는 Gazebo Transport로 오갑니다.
[8장](../08-bridge/README.md)에서 같은 서버를 ROS 2에 연결합니다.

Gazebo가 처음이면 [00 · Gazebo 처음부터](../00-gazebo/README.md)를 먼저 읽으세요. 그 과정을 마쳤다면
이 장에서 새로 볼 것은 3절의 오차 없이 멈추는 제어기와 끝점의 위치 계산입니다.

## 1. 터미널 A에서 서버 켜기

[Ubuntu 26.04와 ROS 2 Lyrical의 Gazebo Jetty 준비](../ros2.md)를 마친 뒤 같은 환경에
터미널 두 개를 여세요. 두 곳 모두 저장소 루트에서 시작합니다. 새 터미널마다
`source /opt/ros/lyrical/setup.bash`를 실행합니다. 이 월드에는 외부 모델이나
SO-101 파일이 필요 없습니다.

터미널 A에서 먼저 XML로 작성한 월드 파일이 SDFormat(SDF) 규칙에 맞는지 검사하세요.

```bash
gz sdf -k tutorials/06-gazebo/pendulum.sdf
```

`Valid.`가 나오면 아래 두 명령 중 **하나만** 실행하고 터미널 A를 켜 둡니다.
`-r`은 시작하자마자 시간을 진행하고 `-s`는 서버만 실행합니다.

```bash
# Server only
gz sim -s -r tutorials/06-gazebo/pendulum.sdf
```

```bash
# Server and GUI
gz sim -r tutorials/06-gazebo/pendulum.sdf
```

**GUI를 열었다면** 막대 길이가 20cm라서 기본 화면에서는 작게 보입니다.
터미널 B에서 아래 요청을 보내면 카메라가 막대 앞쪽으로 이동합니다. 월드의
−Y 쪽에서 +Y 방향을 바라보므로 화면 오른쪽이 +X입니다.

```bash
gz service -s /gui/move_to/pose --reqtype gz.msgs.GUICamera \
  --reptype gz.msgs.Boolean --timeout 3000 \
  --req 'pose: {position: {y: -0.29 z: 0.25} orientation: {z: 0.70710678 w: 0.70710678}}'
```

기본 GUI의 Camera Tracking 플러그인이 이 요청을 받습니다. 직접 조작하려면
**Entity Tree**의 `pendulum`을 마우스 오른쪽 버튼으로 눌러 **Move To**를 고르고,
포인터를 지지대나 막대 위에 놓은 채 휠로 확대하세요. 빈 곳을 가리킨 채 돌리면
카메라가 진자 너머로 넘어가 진자가 보이지 않습니다. 그때는 휠을 같은 만큼 반대로
돌리세요.

## 2. 터미널 B에서 시계와 관절 찾기

메시지를 주고받는 통로를 **토픽**이라고 합니다. 보내는 쪽이 발행자(publisher),
받는 쪽이 구독자(subscriber)입니다. 입문 과정의 말하는 쪽과 듣는 쪽입니다. `-l`로 목록을 보고 `-i`로 각 토픽의
참여자와 메시지 형식을 확인하세요.

```bash
gz topic -l
gz topic -i -t /pendulum/cmd_pos
gz topic -i -t /pendulum/joint_state
```

| 토픽 | 메시지 형식 | 확인할 내용 |
| --- | --- | --- |
| `/pendulum/cmd_pos` | `gz.msgs.Double` | 제어기가 구독합니다. 명령을 보낼 때만 발행자가 생깁니다. |
| `/pendulum/joint_state` | `gz.msgs.Model` | 서버가 `pivot` 관절의 각도와 각속도를 발행합니다. |
| `/world/lab/clock` | `gz.msgs.Clock` | `lab` 월드의 시뮬레이션 시각이 들어 있습니다. |

명령 토픽이 목록에 없어도 `-i`의 `Subscribers` 아래에 `gz.msgs.Double`이 있으면
명령을 받을 준비가 된 것입니다. 시작할 때 다른 `/clock` 발행자가 없으면 서버는
같은 시계를 `/clock`에도 보냅니다.

```bash
gz topic -e -t /world/lab/clock -n 2
gz topic -e -t /pendulum/joint_state -n 1
```

`-e`는 메시지를 출력하고 `-n`은 몇 개를 받은 뒤 종료할지 정합니다. 종료하는 사이에
도착한 메시지도 출력되므로 지정한 개수보다 더 나올 때가 있습니다. 일시정지 중에는
같은 메시지가 여러 번 나와도 정상입니다. 시계에서 `sim`의 `sec`(초)과 `nsec`(나노초)을
함께 읽으세요. 두 번째 시각이 더 크면 물리 계산이 진행 중입니다. 관절 상태에서는
`joint` 안의 `name: "pivot"`을 찾습니다.
그 안의 `axis1.position`이 각도(rad), `axis1.velocity`가 각속도(rad/s)입니다.
**값이 0이면 해당 숫자 필드가 생략될 수 있습니다.** 첫 자세에서는 막대가 수직이고
두 값 모두 0입니다.

## 3. 목표와 실제 각도 비교하기

터미널 B에서 목표를 한 번 발행합니다. `-t`는 토픽 이름, `-m`은 메시지 형식,
`-p`는 보낼 내용입니다. 0.5rad는 약 28.6°입니다.

```bash
gz topic -t /pendulum/cmd_pos -m gz.msgs.Double -p 'data: 0.5'
```

시뮬레이션 시간이 0.5초 이상 지난 뒤 상태를 다시 읽습니다. 값이 아직 바뀌는
중이면 같은 조회 명령을 한 번 더 실행하세요.

```bash
gz topic -e -t /pendulum/joint_state -n 1
```

`pivot`의 `axis1` 아래에 `position: 0.5`에 가까운 값이 나오고 각속도가 거의
0이면 목표에 멈춘 것입니다. 제어기가 마지막 목표를 기억하므로 발행 명령이
끝나도 자세를 유지합니다. 출력 앞부분의 `pose.position`은 3차원 위치입니다.
관절각은 `axis1`에서 읽어야 합니다.

### 각도에서 끝점까지

회전축은 월드 좌표 `(0, 0, 0.35)`m에 있고 막대는 아래로 0.2m 뻗습니다.
오른손 엄지를 +Y로 향하면 나머지 손가락이 감기는 쪽이 양의 회전입니다.
처음에 −Z를 향하던 끝점은 −X 쪽으로 움직입니다. 관절각을 `q`라고 하면
`x = −0.2 sin(q)`, `y = 0`, `z = 0.35 − 0.2 cos(q)`입니다.

다음 명령은 방금 읽은 것과 같은 형식의 메시지를 JSON으로 한 개 받아 파이썬에서
계산합니다. `joint`는 관절 목록이고 이 파일에서는 `pivot` 하나만 발행합니다.

```bash
gz topic -e -t /pendulum/joint_state -n 1 --json-output | python3 -c '
import json, math, sys
joint = json.loads(sys.stdin.readline())["joint"][0]
q = joint["axis1"].get("position", 0.0)
x, z = -0.2 * math.sin(q), 0.35 - 0.2 * math.cos(q)
print(f"q={q:.4f} rad  tip=({x:.4f}, 0, {z:.4f}) m")'
```

```text
q=0.5000 rad  tip=(-0.0959, 0, 0.1745) m
```

수직일 때 높이가 0.15m였으므로 끝점은 약 2.45cm 올라왔습니다. 이 좌표는
관절각과 막대 길이로 계산했습니다. 다음 장의 [RViz 실습](../07-rviz/README.md)에서
같은 자세를 다른 방법으로 확인합니다.

![Gazebo에서 목표 0.5rad를 보낸 뒤 파란 막대가 왼쪽으로 기울고 주황색 끝점이 올라간 모습](pendulum.png)

위 그림은 1절의 카메라 명령을 적용한 화면입니다. 화면 아래의 격자는 거리와 방향을 읽는 기준입니다.
이 월드에는 바닥 충돌체를 따로 두지 않았습니다.

## 4. 월드 파일을 위에서부터 읽기

[pendulum.sdf](pendulum.sdf)를 열고 다음 순서로 찾아보세요. `pose`의 여섯 수는
`x y z roll pitch yaw` 순서입니다. 앞의 세 수는 위치(m), 뒤의 세 수는 회전각(rad)입니다.
태그를 하나씩 빼거나 바꾸며 뜻을 확인하는 실습은 [Gazebo 입문 1, 3, 4단원](../00-gazebo/README.md#단원)에 있습니다.

1. **월드와 시간** · `world name="lab"`에서 중력은 −Z 방향으로 9.81m/s²입니다.
   `max_step_size`는 0.002초입니다. 한 스텝에 2ms씩 진행하면 500스텝이 1초입니다.
   `real_time_factor`가 1이면 실제 1초에 시뮬레이션 1초를 진행하는 것이 목표입니다.
   컴퓨터가 느리면 실제로 더 오래 걸릴 수 있습니다.
2. **월드 플러그인** · `Physics`는 운동을 계산하고 `SceneBroadcaster`는 GUI에
   물체의 모양과 자세를 보냅니다. `UserCommands`는 물체를 추가하거나 옮기는 요청을
   처리합니다. 관절 명령을 받는 제어기는 파일 맨 아래의 모델 안에 있습니다.
3. **고정할 부분** · `model name="pendulum"` 안의 `link`는 모양이 변하지 않는
   물체입니다. `anchor` 고정 관절이 `world`와 `base`를 묶습니다. 지지대의 질량은
   0.5kg이고 상자 중심은 `(0, 0.041, 0.35)`m입니다. 모델 전체를
   `static`으로 설정하면 막대까지 고정됩니다.
4. **움직일 부분** · `arm`의 `pose relative_to="base"`는 시작할 때 막대 좌표계의
   원점을 회전축에 놓습니다. 막대 중심은 여기서 0.1m 아래입니다.
   `visual`은 보이는 모양, `collision`은 충돌 검사에 쓰는 모양,
   `inertial`은 질량(0.3kg)과 질량중심, 그 중심 기준의 관성 모멘트를 정합니다.
   세 곳에서 중심 위치가 같은지 대조해 보세요.
5. **끝점** · `frame name="tip" attached_to="arm"`은 막대에 고정된 좌표계입니다.
   원점은 막대 좌표로 `(0, 0, −0.2)`m입니다. 주황색 `tip_marker`는 이곳에 그린
   구입니다. 별도 질량과 충돌 형상이 없어 막대의 운동에 영향을 주지 않습니다.
6. **회전 관절** · `pivot`이 부모 `base`와 자식 `arm`을 연결합니다.
   `revolute`는 한 축으로 도는 관절입니다. `xyz`가 `0 1 0`이므로 +Y를 축으로
   회전하며, 각도 범위는 −1rad부터 +1rad까지입니다. `damping`은 각속도에 비례해
   회전을 방해하는 토크의 계수 0.02N·m·s/rad입니다.
   `limit/effort`는 관절이 낼 수 있는 최대 토크입니다. 이 예제의 속도 명령을 따라갈 수 있게
   5N·m로 정했습니다. 1장 모터의 최대 토크는 0.2N·m입니다. `effort`를 지우면 서버가
   속도 제어에서 각도 제한이 지켜지지 않는다는 오류를 출력합니다. Jetty의 기본
   물리 엔진(DART)에서는 그래도 ±1rad에서 멈춥니다.

**MJCF에서 옮길 때** 상자의 크기와 관성에 주의하세요. MJCF의 `size="0.01 0.01 0.1"`은
각 변 길이의 절반입니다. SDF의 `box/size`에는 전체 길이 `0.02 0.02 0.2`를 씁니다.
균일한 상자의 질량중심을 지나는 Y축 관성은
`Iyy = 0.3 × (0.02² + 0.2²) / 12 = 0.00101 kg·m²`입니다.
축에서 질량중심까지 0.1m 떨어진 효과는 시뮬레이터가 `inertial/pose`로 계산합니다.

### 같은 막대에 서로 다른 명령 보내기

| 비교 항목 | [1장의 MuJoCo 실습](../01-mujoco/swing.py) | 이번 Gazebo 실습 |
| --- | --- | --- |
| 시작 각도 | `start` 키프레임의 0.5rad | 수직 0rad |
| 입력 | 모터 토크(N·m), 범위 ±0.2 | 목표 각도(rad), 관절 범위 ±1 |
| 0을 입력하면 | 모터 토크가 사라져 중력과 감쇠에 따라 흔들립니다. | 수직 자세로 이동해 그 각도를 유지합니다. |
| 관측 | `angle` 센서와 `tip` 위치 | `JointStatePublisher`의 `pivot` 상태 |

`JointPositionController`는 `use_velocity_commands=true`일 때 PID 토크 계산을
건너뛰고 목표와 현재 각도의 차이를 한 스텝의 시간으로 나눈 각속도를 명령합니다.
이때 `cmd_max`가 양방향 속력의 상한입니다. 여기서는 1rad/s라서 한 스텝에 최대
0.002rad씩 움직이도록 명령합니다. 0rad에서 0.5rad까지 약 250스텝이 걸리는
이유입니다. 이렇게 각도를 유지한 결과로 실제 모터의 토크 한계나 자유 진동의
감쇠를 판단할 수는 없습니다. 토크로 미는 제어기와 남는 오차는 [Gazebo 입문 7단원](../00-gazebo/README.md#단원)에서 봅니다.

**MuJoCo와 비교해 보기** · [5장의 실습](../05-dynamics/README.md)을 준비했다면
MuJoCo 환경에서 다음 명령을 실행하세요. 같은 0.5rad를 유지하려면 얼마의 토크가
필요할까요?

```bash
uv run --locked python tutorials/05-dynamics/lab.py --part torque
```

`q(0.2)`가 0.5인 행 중 중력 `g`가 9.81인 행을 찾으세요. `applied`가 약
+0.1411N·m입니다. 막대 무게가 만드는 토크를 이만큼 상쇄하면 정지해 있습니다.
[MuJoCo 입문 10단원](../00-mujoco/10-torque.md)에서 곱셈으로 구한 값과 같습니다.

## 5. 예측 실험 · 반대편까지 절반만 가면?

막대가 +0.5rad에 멈춘 상태에서 시작합니다. 목표를 −0.5rad로 바꾸면 끝점의
높이는 어떻게 될까요? 이번에는 **서비스**로 서버에 시간 진행을 요청합니다.
서비스는 요청마다 응답을 받습니다. `--timeout 3000`은 응답을 최대 3초 기다립니다.
`data: true`는 서버가 요청을 받았다는
뜻입니다. 이동 결과는 관절 상태에서 따로 확인합니다.
[Gazebo 입문 2단원](../00-gazebo/README.md#단원)에서처럼 `--reqtype`, `--reptype`, `--timeout`을 빼고 한 줄로 적어도 됩니다.

터미널 B에서 일시정지한 뒤 새 목표를 보냅니다.

```bash
gz service -s /world/lab/control --reqtype gz.msgs.WorldControl \
  --reptype gz.msgs.Boolean --timeout 3000 --req 'pause: true'
gz topic -t /pendulum/cmd_pos -m gz.msgs.Double -p 'data: -0.5'
```

아래 묶음을 한 번 실행해 각도를 읽고 다시 한 번 실행하세요. `multi_step`으로
지정한 250스텝만 진행하고 다시 멈춥니다. `sleep`은 결과를 읽기 전에 기다리는
실제 시간입니다. 시뮬레이션이 느리면 상태를 다시 조회하세요.

```bash
gz service -s /world/lab/control --reqtype gz.msgs.WorldControl \
  --reptype gz.msgs.Boolean --timeout 3000 --req 'pause: true multi_step: 250'
sleep 1
gz topic -e -t /pendulum/joint_state -n 1
```

| 새 목표를 보낸 뒤 | 예상 각도(rad) | 끝점 x(m) | 끝점 z(m) |
| --- | ---: | ---: | ---: |
| 정지 중 | +0.5 | −0.0959 | 0.1745 |
| 250스텝, 0.5초 | 약 0 | 0 | 0.1500 |
| 500스텝, 1초 | −0.5 | +0.0959 | 0.1745 |

중간에 가장 낮은 점을 지나고 마지막에는 양쪽 높이가 같습니다. 3절의 JSON
명령을 다시 실행해 x의 부호가 바뀌었는지 확인하세요. 계속 실습하려면 시간을
다시 진행합니다.

```bash
gz service -s /world/lab/control --reqtype gz.msgs.WorldControl \
  --reptype gz.msgs.Boolean --timeout 3000 --req 'pause: false'
```

**더 해 보기** · 월드 파일을 복사해 `cmd_max`만 0.5로 바꾸면 처음 250스텝 후
각도는 얼마일까요? 터미널 A에서 `Ctrl+C`로 서버를 종료한 뒤 아래 명령으로
복사본을 실행하고 3절과 5절을 반복하세요. +0.5rad에 도달하는 데 1초가 걸리고,
그곳에서 −0.5rad를 향해 250스텝 진행하면 +0.25rad가 남습니다.

```bash
slow=$(mktemp --suffix=.sdf)
sed 's|<cmd_max>1</cmd_max>|<cmd_max>0.5</cmd_max>|' tutorials/06-gazebo/pendulum.sdf > "$slow"
gz sim -s -r "$slow"
```

## 막혔을 때

| 증상 | 확인할 곳 |
| --- | --- |
| `gz` 또는 플러그인을 찾지 못합니다. | [설치와 환경 설정](../ros2.md)을 확인하고 A와 B 모두 같은 ROS 환경을 불러오세요. `gz sdf -k`는 파일 구조를 검사합니다. 플러그인 로딩 오류는 A의 서버 출력을 확인하세요. |
| 메시지 출력이 시작되지 않습니다. | `Ctrl+C`로 조회를 끝내고 `gz topic -l`로 `/world/lab/clock`을 찾으세요. 두 터미널이 같은 컴퓨터나 같은 컨테이너에 있고 `GZ_PARTITION` 값이 같은지 확인하세요. |
| 명령 뒤에도 각도가 그대로입니다. | 시계의 `sim`이 증가하는지 확인하세요. 일시정지 상태라면 위의 `pause: false` 요청을 보냅니다. 명령 토픽에 구독자가 생긴 뒤 목표를 다시 보내세요. |
| 화면이 뜨지 않거나 카메라 요청이 시간 초과됩니다. | 서버만 실행하면 GUI 서비스가 없습니다. 화면이 필요하면 서버를 종료하고 GUI 포함 명령으로 다시 시작하세요. |
| `Gazebo Sim` 창 안이 계속 비어 있고 `gz topic -l`에 `/world/lab/clock`이 없습니다. | 서버와 GUI를 함께 켤 때 시작 신호가 전달되지 않으면 둘 다 계속 기다립니다. A에서 프롬프트가 돌아올 때까지 `Ctrl+C`를 누르고 다시 실행하세요. 되풀이되면 A에서 서버만 켠 뒤 새 터미널에서 `gz sim -g`로 화면을 여세요. |
| 두 값이 번갈아 나옵니다. | 같은 토픽을 쓰는 서버가 둘인지 확인하세요. 이 실습에서 실행한 서버를 모두 종료하고 하나만 시작합니다. |

끝나면 터미널 A에서 `Ctrl+C`로 서버를 종료하세요.
[다음 장 · RViz](../07-rviz/README.md)에서는 로봇의 좌표계와 자세를 화면에 표시합니다.

공식 자료 · [Jetty 월드 구성](https://gazebosim.org/docs/jetty/sdf_worlds/) ·
[로봇 만들기](https://gazebosim.org/docs/jetty/building_robot/) ·
[GUI 조작](https://gazebosim.org/docs/jetty/gui/) ·
[SDFormat 1.10 관절](https://sdformat.org/spec?ver=1.10&elem=joint) ·
[JointPositionController](https://gazebosim.org/api/sim/10/classgz_1_1sim_1_1systems_1_1JointPositionController.html) ·
[JointStatePublisher](https://gazebosim.org/api/sim/10/classgz_1_1sim_1_1systems_1_1JointStatePublisher.html)
