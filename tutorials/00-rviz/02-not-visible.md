# 2 · 보냈는데 왜 아무것도 보이지 않을까요?

[입문 과정 목차](README.md) · [앞 단원 · 허공의 공](01-first-ball.md) · [다음 단원 · 기준 프레임](03-fixed-frame.md) · [용어 사전](../00-mujoco/words.md)

메시지를 보냈고 오류도 없는데 창에는 격자만 있습니다. 이 단원에서는 공의 자리와 크기와 색을 메시지에 적어 보낸 뒤, 한 곳씩 일부러 틀리면서 창이 무엇을 알려 주는지 봅니다. 까닭을 찾는 순서를 네 줄로 정리하고, 그 순서로 세 곳이 틀린 창을 고칩니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [ball.yaml](ball.yaml) | 그릴 공의 자리, 크기, 색을 적은 메시지입니다. |
| [ball.rviz](ball.rviz) | 1단원의 창에 이 메시지를 듣는 표시 항목을 더한 설정 파일입니다. |
| [riddle.yaml](riddle.yaml), [riddle.rviz](riddle.rviz) | 세 곳이 틀린 메시지와 설정 파일입니다. 6절에서 고칩니다. |

1단원의 프로그램을 끝내고, 터미널 세 개를 열어 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. 터미널 1은 이번에도 RViz2에만 쓰고, 3절에서 읽으니 보이는 곳에 두세요.

## 1. 공의 크기와 색을 메시지에 적어 보내기

1단원의 메시지에는 자리만 적었고 공의 색은 창에서 골랐습니다. 이번에는 크기와 색도 메시지가 정합니다. 그런 메시지의 형식이 `visualization_msgs/msg/Marker`이고, 이 메시지로 그리는 공이나 상자, 화살표를 **도형**(Marker)이라고 합니다.

적을 것이 많아서 파일에 적습니다. [ball.yaml](ball.yaml)의 앞부분은 모양과 자리를 정합니다.

```yaml
header:
  frame_id: map  # the frame from which the place is measured
type: 2  # a ball
pose:
  position: {x: 0.0, y: 0.0, z: 1.0}  # m, the middle of the ball
```

공의 중심은 프레임 `map`에서 재어 높이 1m, 1단원의 공과 같은 자리입니다. `pose`에는 방향도 적을 수 있지만 공에는 필요 없습니다. `type`은 모양을 고르는 번호이고 2가 공입니다. 지금 버전에서는 없는 번호를 보내면 창이 닫히니 이 번호는 고치지 마세요.

나머지 두 줄은 크기와 색을 정합니다.

```yaml
scale: {x: 0.2, y: 0.2, z: 0.2}  # m, from side to side
color: {r: 1.0, g: 0.45, b: 0.05, a: 1.0}  # red, green, blue; a: 0 cannot be seen, 1 is solid
```

`color`의 네 수는 MuJoCo의 `rgba`와 같은 순서입니다. 넷째 수 `a`는 **불투명한 정도**입니다. 1이면 뒤가 비치지 않고, 0이면 아예 보이지 않습니다. `scale`은 공의 크기(m)입니다. 줄 끝의 설명을 읽고, 공의 폭이 격자 몇 칸일지 예상하세요. 한 칸은 10cm입니다.

두 파일을 복사해 창을 열고 메시지를 1초에 다섯 번씩 보냅니다.

**터미널 1**

```bash
cp tutorials/00-rviz/ball.rviz logs/ball.rviz
```

```bash
rviz2 -d logs/ball.rviz
```

**Displays** 칸에 **Marker** 줄이 있으면 맞습니다. 공은 아직 없습니다.

**터미널 2**

```bash
cp tutorials/00-rviz/ball.yaml logs/ball.yaml
```

```bash
ros2 topic pub --rate 5 --print 0 /ball visualization_msgs/msg/Marker "$(cat logs/ball.yaml)"
```

```text
publisher: beginning loop
```

`"$(cat ...)"`은 그 자리에 파일의 내용을 넣습니다(ROS 2 과정 6단원). `--print 0`이 있으면 보낸 메시지를 화면에 적지 않아 이 한 줄만 나옵니다.

