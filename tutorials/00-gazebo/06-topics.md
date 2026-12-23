# 6 · 막대의 각도는 누가 알려 줄까요?

[입문 과정 목차](README.md) · [앞 단원 · 토크 보내기](05-torque.md) · [다음 단원 · 목표 각도](07-goal.md) · [용어 사전](../00-mujoco/words.md)

5단원에서는 막대의 각도를 알고 싶을 때마다 `gz model`로 물었습니다. ROS 2 과정의 제어기는 묻지 않고, 시뮬레이터가 1초에 50번씩 알려 주는 각도를 들었습니다. Gazebo에서도 누군가 각도를 계속 알려 주고 있을까요? 누구인지 찾은 뒤 일부러 조용하게 만들고, 월드가 조용한 까닭을 찾는 순서를 정합니다. 마지막에는 세 군데가 틀린 월드를 그 순서대로 고칩니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [bar.sdf](bar.sdf) | 5단원의 막대가 있는 월드입니다. |
| [broken.sdf](broken.sdf) | `bar.sdf`를 세 군데 틀리게 적은 월드입니다. 8절에서 고칩니다. |

터미널 세 개를 열고 터미널마다 `source tutorials/00-gazebo/gz.sh`를 실행하세요. 창 없이 하면 터미널 2는 쓰지 않고, 결과는 터미널 3의 숫자로 봅니다.

## 1. 막대를 세워 두고 토픽 찾기

각도가 0이면 메시지에 적히지 않으므로(2단원), 5단원처럼 막대를 0.1N·m로 밀어 0.3467rad에 세워 둡니다.

**터미널 1**

```bash
gz sim -s tutorials/00-gazebo/bar.sdf
```

**터미널 2**

```bash
gz sim -g
```

주황색 띠를 두 번 클릭해 창을 키우세요.

**터미널 3**

```bash
gz topic -t /model/bar/joint/pivot/cmd_force -m gz.msgs.Double -p 'data: 0.1'
```

```bash
gz service -s /world/lab/control --req 'pause: false'
```

`data: true`가 나오고, 막대가 왼쪽으로 올라가 5초쯤 뒤에 멈춥니다. 시간은 계속 흐르게 두세요.

`ros2 topic list`처럼 토픽의 이름을 보여 주는 표시는 `-l`(list)입니다. 막대의 것으로 보이는 이름을 모두 찾아보세요.

**터미널 3**

```bash
gz topic -l
```

```text
/clock
/gazebo/resource_paths
/stats
/world/lab/clock
/world/lab/dynamic_pose/info
/world/lab/model/bar/joint_state
/world/lab/pose/info
/world/lab/scene/deletion
/world/lab/scene/info
/world/lab/state
/world/lab/stats
/model/bar/joint/pivot/cmd_force
/world/lab/light_config
/world/lab/material_color
```

이름은 14개이고, 창을 열었다면 `/gui/`로 시작하는 세 개가 더 있습니다. `bar`가 든 두 개가 보이면 맞습니다.

하나는 조금 전에 토크를 보낸 토픽입니다. 다른 하나인 `/world/lab/model/bar/joint_state`는 월드 `lab`에 있는 모델 `bar`의 관절(joint) 상태(state)라는 뜻이니, 각도가 들어 있을 것 같습니다. 앞으로 `cmd_force`와 `joint_state`로 줄여 적겠습니다.

## 2. 누가 말하고 누가 듣는지 보기

지금 두 토픽에 말하는 쪽과 듣는 쪽은 몇씩 있을까요? 빈칸에 적으세요.

| 토픽 | 말하는 쪽 | 듣는 쪽 |
| --- | --- | --- |
| `cmd_force` | | |
| `joint_state` | | |

`ros2 topic info`처럼 양쪽을 보여 주는 표시는 `-i`(info)입니다. 토픽은 5단원에서처럼 `-t` 뒤에 적습니다.

**터미널 3**

