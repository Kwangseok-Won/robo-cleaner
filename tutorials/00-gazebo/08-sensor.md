# 8 · 센서를 적었는데 왜 아무 소식이 없을까요?

[입문 과정 목차](README.md) · [앞 단원 · 목표 각도](07-goal.md) · [다음 과정 · MuJoCo, ROS 2, Gazebo 함께 쓰기](../00-together/README.md) · [용어 사전](../00-mujoco/words.md)

5단원에서 모터에 5N·m를 보냈더니 막대가 0.7472rad에 섰습니다. 모터가 0.2N·m만 냈다는 것은 그 각도로 계산해 알았습니다. 이번에는 관절에 토크를 재는 센서를 달아 직접 듣습니다. 그런데 파일에 센서를 적어도 아무 소식이 없고 오류도 나오지 않습니다. 까닭을 찾아 토크를 들은 다음, 마지막에는 아무도 설명해 주지 않은 월드를 열어 차를 움직입니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [bar.sdf](bar.sdf) | 5단원의 막대가 있는 월드입니다. 복사본에 센서를 적습니다. |
| [bar_sensor.sdf](bar_sensor.sdf) | 센서가 토크를 알리는 월드입니다. 3절에서 복사본과 비교합니다. |

터미널 세 개를 열고 터미널마다 `source tutorials/00-gazebo/gz.sh`를 실행하세요. 창 없이 하면 터미널 2는 쓰지 않습니다.

## 1. 관절에 토크 센서 적기

ROS 2 과정의 시뮬레이터는 모터가 실제로 낸 토크를 `/joint_states`의 `effort`에 담아 보냈습니다. Gazebo의 `joint_state`는 각도와 각속도만 알리므로(6단원), 토크를 들으려면 **토크 센서**(force_torque)를 달아야 합니다. MuJoCo에서는 센서를 `<sensor>` 한곳에 모아 적었지만, SDF에서는 잴 곳에 적습니다. 토크 센서는 관절 안에 들어갑니다.

**터미널 3**

```bash
cp tutorials/00-gazebo/bar.sdf logs/sensor.sdf
```

편집기에서 `logs/sensor.sdf`를 열고 58번째 줄, 즉 관절 `pivot`의 `</axis>`를 찾으세요. 그 아래에 다음 여덟 줄을 넣고 저장합니다.

```xml
        <!-- Tells the torque in the hinge on /torque_sensor -->
        <sensor name="torque" type="force_torque">
          <topic>/torque_sensor</topic>
          <update_rate>50</update_rate> <!-- times a second -->
          <force_torque>
            <measure_direction>parent_to_child</measure_direction>
          </force_torque>
        </sensor>
```

| 적은 것 | 뜻 |
| --- | --- |
| `type="force_torque"` | 관절이 전하는 힘(force)과 토크(torque)를 재는 종류입니다. |
| `<topic>` | 잰 값을 알릴 토픽입니다. |
| `<force_torque>` | 이 종류에만 있는 설정을 적는 곳입니다. |
| `<measure_direction>` | 부모 `base`가 자식 `arm`을 돌리는 토크를 잽니다. 적지 않으면 자식이 부모를 돌리는 토크를 재서 부호가 반대로 나옵니다. |

파일이 규칙에 맞는지 검사하세요(6단원). `Warning` 없이 `Valid.`만 나와야 합니다.

```bash
gz sdf -k logs/sensor.sdf
```

```text
Valid.
```

## 2. 센서의 소식 기다리기

7단원 끝에서 적은 예상은 5인가요, 0.2인가요? 서버와 창을 실행하고, 5단원처럼 모터에 5N·m를 한 번 보내 확인하세요.

**터미널 1**

```bash
gz sim -s logs/sensor.sdf
```

**터미널 2**

```bash
gz sim -g
```

주황색 띠를 두 번 클릭해 창을 키우세요.

**터미널 3**

```bash
gz topic -t /model/bar/joint/pivot/cmd_force -m gz.msgs.Double -p 'data: 5'
```

```bash
gz service -s /world/lab/control --req 'pause: false'
```

5초 뒤에 센서의 토픽을 듣습니다.