창에 주황색 공이 떠 있으면 다음으로 넘어가세요. 폭은 격자 한가운데의 두 칸쯤, 20cm입니다. **공의 `scale`에는 전체 폭을 적습니다.** MuJoCo의 `size`에는 절반인 0.1을 적었습니다(MuJoCo 과정 3단원).

## 2. 색을 적지 않고 보내기

색을 빠뜨리면 공은 무슨 색이 될까요? MuJoCo에서 색을 적지 않은 물체는 회색이었습니다. 1단원 끝에서 적은 예상을 다시 보고 확인하세요.

1. 편집기에서 `logs/ball.yaml`을 열어 `color:`로 시작하는 마지막 줄을 지우고 저장합니다. 편집기는 열어 둡니다.
2. 터미널 2에서 `Ctrl+C`로 보내기를 끝내고, `↑`와 `Enter`를 눌러 같은 명령을 다시 실행합니다.

명령은 `Enter`를 누를 때 한 번만 파일을 읽습니다. 고칠 때마다 이렇게 저장하고 다시 보내세요.

공이 사라졌는데 오류가 없습니다. 터미널 2에는 같은 한 줄이 나오고, 창의 **Marker**도 전처럼 파란색입니다. 메시지가 오지 않았을까요, 왔는데 보이지 않을까요?

**Marker** 앞의 작은 삼각형을 클릭해 펼치고, 그 아래에 초록색 ✓가 붙은 **Status: Ok**도 펼치세요.

![RViz2의 창 전체. 그림 칸에는 격자만 있습니다. 펼친 Marker 아래에 Status: Ok가 있고, 그 아래 Topic 줄은 152 messages received at 4.0 hz.입니다.](img/not-visible-no-colour.png)

**Status**는 표시 항목이 스스로 점검한 결과이고, **Ok**는 알아챈 잘못이 없다는 뜻입니다. 그 아래의 **Topic**에는 `152 messages received`처럼 지금까지 받은 메시지의 수가 나옵니다. 3초쯤 지켜보세요. 수가 커지니 메시지는 오고 있습니다.

앞으로 이 줄을 **Status → Topic**으로 적겠습니다. 더 아래의 **Topic**은 듣는 토픽의 이름입니다. 수 뒤의 `hz`는 듣기 시작한 뒤의 평균이라 읽지 않고, **Array Topic**도 읽지 않습니다.

온 메시지를 읽어 봅시다. `--field color`는 필드 `color`만 보여 달라는 뜻입니다.

**터미널 3**

```bash
ros2 topic echo /ball visualization_msgs/msg/Marker --once --field color
```

```text
r: 0.0
g: 0.0
b: 0.0
a: 0.0
---
```

**적지 않은 색은 네 수가 모두 0이 되고, `a`가 0인 공은 보이지 않습니다.** MuJoCo에서 색의 기본값은 회색이었지만 이 메시지에서는 0입니다. RViz2는 들은 대로 보이지 않는 공을 그렸으므로 알려 줄 잘못도 없습니다.

## 3. 프레임의 이름을 한 글자 틀리기

RViz2가 쓸 수 없는 메시지를 보내면 창이 알려 줄까요?

1. 편집기에서 지운 `color` 줄을 되살려(`Ctrl+Z`) 저장하고 다시 보냅니다. 주황색 공이 돌아오기를 기다립니다.
2. `frame_id`의 `map`을 `mapp`로 고쳐 저장합니다. 다시 보내면 공은 사라질까요? 예상한 뒤 보냅니다.

공은 그대로입니다. **Marker**는 파랗고 **Status**도 **Ok**입니다. 그런데 **Status → Topic**을 3초 동안 보면 이번에는 수가 멈춰 있습니다.

지금 창이 아는 프레임은 맨 위의 **Fixed Frame**에 적힌 `map` 하나뿐입니다. `mapp`가 어디인지 모르니 거기에서 잰 공의 자리도 모릅니다. RViz2는 이런 메시지를 그리지도 세지도 않습니다. 보이는 공은 마지막으로 쓸 수 있었던 메시지의 것입니다.