```bash
gz topic -i -t /model/bar/joint/pivot/cmd_force
```

```text
No publishers on topic [/model/bar/joint/pivot/cmd_force]
Subscribers [Address, Message Type]:
  tcp://127.0.0.1:35695, gz.msgs.Double
```

```bash
gz topic -i -t /world/lab/model/bar/joint_state
```

```text
Publishers [Address, Message Type]:
  tcp://127.0.0.1:35695, gz.msgs.Model
No subscribers on topic [/world/lab/model/bar/joint_state]
```

`Publishers` 아래에는 말하는 쪽이, `Subscribers` 아래에는 듣는 쪽이 한 줄씩 나옵니다. 줄에는 프로그램의 주소와 메시지 형식이 있고, 주소의 끝 수는 실행할 때마다 다릅니다.

`cmd_force`는 0과 1입니다. 0.1을 보낸 명령은 이미 끝났고, 서버 안의 모터가 다음 토크를 기다리며 듣고 있습니다. `joint_state`는 1과 0입니다. 듣는 프로그램이 없어도 말하는 쪽은 있습니다. 주소가 모터의 것과 같으니, 말하는 쪽도 터미널 1의 서버입니다.

## 3. 메시지에서 각도 찾기

서버가 정말 각도를 말하는지 메시지 하나를 들어 봅시다. 2단원에서 `/stats`를 듣던 명령에 토픽만 바꿔 적습니다. `-e`(echo)는 들으라는, `-n 1`은 하나만 받고 끝내라는 표시입니다. 40줄 가까이 나옵니다. 각도는 어느 줄에 있을까요?

**터미널 3**

```bash
gz topic -e -t /world/lab/model/bar/joint_state -n 1
```

끝의 열한 줄만 옮겼습니다.

```text
  axis1 {
    xyz {
      y: 1
    }
    limit_lower: -1
    limit_upper: 1
    damping: 0.02
    position: 0.34669289161626443
    velocity: 1.491527567631625e-12
  }
}
```

`position`이 0.3467로 반올림되면 맞습니다. 5단원에서 `gz model`로 읽던 그 각도(rad)입니다. 위쪽에 두 번 나오는 `position`은 모델과 관절의 위치이고, 각도는 축(axis)의 값을 모은 `axis1` 안에 있습니다. `velocity`는 각속도이고, `e-12`처럼 끝나면 거의 0입니다. 메시지 맨 앞의 `stamp`는 이 각도를 잰 시뮬레이션 시간입니다.

지금까지 쓴 명령은 ROS 2의 명령과 이렇게 짝을 이룹니다.

| 하고 싶은 일 | ROS 2 | Gazebo |
| --- | --- | --- |
| 이름 보기 | `ros2 topic list` | `gz topic -l` |
| 양쪽 보기 | `ros2 topic info 토픽` | `gz topic -i -t 토픽` |
| 하나 듣기 | `ros2 topic echo 토픽 형식 --once` | `gz topic -e -t 토픽 -n 1` |
| 보내기 | `ros2 topic pub 토픽 형식 '{data: 0.1}'` | `gz topic -t 토픽 -m 형식 -p 'data: 0.1'` |

보내는 방법은 조금 다릅니다. `ros2 topic pub`은 끝낼 때까지 1초마다 되풀이해서 보내고, `gz topic -p`는 한 번 보내고 끝납니다.

## 4. 각도를 말하게 하는 줄 읽기

서버가 각도를 말하게 하는 것은 5단원에서 미뤄 둔 플러그인입니다. [bar.sdf](bar.sdf)에서 모터 `ApplyJointForce`의 아래, 66번째 줄부터 읽으세요.

```xml
      <!-- Tells the angle on /world/lab/model/bar/joint_state -->
      <plugin filename="gz-sim-joint-state-publisher-system"
              name="gz::sim::systems::JointStatePublisher">
        <joint_name>pivot</joint_name>
        <update_rate>50</update_rate> <!-- times a second -->
      </plugin>
```