```bash
gz topic -e -t /torque_sensor -n 1
```

아무 수도 나오지 않고 기다리기만 합니다. `Ctrl+C`로 끝내세요. 왜 조용할까요? 6단원의 살펴보는 순서대로 하나씩 확인하고 표와 비교하세요.

| 단계 | 보이는 것 |
| --- | --- |
| 1. 터미널 1 | 아무것도 나오지 않았습니다. |
| 2. 시간 | `iterations`가 커지므로 시간은 흐릅니다. |
| 3. 토픽 | `gz topic -l`에 `/torque_sensor`가 없습니다. |
| 4. 모델 | 막대는 0.7472rad에 서 있습니다. |

3단계에서 드러났습니다. 파일에 적은 토픽으로 말하는 쪽이 없습니다.

창이 있으면 **Entity Tree**에서 `bar`와 `pivot`의 왼쪽에 있는 화살표를 차례로 클릭하세요. `pivot` 아래에 센서 `torque`가 있습니다. 센서는 월드에 있는데 말을 하지 않습니다.

## 3. 모자라는 세 줄 찾기

6단원에서 막대의 각도를 알린 것은 서버에 더한 플러그인이었습니다. 센서는 누가 읽어 줄까요? 토크가 들리는 월드 [bar_sensor.sdf](bar_sensor.sdf)에도 똑같은 센서가 적혀 있습니다. 복사본에 무엇이 모자라는지 `diff`로 찾으세요.

**터미널 3**

```bash
diff logs/sensor.sdf tutorials/00-gazebo/bar_sensor.sdf
```

```text
7a8,10
>     <!-- Without this plugin no force_torque sensor speaks. -->
>     <plugin filename="gz-sim-forcetorque-system"
>             name="gz::sim::systems::ForceTorque"/>
```

이 세 줄만 나오면 맞습니다. 복사본에는 플러그인 `ForceTorque`가 없습니다. 첫 줄의 설명은 이 플러그인이 없으면 `force_torque` 센서가 말하지 않는다는 뜻입니다.

`<sensor>`에는 무엇을 재서 어느 토픽으로 알릴지만 적습니다. 재서 알리는 일은 서버 안의 플러그인이 합니다. 벽에 온도계를 걸어 두어도 누가 읽어 주지 않으면 라디오에서 온도를 들을 수 없는 것과 같습니다.

```mermaid
flowchart TB
    paper[/"월드 파일의 sensor<br />무엇을 재서<br />어느 토픽으로 알릴지"/] --> plugin["서버 안의 플러그인<br />ForceTorque"]
    joint["관절 pivot"] -->|"토크 재기"| plugin
    plugin -->|"/torque_sensor"| look["터미널 3<br />토크를 듣는 명령"]
```

이런 플러그인을 **센서 플러그인**이라고 부르겠습니다. 모터는 관절 하나를 맡아서 모델 안에 적었지만, 센서 플러그인은 월드에 있는 같은 종류의 센서를 모두 맡으므로 모델 밖에 하나만 적습니다.

## 4. 센서 플러그인 더하기

`logs/sensor.sdf`의 7번째 줄, 즉 바닥을 넣는 `<include>` 아래에 세 줄을 넣고 저장하세요.

```xml
    <!-- Without this plugin no force_torque sensor speaks. -->
    <plugin filename="gz-sim-forcetorque-system"
            name="gz::sim::systems::ForceTorque"/>
```

3절의 `diff`를 다시 실행해 아무것도 나오지 않으면 맞게 고친 것입니다. 서버와 창을 모두 끝내고 서버부터 다시 실행하세요. 이제 `gz topic -l`에 `/torque_sensor`가 있습니다. 창에서 `torque`를 찾아 클릭하면 그 위 칸에 **Sensor Topic** 줄도 있습니다.

![센서 torque를 클릭한 두 창. 플러그인이 없는 왼쪽에는 Sensor Topic 줄이 없고, 플러그인을 더한 오른쪽에는 그 줄에 /torque_sensor가 나옵니다.](img/sensor-topic.png)

**센서를 적어도 그 센서를 읽어 알리는 플러그인이 월드에 없으면 아무 소식이 없습니다. 오류도 나오지 않습니다.** 다른 센서에도 종류에 따라 짝이 되는 플러그인이 있습니다.