옛 공을 지우려면 **Marker** 오른쪽의 체크 상자를 클릭해 체크를 껐다가 다시 켭니다. 공이 사라지고 **Status → Topic**에는 수 대신 `OK`만 남습니다. 듣고 있지만 쓸 수 있는 메시지가 아직 하나도 없다는 뜻입니다. 그림의 위는 체크를 끄기 전, 아래는 다시 켠 뒤입니다.

![위: 주황색 공이 있고 Topic 줄이 240 messages received입니다. 아래: 공이 없고 Topic 줄이 OK입니다. 두 그림 모두 Status: Ok입니다.](img/not-visible-old-ball.png)

까닭은 터미널 1에 나옵니다. 보내고 2초쯤 지나면 이런 줄이 되풀이됩니다.

```text
[INFO] [1798036454.956704435] [rviz]: Message Filter dropping message: frame 'mapp' at time 0.000 for reason 'discarding message because the queue is full'
```

길지만 `frame` 뒤의 `mapp`만 보면 됩니다. RViz2는 누군가 `mapp`의 자리를 알려 주기를 기다리며 메시지를 대기열에 열 개까지 둡니다. 열한 번째가 오면 가장 오래된 것을 버리면서 대기열이 찼다고(`queue is full`) 적습니다. 1초에 다섯 개가 오니 2초가 걸립니다.

## 4. 크기를 적지 않고 보내기

창은 언제나 **Ok**라고만 할까요? 이름을 `map`으로 되돌려 다시 보내고, 공이 보이면 `scale:`로 시작하는 줄을 지워 또 보내세요. 적지 않은 크기도 0이 됩니다.

![공은 없습니다. Marker와 Status: Warn이 주황색이고, 그 아래 /0 줄은 Scale of 0 in one of x/y/z입니다.](img/not-visible-no-scale.png)

이번에는 **Marker**와 **Status: Warn**이 주황색이고 `/0` 줄에 까닭이 나옵니다. x, y, z 가운데 크기가 0인 것이 있다는 뜻입니다. `scale` 줄을 되살려 다시 보내고, 공이 돌아오면 다음으로 넘어가세요.

## 5. 안 보일 때 보는 순서 정하기

세 실수를 나란히 놓으면 이렇습니다. 앞의 두 실수에서는 **Status**가 **Ok**였습니다.

| 틀린 곳 | 창의 공 | **Topic**의 수 | 까닭이 나온 곳 |
| --- | --- | --- | --- |
| `color` 줄이 없음 | 없음 | 커짐 | 메시지의 `a` |
| `frame_id`가 `mapp` | 옛 공 | 멈춤 | 터미널 1 |
| `scale` 줄이 없음 | 없음 | 커짐 | 주황색 `/0` 줄 |

**초록색 Ok는 그려졌다는 뜻이 아닙니다. Status 아래 Topic의 수가 커지고 있어야 쓸 수 있는 메시지가 오는 것입니다.** 안 보일 때는 다음 순서로 봅니다. 명령은 터미널 3에서 실행합니다.

1. **줄을 봅니다.** **Displays** 칸에 그 표시 항목이 있고, 체크가 켜져 있고, 이름이 파란가요? 주황이나 빨강이면 **Status**를 펼쳐 문장을 읽습니다. 위쪽의 **Global Status**가 빨강이면 **Fixed Frame**에 적힌 프레임이 없는 것입니다. 1–2단원에서 이 줄은 주황이 정상입니다.
2. **수를 봅니다.** **Status → Topic**을 3초 동안 봅니다. 수가 커지나요? `--once`로 보냈다면 보낼 때마다 1씩 커지면 됩니다.
3. **커지면 메시지를 읽습니다.** `ros2 topic echo /ball visualization_msgs/msg/Marker --once`로 나온 50줄쯤에서 `a`가 1.0인지, `scale`과 `position`이 m로 맞는 수인지 봅니다. 모두 맞으면 **Start view**를 클릭해 시점을 되돌립니다.
4. **멈춰 있거나 `OK`뿐이면 메시지가 오는 길을 살핍니다.** `ros2 topic info /ball`로 말하는 쪽과 듣는 쪽을 셉니다. 말하는 쪽이 0이면 보내는 프로그램을, 듣는 쪽이 0이면 **Marker** 아래의 **Topic**에 적힌 이름을 봅니다. `Type`에 형식이 둘이면 보내는 형식을 고칩니다. 두 수가 모두 1이면 터미널 1의 마지막 줄에서 `frame` 뒤의 이름을 창이 아는 프레임과 한 글자씩 비교합니다. 이 단원에서는 **Fixed Frame**에 적힌 `map`뿐입니다. `incompatible QoS`가 나오면 [8단원](08-picture.md)을 보세요.