`JointStatePublisher`는 '관절의 상태를 발행하는 것'이라는 뜻입니다. `<joint_name>`에 적은 관절의 각도와 각속도를 시뮬레이션 시간 1초에 `<update_rate>`번, 여기서는 50번 알립니다. 그림으로 그리면 이렇습니다.

```mermaid
flowchart TB
    hand["터미널 3<br />토크를 보내는 명령"] -->|"cmd_force"| motor["서버 안의 모터<br />ApplyJointForce"]
    motor -->|"밀기"| bar["막대"]
    bar -->|"각도 재기"| teller["서버 안의 플러그인<br />JointStatePublisher"]
    teller -->|"joint_state"| look["터미널 3<br />각도를 듣는 명령"]
```

## 5. 여섯 줄을 지우고 막대 밀기

서버는 각도를 이미 알고 있는데 이 여섯 줄이 꼭 있어야 할까요? 5단원 끝에서 적은 예상을 다시 보고, 여섯 줄을 지운 월드에서 막대를 밀면 어떻게 될지 고르세요.

- 달라지는 것이 없습니다.
- 막대가 올라가지 않습니다.
- 막대는 올라가지만 각도가 들리지 않습니다.

터미널 1과 2에서 `Ctrl+C`를 누르고 복사본을 만드세요.

**터미널 3**

```bash
cp tutorials/00-gazebo/bar.sdf logs/bar.sdf
```

편집기에서 `logs/bar.sdf`의 66–71번째 줄, 즉 4절에서 읽은 여섯 줄을 지우고 저장한 뒤 서버를 실행합니다.

**터미널 1**

```bash
gz sim -s logs/bar.sdf
```

터미널 1은 이번에도 조용합니다. 새 서버는 앞의 서버가 받은 토크를 모르므로, 1절처럼 창을 열고 토크를 보낸 뒤 시간을 흐르게 하세요. 5초 뒤에 각도를 묻습니다.

**터미널 3**

```bash
gz model -m bar -l arm
```

끝의 두 줄입니다.

```text
    [0.000000 0.000000 0.000000]
    [0.000000 0.346692 0.000000]
```

막대는 똑같이 0.3467rad까지 올라갔습니다. 이제 `gz topic -l`을 다시 실행하세요. `joint_state`가 없습니다. 3절의 명령으로 들으면 오류도 없이 기다리기만 하니 `Ctrl+C`로 끝내세요.

**막대의 각도는 월드 파일에 적은 플러그인 `JointStatePublisher`가 토픽으로 계속 알려 줍니다. 이 플러그인이 없으면 서버는 각도를 알고 있어도 `joint_state`로 말하지 않습니다.**

창이 있으면 **Entity Tree**에서 `bar`를, 그 위 칸에서 **System Plugin Info**를 차례로 클릭하세요. 서버가 이 모델에 실제로 붙인 플러그인만 나옵니다.

![두 창의 막대는 똑같이 기울어 서 있습니다. System Plugin Info 아래에 bar.sdf의 창은 ApplyJointForce와 JointStatePublisher를, 여섯 줄을 지운 창은 ApplyJointForce만 보여 줍니다.](img/topics-plugins.png)