| 재는 것 | 센서의 `type` | 플러그인의 `filename`과 이름 |
| --- | --- | --- |
| 힘과 토크 | `force_torque` | `gz-sim-forcetorque-system`, `ForceTorque` |
| 가속도와 각속도 | `imu` | `gz-sim-imu-system`, `Imu` |
| 닿은 곳과 미는 힘 | `contact` | `gz-sim-contact-system`, `Contact` |
| 카메라에 보이는 그림 | `camera` | `gz-sim-sensors-system`, `Sensors` |

`force_torque`는 관절 안에, 나머지 세 센서는 링크 안에 적습니다. 플러그인의 `name`에는 표의 이름 앞에 `gz::sim::systems::`를 붙입니다. `imu`와 `contact`의 예는 공식 문서의 [센서](https://gazebosim.org/docs/jetty/sensors/)에 있습니다. 그 글과 달리 `Physics` 같은 기본 플러그인은 적지 않아도 됩니다(6단원).

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하고 2절의 두 프로그램을 다시 실행하세요.

## 5. 보낸 토크와 실제 토크 비교하기

새 서버의 모터는 아직 토크를 받지 않았습니다. 잘리지 않는 0.1N·m부터 보냅니다. 얼마가 들려야 할까요?

**터미널 3**

```bash
gz topic -t /model/bar/joint/pivot/cmd_force -m gz.msgs.Double -p 'data: 0.1'
```

2절처럼 시간을 흐르게 하고, 5초 뒤에 센서를 들으세요.

```bash
gz topic -e -t /torque_sensor -n 1
```

끝의 일곱 줄입니다.

```text
force {
  x: -0.9999999999667718
  z: 2.7678961324116007
}
torque {
  y: 0.099999999992513314
}
```

관절의 축이 y이므로 `torque` 아래의 `y`를 읽습니다. 반올림해 0.1000N·m이면 맞습니다. `force`는 관절이 막대를 떠받치는 힘이고, 크기는 막대의 무게인 2.943N입니다. 막대와 함께 기운 x축과 z축으로 나눠 적어서 수가 두 개입니다.

이제 2절의 명령으로 5N·m를 보냅니다. 센서는 5와 0.2 가운데 무엇을 알릴까요? 5초 뒤에 다시 들으세요. 끝의 세 줄입니다.

```text
torque {
  y: 0.20000001412141882
}
```

반올림하면 5단원에서 계산한 0.2N·m입니다. **센서는 보낸 토크 대신, 관절이 막대를 실제로 돌리는 토크를 알립니다.** 움직이는 동안 감쇠가 막대를 늦추는 토크와, 운동 범위의 끝에서 막대를 막아 세우는 토크도 함께 잽니다. 모터가 낸 토크를 알려면 막대가 범위 안에서 멈춘 뒤에 읽으세요.

## 6. 시간을 멈추고 센서 듣기

막대가 서 있을 때 시간을 멈춥니다. 센서는 마지막 값 0.2를 되풀이할까요, 조용할까요?

**터미널 3**

```bash
gz service -s /world/lab/control --req 'pause: true'
```

센서를 다시 들으면 조용합니다. `Ctrl+C`로 끝내세요. 이번에는 플러그인이 있는데 왜 조용할까요? 살펴보는 순서로 2절과 다른 점을 찾아보세요.

| 조용한 까닭 | 2단계 · 시간 | 3단계 · 토픽 |
| --- | --- | --- |
| 센서 플러그인이 없음 | `iterations`가 커짐 | 말하는 쪽이 없음 |
| 시간이 멈춰 있음 | `paused: true`가 있음 | 말하는 쪽이 하나 있음 |

센서는 시간이 흐를 때만 잽니다. 파일을 의심하기 전에 시간부터 보세요.

터미널 1과 2의 프로그램을 끝내세요.

## 7. 처음 보는 월드에서 명령할 토픽 찾기

남이 만든 월드를 처음 열었을 때도 살펴보는 순서가 통할까요? Gazebo와 함께 설치된 월드 `diff_drive.sdf`를 읽지 않고 실행합니다. 이런 월드는 폴더를 빼고 파일의 이름만 적으면 됩니다.

**터미널 1**

```bash
gz sim -s diff_drive.sdf
```

창은 터미널 2에서 다시 열고 키웁니다. 순서대로 보면 터미널 1은 조용하고 시간은 멈춰 있습니다. 어떤 모델이 있는지 물어보세요(3단원).

**터미널 3**

```bash
gz model --list
```

```text
Requesting state for world [diff_drive]...

Available models:
    - ground_plane
    - vehicle_blue
    - vehicle_green
```

월드의 이름은 `diff_drive`이고, 땅(ground)과 파란 차, 초록 차(vehicle)가 있습니다. 파란 차에는 어떻게 명령할까요? `gz topic -l`에서 `vehicle_blue`가 든 이름을 찾으세요.

```text
/model/vehicle_blue/odometry
/model/vehicle_blue/tf
/model/vehicle_blue/cmd_vel
/model/vehicle_blue/enable
```

`cmd_force`(5단원)와 `cmd_pos`(7단원)처럼 `cmd`가 든 `cmd_vel`이 명령을 받을 것 같습니다. `vel`은 속도(velocity)이고, 나머지 세 토픽은 쓰지 않습니다. 듣는 쪽이 있는지 보세요.

```bash
gz topic -i -t /model/vehicle_blue/cmd_vel
```

```text
No publishers on topic [/model/vehicle_blue/cmd_vel]
Subscribers [Address, Message Type]:
  tcp://127.0.0.1:44067, gz.msgs.Twist
```

듣는 쪽이 있고 메시지 형식은 `gz.msgs.Twist`입니다. 어떤 필드가 있는지는 `gz msg`로 묻습니다.

```bash
gz msg --info=gz.msgs.Twist
```

```text
Name: gz.msgs.Twist
File: gz/msgs/twist.proto

message Twist {
  .gz.msgs.Header header = 1;
  .gz.msgs.Vector3d linear = 2;
  .gz.msgs.Vector3d angular = 3;
}
```

`linear`는 곧게 가는 속도(m/s), `angular`는 각속도(rad/s)이고, 필드마다 x, y, z 세 수(`Vector3d`)가 들어갑니다. `header`와 줄 끝의 번호는 쓰지 않습니다.

## 8. 파란 차에 속도를 보내고 간 거리 재기

차의 앞쪽은 +x입니다. `linear`의 x에 1m/s를 적어 한 번 보내고 5000스텝을 진행하세요. 서비스의 이름에는 이 월드의 이름을 적습니다.

**터미널 3**

```bash
gz topic -t /model/vehicle_blue/cmd_vel -m gz.msgs.Twist -p 'linear: {x: 1.0}'
```

```bash
gz service -s /world/diff_drive/control --req 'pause: true, multi_step: 5000'
```

막대의 월드에서는 5000스텝이 10초였습니다. 여기에서도 그럴까요? 10초쯤 기다린 뒤 `/stats`를 들으면 `iterations: 5000` 위쪽에 이렇게 나옵니다.

```text
sim_time {
  sec: 5
}
```

5초입니다. 시간 간격은 월드마다 다를 수 있고, 이 월드에서는 5 ÷ 5000 = 0.001초입니다. 1m/s로 5초를 간 차는 몇 m 앞에 있을까요? 출발할 때 x는 0이었습니다.

```bash
gz model -m vehicle_blue -p
```

```text
    [2.374750 2.000000 0.325000]
    [-0.000000 -0.000000 -0.000000]
```

첫째 수가 x입니다. 2.374750이면 맞습니다. 파일을 읽지 않고도 차를 움직였지만, 예상한 5m의 절반도 가지 못했습니다.

![5초 뒤의 창. 파란 차가 출발한 자리(검은 점선)에서 2.37m 앞에 있고, 5m 앞의 자리(붉은 점선)에는 훨씬 못 미칩니다.](img/sensor-car.png)

## 9. 차가 절반도 못 간 까닭 찾기

파란 차는 1초에 평균 몇 m를 갔을까요? 부탁한 속도를 줄인 것은 무엇일까요? 이 차의 플러그인은 `gz param`(7단원)에 답하지 않으므로 월드 파일을 읽어야 합니다. 500줄이 넘으니 모델 `vehicle_blue`의 끝에 있는 플러그인만 읽으세요. 복사본에서 까닭이 되는 줄을 고치고 8절처럼 속도를 보내, 차가 5초 동안 4m 넘게 가면 맞습니다.

**터미널 3**

```bash
cp /opt/ros/lyrical/opt/gz_sim_vendor/share/gz/gz-sim/worlds/diff_drive.sdf logs/car.sdf
```

<details>
<summary>풀이</summary>

2.374750 ÷ 5 = 0.475m/s입니다. 파란 차의 플러그인은 좌우 바퀴를 따로 돌려 차를 움직이는 `DiffDrive`이고, 그 안에 이런 줄이 있습니다.

```xml
        <max_linear_velocity>0.5</max_linear_velocity>
```

곧게 가는 속도의 한계가 0.5m/s입니다. 더 큰 속도를 보내면 `<effort>`를 넘는 토크처럼 말없이 잘립니다. `0.5`를 `1`로 고쳐 저장하고 서버와 창을 다시 실행합니다.

**터미널 1**

```bash
gz sim -s logs/car.sdf
```

8절의 두 명령을 보내고 10초 뒤에 물으면 x는 4.499500입니다. 5m가 되지 않는 것은 네 줄 위의 `<max_linear_acceleration>1</max_linear_acceleration>` 때문입니다. 속도가 1초마다 1m/s씩만 늘어나서, 1m/s가 될 때까지 첫 1초 동안에는 0.5m만 갑니다. 고치기 전의 평균이 한계인 0.5m/s에 못 미친 까닭도 같습니다.

</details>

마쳤으면 터미널 1과 2의 프로그램을 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 토크 센서(`force_torque`) | 관절이 전하는 힘과 토크를 재는 센서. 막대가 운동 범위 안에서 멈춰 있으면 잰 토크는 모터가 실제로 낸 토크와 같음 | 5를 보냈을 때의 0.2N·m |
| 센서 플러그인 | 월드에 적힌 센서를 읽어 토픽으로 알리는 플러그인. 같은 종류의 센서를 모두 맡으므로 월드에 하나만 적음 | 4절의 세 줄 |
| **Sensor Topic** | 창에서 센서가 말하는 토픽을 보여 주는 줄. 센서 플러그인이 없으면 나오지 않음 | 4절의 그림 |
| `cmd_vel` | 속도 명령을 듣는 토픽 | 파란 차 |
| `Twist` | 곧게 가는 속도와 각속도를 담는 메시지 형식 | 1m/s를 보낸 명령 |
| `gz msg --info=` | 메시지 형식에 어떤 필드가 있는지 보여 주는 명령 | 7절 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 1절의 `gz sdf -k`에 `Warning`과 `XML Element[sensor]`가 나옵니다. | 센서를 넣은 자리가 다릅니다. `child of element[axis]`이면 `</axis>` 위에, `child of element[model]`이면 `</joint>` 아래에 있습니다. `</axis>`와 `</joint>` 사이로 옮기세요. |
| 2절의 **Entity Tree**에서 `pivot`을 펼쳐도 `torque`가 보이지 않습니다. | 창이 작아 목록의 끝이 가려졌습니다. 창의 오른쪽 끝에 있는 회색 스크롤 막대를 아래로 끌어내리세요. |
| 3절의 `diff`에 센서의 줄도 나옵니다. | 1절에서 파일을 저장하지 않았거나 옮겨 적은 줄이 다릅니다. 고쳐서 저장하세요. |
| 플러그인을 넣었는데 `/torque_sensor`가 여전히 없고, 터미널 1에는 아무것도 없습니다. | 저장하지 않았거나 서버를 다시 실행하지 않았습니다. |
| 서버가 끝나고 `XML_ERROR_MISMATCHED_ELEMENT`와 `name=plugin`이 나옵니다. | `diff`의 출력에서 `>`까지 옮겼거나 끝의 `/>`가 빠졌습니다. 4절의 세 줄을 다시 옮기세요. |
| 터미널 1에 `[error]`와 `must be a joint`가 나옵니다. | 센서를 `<link>` 안에 넣었습니다. 관절 `pivot` 안으로 옮기세요. |
| 5절에서 센서를 들어도 조용합니다. `gz topic -l`에는 `/torque_sensor`가 있습니다. | 시간이 멈춰 있습니다. `'pause: false'`를 부탁하고 다시 들으세요. 까닭은 6절에 있습니다. |
| 5절에서 `torque`의 `{ }` 안이 비어 있습니다. | 새 서버에 토크를 보내지 않았습니다. 메시지에는 0이 적히지 않습니다(2단원). |
| 5절에서 센서의 수가 들을 때마다 다릅니다. | 막대가 아직 움직이고 있습니다. 몇 초 뒤에 다시 들으세요. |
| 센서가 −0.1000을 알립니다. | `<measure_direction>` 줄이 빠졌습니다. |
| 8절에서 기다려도 `/stats`의 `iterations`가 5000이 되지 않습니다. `gz model`이 `[lab]`이라고 답하기도 합니다. | 막대의 서버가 남아 있고, `/stats`에는 먼저 실행한 서버만 시간을 알립니다. 월드의 이름이 달라서 이번에는 오류도 없습니다. `pgrep -af gz-sim`으로 찾아 끝내고, 차의 서버도 다시 실행하세요. |
| `No service providers on service [/world/lab/control]` | 이 월드의 이름은 `diff_drive`입니다. 서비스의 이름에서 `lab`을 고치세요. |
| `--info: 1 required TEXT missing` | `--info` 뒤에 `=`가 빠졌습니다. |
| `Expected "{", found "x"` | `x: 1.0`을 감싼 안쪽의 `{ }`가 빠졌습니다. |
| 속도를 보내는 명령이 3초쯤 걸리고 차가 움직이지 않습니다. | 듣는 쪽이 없습니다. 토픽의 이름과 `gz.msgs.Twist`를 확인하세요. |
| x가 2.374750보다 작고, 다시 물으면 커집니다. | 스텝이 아직 진행되고 있습니다. 두 번 이어서 같은 수가 나올 때까지 기다리세요. |
| 9절에서 고쳤는데 x가 여전히 2.374750입니다. | 저장하지 않았거나, 원래 `diff_drive.sdf`를 실행했거나, 초록 차에 있는 같은 줄을 고쳤습니다. 파일에서 먼저 나오는 줄이 파란 차의 것입니다. |
| 9절에서 x가 조금만 늘어 2.4와 2.5 사이입니다. | 속도(velocity) 대신 가속도(acceleration)의 한계를 고쳤습니다. |

## 확인하고 넘어가기

1. 친구의 월드에 `imu` 센서가 있고 `gz sdf -k`는 `Valid.`라고 답합니다. 그런데 `gz topic -l`에 센서의 토픽이 없습니다. 파일에서 무엇을 확인할까요?
2. 5절의 월드에서 모터를 끄고 막대가 늘어져 멈추면, 센서의 `torque`와 `force`는 얼마일까요?
3. 7단원의 `bar_goal.sdf`에 이 센서와 플러그인을 더하고 목표 0.9rad를 보냅니다. 막대가 멈춘 뒤 센서는 얼마를 알릴까요? (7단원)
4. 8절의 차에 속도를 보낸 명령은 이미 끝났습니다. 5000스텝을 더 진행하면 차는 그 자리에 서 있을까요? 세우려면 무엇을 보내야 할까요? (5단원)

<details>
<summary>답</summary>

1. `<world>` 안에 `gz-sim-imu-system` 플러그인이 있는지 봅니다. 센서만 적어도 파일의 규칙에는 맞지만, 읽어서 알리는 쪽이 없습니다.
2. `torque`는 0에 아주 가까운 수이고, `force`의 `z`는 막대의 무게인 2.943N입니다. 막대가 기울지 않아서 `x`도 거의 0입니다.
3. 0.2N·m입니다. 제어기가 더 큰 토크로 밀려고 해도 `<effort>`에서 잘립니다. 막대는 0.7472rad에 서 있습니다.
4. 계속 갑니다. 이 차의 플러그인도 마지막 명령을 기억합니다. `'linear: {x: 0}'`을 보내면 0.5초에 걸쳐 멈춥니다.

</details>

이제 모터가 실제로 낸 토크를 센서로 읽고, 처음 보는 월드에서도 명령을 듣는 토픽을 찾아 모델을 움직일 수 있습니다.

## 다음에 읽을 과정

[MuJoCo, ROS 2, Gazebo 함께 쓰기](../00-together/README.md)로 이어 가세요. ROS 2 과정의 제어기를 한 글자도 고치지 않고 Gazebo의 막대에 연결합니다. 그 과정까지 마치면 다음 세 장에서 읽고 싶은 것을 고르세요.

| 읽을 곳 | 새로 볼 것 |
| --- | --- |
| [06 · Gazebo](../06-gazebo/README.md) | 토크 대신 각속도를 정하는 제어기로 막대를 목표 각도에 오차 없이 세웁니다. |
| [07 · RViz2](../07-rviz/README.md) | RViz2 과정의 1, 3, 4단원을 짧게 줄인 글입니다. 손으로 보낸 각도가 어느 토픽을 거쳐 화면에 그려지는지 되짚습니다. |
| [08 · Gazebo와 RViz2 연결](../08-bridge/README.md) | Gazebo의 막대를 RViz2의 창에서 봅니다. |

6장의 터미널은 `gz.sh`로 준비해도 됩니다. `/world/lab/control`에 보내는 여러 줄짜리 `gz service`는 2단원의 짧은 명령과 같은 일을 하고, 따옴표 안의 쉼표는 없어도 됩니다. 맨 먼저 나오는 `/gui/move_to/pose`는 창의 시점을 막대 앞으로 옮기는 부탁입니다.

6장과 8장에는 이 과정에 없던 말도 나옵니다. Gazebo Transport는 `gz topic`의 메시지가 오가는 방법이고, `GZ_PARTITION`은 ROS 2의 `ROS_DOMAIN_ID`에 해당하는 환경 변수이며, JSON은 값에 이름을 붙여 적는 표기법입니다.

더 찾아볼 곳은 다음과 같습니다.

| 찾는 것 | 볼 곳 |
| --- | --- |
| 태그의 뜻과 기본값 | [SDF 1.12 명세](https://sdformat.org/spec/1.12/) |
| 플러그인의 이름과 설정 | [플러그인 목록](https://gazebosim.org/api/sim/10/namespacegz_1_1sim_1_1systems.html) |
| 실행해 볼 월드 | 9절에서 복사한 파일이 있던 폴더. 월드가 130개쯤 있고, 절반이 넘는 파일의 위쪽에 해 볼 명령이 적혀 있습니다. 인터넷이 있어야 열리는 것도 있습니다. |

**이 과정에서 다루지 않은 것** · 다음 것들은 함께 쓰기 과정과 6–8장에도 필요하지 않습니다. 삼각형으로 만든 모양인 [메시](https://sdformat.org/spec/1.12/geometry/), 모델을 내려받는 [Fuel](https://gazebosim.org/docs/jetty/fuel_insert/), `model://`로 부르는 [모델 폴더를 찾는 순서](https://gazebosim.org/api/sim/10/resources.html), [조명](https://sdformat.org/spec/1.12/light/), [카메라, 빛으로 거리를 재는 라이다, 잰 값에 섞는 노이즈](https://sdformat.org/spec/1.12/sensor/), 실행 중인 월드에 [URDF 로봇 넣기](https://gazebosim.org/docs/jetty/spawn_urdf/), 플러그인을 [C++로 만들기](https://gazebosim.org/api/sim/10/createsystemplugins.html)입니다.

마지막으로 하나를 예상해 보세요. `bar.sdf`의 서버를 실행해 시간을 흐르게 하고, `gz topic` 대신 `ros2 topic pub`으로 같은 토픽 `/model/bar/joint/pivot/cmd_force`에 0.1을 보냅니다. 막대는 0.3467rad까지 올라갈까요? 예상을 적어 두세요. [함께 쓰기 과정의 1단원](../00-together/01-bridge.md)에서 확인합니다.