하나를 고칠 때마다 1번부터 다시 봅니다. `info`의 답이 `Unknown topic`이거나 0이면 3초 뒤에 한 번 더 실행합니다. 터미널 1에서 `Enter`를 몇 번 눌러 두면 새로 나온 줄을 가려낼 수 있습니다. 이름을 고친 뒤에도 대기열에 남은 메시지 때문에 옛 이름이 든 줄이 한 번 더 나옵니다. 몇 초마다 되풀이될 때만 아직 틀린 것입니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 6절부터 이어도 됩니다.

## 6. 세 곳이 틀린 창 고치기

터미널 1과 2의 프로그램을 끝내고 다른 두 파일로 시작합니다.

**터미널 1**

```bash
cp tutorials/00-rviz/riddle.rviz logs/riddle.rviz
```

```bash
rviz2 -d logs/riddle.rviz
```

**터미널 2**

```bash
cp tutorials/00-rviz/riddle.yaml logs/riddle.yaml
```

```bash
ros2 topic pub --rate 5 --print 0 /ball visualization_msgs/msg/Marker "$(cat logs/riddle.yaml)"
```

격자만 보입니다. 두 파일을 합쳐 세 곳이 틀렸고, 모두 고쳐야 1절의 공이 나타납니다. 파일을 훑어보기 전에 5절의 순서로 하나씩 찾아 고치세요. 창에 적힌 이름은 1단원의 색처럼 값을 클릭하고 `Ctrl+A`를 눌러 새로 적되, `Enter`를 두 번 누르세요. 첫 `Enter`는 추천 목록만 닫을 때가 있습니다.

<details>
<summary>풀이</summary>

**첫째** · **Marker**는 파랗고 **Status → Topic**은 `OK`뿐입니다. `ros2 topic info /ball`에는 듣는 쪽이 없습니다.

```text
Type: visualization_msgs/msg/Marker
Publisher count: 1
Subscription count: 0
```

**Marker** 아래의 **Topic**이 `/bal`이기 때문입니다. `/ball`로 고칩니다.

**둘째** · 이번에도 `OK`뿐인데 두 수는 1과 1입니다. 터미널 1의 마지막 줄에 `frame 'mpa'`가 있습니다. `logs/riddle.yaml`의 `mpa`를 `map`으로 고쳐 저장하고 다시 보냅니다.

**셋째** · 이제 수가 커집니다. 메시지를 읽으면 `a`는 1.0인데 `scale`이 이렇습니다.

```text
scale:
  x: 200.0
  y: 200.0
  z: 200.0
```

20cm를 mm로 적은 수입니다. RViz2는 폭이 200m인 공을 그렸고, 시점은 그 공 안에 있습니다. 공의 겉면은 바깥에서만 보이므로 격자만 남습니다. 세 수를 모두 `0.2`로 고쳐 다시 보내면 공이 나타납니다.

</details>