그러면 `gz model`에는 누가 답했을까요? 링크의 위치와 방향을 창과 `gz model`에 알려 주는 플러그인 `SceneBroadcaster`입니다. 물리 엔진(2단원)으로 움직임을 계산하는 `Physics`, 모델을 넣거나 빼는 `UserCommands`와 함께, 적지 않아도 Gazebo가 모든 월드에 더합니다. [6장](../06-gazebo/README.md)과 [공식 문서](https://gazebosim.org/docs/jetty/sdf_worlds/)의 파일처럼 직접 적어도 결과는 같습니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 6절부터 이어도 됩니다. 터미널을 새로 열면 `source`부터 하세요.

## 6. 플러그인의 이름을 한 글자 틀리게 적기

줄은 있는데 이름이 한 글자 틀리면 어떨까요? 5절의 `cp` 명령으로 복사본을 새로 만들어 편집기에서 다시 열고, 68번째 줄의 `systems`를 `Systems`로 고쳐 저장하세요. 창, 파일을 검사하는 명령, 터미널 1 가운데 어디에서 오류가 나올까요? 파일부터 검사합니다.

**터미널 3**

```bash
gz sdf -k logs/bar.sdf
```

```text
Valid.
```

`-k`(check)는 파일이 SDF의 규칙에 맞는지 봅니다. 맞다(valid)고 하지만 플러그인의 이름은 확인하지 않습니다. 태그의 철자가 틀려도 `Valid.`는 나오는데, 그때는 그 위에 `Warning`이 나옵니다. 이제 터미널 1과 2의 프로그램을 끝내고 서버부터 다시 실행하세요.

**터미널 1**

```bash
gz sim -s logs/bar.sdf
```

```text
(2026-12-22 23:54:03.301) [error] [SystemLoader.cc:213] Failed to load system plugin: (Reason: library does not contain requested plugin)
- Requested plugin name: [gz::sim::Systems::JointStatePublisher]
- Requested library name: [gz-sim-joint-state-publisher-system]
- Resolved library path: [/opt/ros/lyrical/opt/gz_sim_vendor/lib/gz-sim-10/plugins/libgz-sim-joint-state-publisher-system.so]
- Detected Plugins:
  - gz::sim::v10::systems::JointStatePublisher

    aliases:
      gz::sim::systems::JointStatePublisher
```

이번에는 터미널 1에 오류가 나왔습니다. 세 군데만 읽으세요.

| 보이는 것 | 뜻 |
| --- | --- |
| `[error]`, `Failed to load system plugin` | 플러그인을 불러오지 못했습니다. |
| `Requested plugin name` | 파일에 적은 이름입니다. |
| `aliases` 아래의 마지막 줄 | 적어야 할 이름입니다. |

두 이름을 비교하면 `S`가 다릅니다. 서버는 5절처럼 플러그인 하나가 없는 채로 계속 실행 중입니다. 창을 열어도 막대는 멀쩡하게 보이고 오류는 나오지 않습니다. **무엇이 틀렸는지는 터미널 1만 말해 줍니다.**

`systems`로 되돌려 저장하고 서버와 창을 다시 실행하세요. 터미널 1이 조용하고 `gz topic -l`에 `joint_state`가 돌아오면 고친 것입니다.

## 7. 살펴보는 순서 정하기

5절의 고장은 토픽의 이름에서, 6절의 고장은 터미널 1에서 드러났고, 창은 두 번 모두 멀쩡해 보였습니다. 앞으로 막대가 움직이지 않거나 각도가 들리지 않으면 네 단계로 까닭을 찾습니다. 이 차례를 **살펴보는 순서**라고 부르겠습니다.

1. **터미널 1** · 서버가 적은 것이 있으면 아래 표에서 뜻을 찾습니다.
2. **시간** · `gz topic -e -t /stats -n 1`을 두 번 실행합니다. `paused: true`가 있으면 시간이 멈춰 있으니 흐르게 합니다. 그 줄이 없고 `iterations`가 커지면 흐르고 있습니다.
3. **토픽** · `gz topic -l`에 쓰려는 이름이 있는지 봅니다. 서버를 막 실행했다면 이름이 모자랄 수 있으니 3초 뒤에 한 번 더 봅니다. `gz topic -i -t`로 보면 토크를 보낼 토픽에는 듣는 쪽이, 각도를 들을 토픽에는 말하는 쪽이 있어야 합니다.
4. **모델** · `gz model -m bar -l arm`의 질량과 각도가 생각한 값인지 봅니다.

하나를 고치면 서버와 창을 다시 실행하고 1단계부터 다시 봅니다.

| 터미널 1 | 뜻 |
| --- | --- |
| 서버가 끝나 있고, 대개 `Error Code`가 있음 | 파일을 불러오지 못해 월드가 없습니다. |
| 서버는 실행 중이고 `[error]`가 있음 | 플러그인, 관절, 센서 가운데 하나가 일하지 않거나, 앞에서 실행한 서버가 남아 있습니다. |
| `Warning`이 있음 | Gazebo가 파일의 한 줄을 무시했거나, 적힌 값이 이상합니다. `:L` 뒤의 수가 줄 번호입니다. |

터미널 1이 조용해도 파일이 틀릴 수 있습니다. 한 곳씩 틀리게 적은 월드 55개를 시험했더니, 21개에서는 터미널 1에 아무것도 나오지 않았습니다.

시간이 멈추면 `joint_state`는 몇 번째 스텝에서 멈췄는지에 따라 같은 메시지를 되풀이하거나 아무 말도 하지 않습니다. `/stats`는 언제나 답합니다. 그래서 토픽보다 시간을 먼저 봅니다.

## 8. 세 군데가 틀린 월드 고치기

`broken.sdf`도 창에서는 멀쩡해 보입니다. 복사본을 고쳐, 0.1N·m를 보내면 `joint_state`로 0.3467이 들리게 하세요. 세 군데는 살펴보는 순서의 서로 다른 단계에서 드러납니다. `diff`로 `bar.sdf`와 비교하는 것은 다 고친 뒤로 미루세요. 먼저 터미널 1과 2의 프로그램을 끝냅니다.

**터미널 3**

```bash
cp tutorials/00-gazebo/broken.sdf logs/broken.sdf
```

**터미널 1**

```bash
gz sim -s logs/broken.sdf
```

<details>
<summary>풀이</summary>

| 단계 | 보이는 것 | 고칠 곳 |
| --- | --- | --- |
| 1 | `[error]`가 있고, 파일에 적은 이름에 `Systems`가 들어 있습니다. | 69번째 줄의 `Systems`를 `systems`로 |
| 2 | 시간을 흐르게 하면 `iterations`가 커집니다. | 없음 |
| 3 | `cmd_force`의 이름에 `pivot` 대신 `pivto`가 있습니다. | 65번째 줄의 `pivto`를 `pivot`으로 |
| 4 | `Mass (kg)`가 3.000000입니다. | 29번째 줄의 `3`을 `0.3`으로 |

세 곳을 모두 고치고 서버를 다시 실행해 0.3467이 들리면, `diff`에는 첫 줄의 설명만 남습니다.

**터미널 3**

```bash
diff tutorials/00-gazebo/bar.sdf logs/broken.sdf
```

```text
0a1
> <!-- Something is wrong here. Find it with the routine of lesson 6. -->
```

</details>

마쳤으면 터미널 1과 2의 프로그램을 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 살펴보는 순서 | 움직이지 않거나 조용한 월드에서 까닭을 찾는 네 단계. 터미널 1, 시간, 토픽, 모델 | 7절 |
| `gz topic`의 `-l`, `-i`, `-e`, `-n` | 토픽의 이름 보기, 말하는 쪽(Publishers)과 듣는 쪽(Subscribers) 보기, 듣기, 듣고 끝낼 메시지의 수 | 3절의 표 |
| `joint_state` | 관절의 각도와 각속도를 알리는 토픽. 플러그인에 `<topic>`으로 다른 이름을 적지 않으면 그 앞에 월드와 모델의 이름이 들어감 | 3절의 `position` |
| `JointStatePublisher` | 관절의 상태를 토픽으로 알리는 플러그인. `<update_rate>`는 시뮬레이션 시간 1초에 알리는 횟수 | 4절의 여섯 줄 |
| **System Plugin Info** | 창에서 고른 모델에 붙은 플러그인을 보여 주는 줄 | 5절의 그림 |
| `Physics`, `SceneBroadcaster`, `UserCommands` | 적지 않아도 Gazebo가 모든 월드에 더하는 플러그인 | 5절의 끝 |
| `gz sdf -k` | 파일이 SDF의 규칙에 맞는지 검사하는 명령. `Warning` 없이 `Valid.`만 나와야 함. 플러그인의 이름은 확인하지 않음 | `Valid.` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 3절에서 메시지가 나오지 않고 기다리기만 합니다. | 시간이 멈춰 있습니다. `Ctrl+C`로 끝내고 `'pause: false'`를 부탁한 뒤 다시 들으세요. 토픽의 이름이 틀려도 이렇게 기다립니다. |
| 3절의 `axis1` 안에 `position` 줄이 없습니다. | 막대가 정확히 0rad에 있습니다. 토크를 보냈는지, 시간이 흐르는지 보세요. |
| 3절의 `position`이 0.3467로 반올림되지 않고 들을 때마다 다릅니다. | 막대가 아직 흔들리고 있습니다. 몇 초 뒤에 다시 들으세요. |
| `gz topic -l`에 아무것도 나오지 않거나 이름이 모자랍니다. | 서버가 끝났거나 막 실행되었습니다. 터미널 1을 확인하고 3초 뒤에 한 번 더 실행하세요. |
| `--info requires --topic`, `--echo requires --topic` | `-t`를 빠뜨렸습니다. ROS 2와 달리 토픽 앞에 `-t`를 적습니다. |
| `No publishers on topic`과 `No subscribers on topic`이 함께 나옵니다. | 아무도 쓰지 않는 이름입니다. 대괄호 안의 이름을 `gz topic -l`의 이름과 비교하세요. |
| 5절에서 여섯 줄을 지웠는데 `joint_state`가 그대로 나옵니다. | 저장하지 않았거나 원래 `bar.sdf`를 실행했습니다. |
| 5절에서 각도가 0입니다. | 새 서버에 토크를 보내지 않았거나 시간이 멈춰 있습니다. 보내는 명령이 3초쯤 걸렸다면 모터의 줄을 지운 것이니 다시 복사하세요. |
| 5절에서 `Error Code`가 나오고 서버가 끝납니다. | 여섯 줄보다 덜 지웠거나 더 지워서 태그의 짝이 맞지 않습니다. 다시 복사해 66–71번째 줄만 지우세요. |
| 6절에서 터미널 1에 아무것도 나오지 않습니다. | 고친 파일을 저장하지 않았거나 서버를 다시 실행하지 않았습니다. |
| 6절의 `Requested plugin name`에 `ApplyJointForce`가 있습니다. | 모터의 줄을 고쳤습니다. 다시 복사해 68번째 줄을 고치세요. |
| 6절에서 `Could not find shared library`가 나옵니다. | `name` 대신 그 위의 `filename`을 고쳤습니다. 다시 복사해 68번째 줄을 고치세요. |
| 창에 **System Plugin Info**가 없거나 그 아래에 `Physics`가 나옵니다. | `bar`가 선택되어 있지 않습니다. **Entity Tree**에서 `bar`를 클릭하세요. 줄의 차례는 창을 열 때마다 다르니 이름으로 찾으세요. |
| 터미널 1에 `Another world of the same name is running`이 나오거나, 2절에서 `Subscribers` 아래에 줄이 두 개입니다. | 앞에서 실행한 서버가 남아 있어 두 서버가 함께 말하고 듣습니다. 두 서버를 모두 끝내고 하나만 다시 실행하세요. 찾는 방법은 2단원의 같은 표에 있습니다. |
| 8절에서 토크를 보내는 명령이 3초쯤 걸리고 막대가 움직이지 않습니다. | 듣는 쪽이 없는 토픽으로 보냈습니다. 살펴보는 순서의 3단계를 보세요. |
| 8절의 막대가 0.02–0.05rad에서 오래 흔들립니다. | 한 군데가 남았습니다. 살펴보는 순서의 4단계를 보세요. |

## 확인하고 넘어가기

1. `gz topic -l`에 `cmd_force`가 나왔습니다. 누군가 토크를 보내고 있다는 뜻일까요?
2. `bar.sdf`의 복사본에서 `ApplyJointForce`를 지우고 0.1N·m를 보냅니다. 막대와 `joint_state`의 메시지는 어떻게 될까요?
3. 창을 열어 둔 채 `gz topic -i -t /world/lab/state`를 실행하면 말하는 쪽과 듣는 쪽이 하나씩 나옵니다. 각각 어느 프로그램일까요?
4. 창에서 빈 하늘을 클릭하고 **System Plugin Info**를 펼치면 월드에 붙은 플러그인 세 개가 나옵니다. `bar.sdf`에 적지 않은 것이 왜 있을까요?
5. `joint_state`의 `position`이 들을 때마다 0.3467입니다. 막대가 서 있는 것인지 시간이 멈춘 것인지 이 메시지만으로 가릴 수 있을까요? (ROS 2 과정 6단원)

<details>
<summary>답</summary>

1. 아닙니다. 듣는 쪽만 있어도 이름이 나옵니다. `gz topic -i -t`로 `Publishers` 아래에 줄이 있는지 봐야 합니다.
2. 토크를 듣는 쪽이 없어서 막대는 늘어져 있습니다. 메시지는 계속 오지만, 각도가 0이라 `axis1` 안에 `position` 줄이 없습니다.
3. 말하는 쪽은 서버이고 듣는 쪽은 창입니다. 창은 서버가 이 토픽으로 알려 주는 것을 듣고 그립니다. 창을 닫으면 듣는 쪽이 없어집니다.
4. `Physics`, `SceneBroadcaster`, `UserCommands`는 적지 않아도 Gazebo가 모든 월드에 더합니다. 1단원의 공이 떨어지고 창에 보인 것도 `Physics`와 `SceneBroadcaster`가 있었기 때문입니다.
5. 있습니다. 메시지를 두 번 듣고 맨 앞의 `stamp`를 비교합니다. 커지면 막대가 서 있는 것이고, 그대로이면 시간이 멈춘 것입니다. `tf2_echo`에서 `At time`을 보던 것과 같습니다.

</details>

이제 토픽으로 누가 말하고 듣는지 보고, 조용한 월드의 고장을 순서대로 찾을 수 있습니다. 지금까지는 토크를 보내고 막대가 어디에 서는지 지켜봤습니다. 다음 단원에서는 월드에 제어기를 넣고 목표 각도를 보냅니다. ROS 2 과정 4단원의 제어기는 처음에 비례 이득 0.8만으로 막대를 목표 0.5rad로 밀었습니다. Gazebo에서도 똑같이 하면 막대는 몇 rad에서 멈출까요? 그 단원에서 막대가 멈춘 각도를 찾아 적어 두세요. [다음 단원](07-goal.md)에서 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**`<update_rate>`의 기본값 찾기** · 이 줄을 적지 않으면 서버는 각도를 1초에 몇 번 알릴까요? `bar.sdf`를 `logs/bar.sdf`로 다시 복사하고 70번째 줄을 지워 저장하세요. 복사본으로 서버를 실행하고 시간을 흐르게 한 뒤 메시지 세 개를 이어서 듣습니다.

**터미널 3**

```bash
gz topic -e -t /world/lab/model/bar/joint_state -n 3
```

메시지마다 맨 앞에 있는 `stamp`의 `nsec`를 비교하세요. 원래 월드에서는 20000000씩, 즉 0.02초씩 커집니다. 1초에 50번입니다. 줄을 지운 월드에서는 얼마씩 커질까요?

<details>
<summary>결과</summary>

2000000씩, 즉 0.002초씩 커집니다. 적지 않으면 스텝마다 한 번, 1초에 500번 알립니다.

</details>

다 봤으면 서버를 끝내세요.