마쳤으면 터미널 1과 2의 프로그램을 `Ctrl+C`로 끝내세요.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 도형(Marker) | 모양, 크기, 색, 자리를 메시지에 적어 RViz2에 그리게 하는 것 | 주황색 공 |
| `scale` | 도형의 크기(m). 공에서는 전체 폭 | `ball.yaml`의 0.2 |
| 불투명한 정도(`a`) | 1이면 뒤가 비치지 않고 0이면 보이지 않음. 적지 않으면 0 | 2절의 보이지 않는 공 |
| **Status** | 표시 항목이 스스로 점검한 결과. 알아챈 잘못이 있으면 주황이나 빨강이 되고 까닭이 나옴 | **Marker** 아래 |
| **Status → Topic** | 지금까지 받아서 쓴 메시지의 수. `OK`뿐이면 하나도 없음 | 커지는 수, 멈춘 수 |
| `--field` | 메시지에서 필드 하나만 보여 달라고 적는 것 | `ros2 topic echo` |
| 안 보일 때 보는 순서 | 줄, 수, 메시지, 길 | 5절 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 파일을 고쳤는데 창이 그대로입니다. | 저장하지 않았거나 다시 보내지 않았습니다. 저장한 뒤 터미널 2에서 `Ctrl+C`, `↑`, `Enter`를 차례로 누르세요. |
| 저장하고 다시 보냈는데도 창이 그대로입니다. | 저장소의 `tutorials/00-rviz/ball.yaml`을 고쳤습니다. 그 파일은 되돌려 저장하고 `logs/ball.yaml`을 고치세요. |
| `Ctrl+Z`를 눌러도 지운 줄이 돌아오지 않습니다. | 편집기를 껐다가 다시 켰습니다. 터미널 3에서 `cp tutorials/00-rviz/ball.yaml logs/ball.yaml`을 실행하면 처음 내용으로 돌아갑니다. |
| 3절에서 `mapp`로 보냈더니 공이 없습니다. | `color`를 되살린 뒤 한 번 보내지 않고 이름까지 고쳤습니다. 창에 남은 것은 2절의 보이지 않는 공입니다. `map`으로 보내 공을 본 다음 다시 하세요. |
| 3절에서 수가 계속 커지고 터미널 1에 `mapp`가 든 줄이 없습니다. | `mapp`로 고친 파일을 저장하지 않고 보냈습니다. 저장하고 다시 보내세요. |
| **Displays** 칸에 **Marker** 줄이 없습니다. | 다른 설정 파일을 열었습니다. 없는 이름을 적어도 RViz2는 알려 주지 않습니다. 1절에서 터미널 1에 입력한 두 명령을 그대로 복사해 다시 여세요. |
| 6절에서 토픽의 이름만 고쳤는데 공이 보입니다. | 터미널 2에서 `logs/ball.yaml`을 보내고 있습니다. `logs/riddle.yaml`로 고쳐 보내세요. |
| 이름을 고친 뒤 **Marker**가 빨갛고 `Error subscribing: Invalid topic`으로 시작하는 문장이 나옵니다. | 이름 뒤에 빈칸이 들어갔습니다. 값을 클릭하고 `Ctrl+A`를 눌러 새로 적으세요. |
| `The passed value needs to be in YAML string or a dictionary` | 줄 앞의 빈칸이나 닫는 `}`가 원래와 다릅니다. `diff tutorials/00-rviz/ball.yaml logs/ball.yaml`로 다른 줄을 찾으세요. |
| `Value 'None' is expected to be a dictionary` | `color:`를 남기고 그 뒤만 지웠습니다. 줄을 통째로 지우세요. 그런 줄이 없으면 위의 `diff`로 다른 줄을 찾으세요. |
| 터미널 2에 `publishing #1`로 시작하는 긴 줄이 계속 나옵니다. | `--print 0`이 빠졌습니다. 공은 그려지므로 그대로 두어도 됩니다. |
| 창이 닫히고 터미널 1에 `Unknown marker type`이 나옵니다. | `type`의 번호를 고쳤습니다. 보내기를 끝내고 `2`로 되돌린 뒤 창을 다시 여세요. |

## 확인하고 넘어가기

1. 공이 잘 보이는데 **Status → Topic**의 수는 1분째 그대로입니다. 지금 오는 메시지의 공일까요? 무엇으로 확인할까요?
2. 크기를 cm로 착각해 `scale`에 20.0을 적었습니다. **Marker**의 색과 **Status → Topic**의 수는 어떻게 될까요? 까닭은 순서의 몇 번에서 드러날까요?
3. 폭이 10cm인 공을 그리려고 합니다. `scale`에는 얼마를 적을까요? MuJoCo의 `size`라면 얼마일까요? (MuJoCo 과정 3단원)
4. 터미널 2에서 보내기를 끝냈습니다. `ros2 topic info /ball`의 두 수와 창의 공은 어떻게 될까요? (ROS 2 과정 1단원)

<details>
<summary>답</summary>

1. 아닙니다. 마지막으로 쓸 수 있었던 메시지의 공입니다. 체크를 껐다 켜서 공이 사라지면 쓸 수 있는 메시지가 오지 않는 것입니다.
2. **Marker**는 파랗고 수는 커집니다. 3번에서 메시지를 읽으면 `scale`이 20.0입니다. 시점이 폭 20m인 공 안에 있어서 아무것도 보이지 않습니다.
3. `scale`의 세 수는 0.1이고 `size`는 절반인 0.05입니다.
4. 말하는 쪽은 0, 듣는 쪽은 1입니다. 공은 그대로 남고 **Status → Topic**의 수는 멈춥니다.

</details>

이제 보낸 것이 보이지 않을 때 어디부터 볼지 알고, 까닭을 하나씩 찾아 고칠 수 있습니다. 다음 단원에서는 매달린 막대가 좌우로 흔들립니다. 막대의 끝에 붙어서 보면 무엇이 흔들릴까요? 예상을 적어 두세요. [다음 단원](03-fixed-frame.md)에서 이름 하나를 바꿔 확인합니다.

## 더 해 보기

뒤 단원에 필요하지 않으므로 건너뛰어도 됩니다.

**공을 하나 더 그리기** · 1절의 네 명령으로 창을 열고 공을 보낸 뒤, 터미널 2에서 `Ctrl+C`로 보내기를 끝냅니다. 공은 창에 남습니다. 메시지를 복사하세요.

**터미널 2**

```bash
cp logs/ball.yaml logs/second.yaml
```

`logs/second.yaml`에서 `position`의 `x`를 `0.5`로, `color`의 앞 세 수를 `r: 0.2, g: 0.9, b: 0.2`로 고쳐 저장합니다. 한 번만 보내면 공은 둘이 될까요?

**터미널 2**

```bash
ros2 topic pub --once --print 0 /ball visualization_msgs/msg/Marker "$(cat logs/second.yaml)"
```

초록색 공 하나만 남습니다. 창이 그대로면 한 번 더 보내세요. 도형에는 이름 `ns`와 번호 `id`가 있고, 이름과 번호가 모두 같은 도형이 오면 새것이 옛것을 대신합니다. 그래서 1초에 다섯 번 보내도 공이 쌓이지 않았습니다. 두 파일에는 적지 않았으므로 이름은 비어 있고 번호는 0입니다. 4절에서 본 `/0`은 이 이름과 번호를 `/`로 이은 것입니다.

`logs/second.yaml`의 `type` 줄 위에 `id: 1`을 한 줄 더하세요. 위의 명령에서 파일 이름만 바꿔 가며 `logs/ball.yaml`과 `logs/second.yaml`을 한 번씩 보내면 공이 둘입니다.

**공 속에 숨은 공 찾기** · `logs/second.yaml`의 `x`를 `0.0`으로, `scale`의 세 수를 `0.1`로 고쳐 한 번 보내면 초록색 공이 사라집니다. 메시지가 오고 적힌 값도 맞으므로 5절의 순서로는 까닭이 나오지 않습니다. `logs/ball.yaml`의 `a`를 `0.3`으로 고쳐 한 번 보내 보세요. 흐려진 주황색 공 속에 초록색 공이 있습니다. 순서를 다 밟고도 보이지 않으면 다른 것에 가려졌을 수 있습니다. 다른 표시 항목의 체크를 하나씩 꺼 보세요.

마쳤으면 터미널 1에서 `Ctrl+C`를 누르세요.
