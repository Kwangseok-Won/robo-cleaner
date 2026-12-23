# 7 · 각도를 바꿨는데 끝점의 좌표는 왜 그대로일까요?

[입문 과정 목차](README.md) · [앞 단원 · 각도와 라디안](06-angle.md) · [다음 단원 · 힘과 속도](08-force.md) · [용어 사전](words.md)

6단원의 `tip.py`는 막대의 각도를 넣고 `mj_forward`를 부른 다음 끝점의 좌표를 읽었습니다. `mj_forward` 줄을 지워도 같은 좌표가 나올까요? 적어 둔 예상부터 확인하고, MuJoCo가 저장하는 값과 계산하는 값을 나누어 까닭을 찾습니다. 마지막에는 막대가 돌고 있는 순간을 파일에 적어 두고 그 순간으로 돌아갑니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [two_things.xml](two_things.xml) | 6단원의 막대와 1단원의 공이 함께 있는 Scene입니다. |
| [state.py](state.py) | 막대의 각도를 바꾸면서 끝점의 좌표를 다섯 번 출력합니다. |
| [restart.py](restart.py) | 막대를 같은 각도에서 네 번 놓고 0.2초 뒤의 각도를 잽니다. |

## 1. mj_forward 줄을 지우고 끝점 읽기

6단원에서 고친 `logs/tip.py`를 원래 내용으로 되돌립니다.

```bash
cp tutorials/00-mujoco/tip.py logs/tip.py
```

`logs/tip.py`에서 `mujoco.mj_forward(model, data)` 줄을 지우고 저장한 뒤 실행하세요.

```bash
uv run --locked python logs/tip.py
```

```text
angle       0.5000 rad = 28.6 deg
calculated  x=-0.0959 m  z=0.1745 m
MuJoCo      x=0.0000 m  z=0.0000 m
```

`MuJoCo` 줄의 x와 z가 모두 0입니다. 높이 0은 바닥인데, 높이 0.35m에 매달린 0.2m 막대의 끝은 바닥에 닿을 수 없습니다. 각도는 넣었지만 끝점은 아직 계산되지 않았습니다.

## 2. 각도와 끝점이 바뀌는 줄 찾기

그러면 끝점은 언제 계산될까요? [state.py](state.py)는 먼저 `mj_forward`를 불러 늘어진 막대의 끝점을 계산하고, 이어서 네 가지 일을 차례로 합니다. 하나를 마칠 때마다 `show`가 시간, 각도, 끝점의 x와 z를 한 줄에 출력하므로 다섯 줄이 나옵니다. 막대 옆의 공은 4절부터 씁니다.

![관절 pivot에서 늘어진 파란 막대. 끝점 tip은 x가 0m, z가 0.15m입니다. 0.5rad로 기운 흐린 막대의 끝은 x가 −0.0959m, z가 0.1745m입니다. 오른쪽 위에 공 ball이 있습니다.](img/state-scene.png)

```python
data.joint("pivot").qpos[0] = 0.5
show("2 angle = 0.5")

mujoco.mj_forward(model, data)
show("3 mj_forward")

mujoco.mj_step(model, data)
show("4 mj_step")

mujoco.mj_forward(model, data)
show("5 mj_forward")
```

실행하기 전에, 앞 줄과 비교해 **바뀜**이나 **그대로**를 빈칸마다 적으세요.

| 줄 | 시간 | 각도 | 끝점의 좌표 |
| --- | --- | --- | --- |
| 2 · 각도를 0.5로 바꿈 | 그대로 | 바뀜 | |
| 3 · `mj_forward` | | | |
| 4 · `mj_step` | | | |
| 5 · `mj_forward` | | | |

```bash
uv run --locked python tutorials/00-mujoco/state.py
```

```text
                time     angle          tip x        tip z
1 start         0.000 s  0.000000 rad   0.000000 m  0.150000 m
2 angle = 0.5   0.000 s  0.500000 rad   0.000000 m  0.150000 m
3 mj_forward    0.000 s  0.500000 rad  -0.095885 m  0.174483 m
4 mj_step       0.002 s  0.499861 rad  -0.095885 m  0.174483 m
5 mj_forward    0.002 s  0.499861 rad  -0.095861 m  0.174470 m
```

소수점 아래 다섯째 자리까지 위와 같으면, 적어 둔 표를 다음 표와 비교하세요.

| 줄 | 시간 | 각도 | 끝점의 좌표 |
| --- | --- | --- | --- |
| 2 · 각도를 0.5로 바꿈 | 그대로 | 바뀜 | 그대로 |
| 3 · `mj_forward` | 그대로 | 그대로 | 바뀜 |
| 4 · `mj_step` | 바뀜 | 바뀜 | 그대로 |
| 5 · `mj_forward` | 그대로 | 그대로 | 바뀜 |

2번 줄에서 각도는 0.5로 바뀌었지만 끝점은 막대가 늘어져 있을 때의 높이 0.15m 그대로입니다. 끝점은 `mj_forward`를 부른 줄에서만 바뀌었고, 그때 시간은 흐르지 않았습니다. 4번 줄에서는 0.002초가 지나 각도가 조금 줄었는데도 끝점이 3번 줄과 똑같습니다.

## 3. 저장하는 값과 계산하는 값 나누기

각도와 끝점이 따로 바뀌는 까닭은 데이터(`MjData`)에 두 가지 값이 들어 있기 때문입니다.

| 말 | 뜻 | 들어 있는 값 |
| --- | --- | --- |
| **상태** | 이것만 저장해 두면 그 순간의 위치와 속도를 되살릴 수 있는 값 | 시간 `time`, 관절값 `qpos`, 관절 속도 `qvel` |
| **파생값** | 상태로부터 계산한 값. 다시 계산하기 전까지 그대로임 | 끝점과 몸체의 월드 좌표 `xpos` 등 |

종이에 쓴 가계부에서 금액이 상태라면 맨 아래의 합계가 파생값입니다. 금액 하나를 고쳐도 합계는 다시 더하기 전까지 예전 값입니다.

![상태에서 ① 계산하기로 파생값이 나오고, 파생값에서 ② 한 스텝 진행하기로 새 상태가 나옵니다. mj_step 다음에 상태는 0.499861rad, 파생값은 0.5rad의 끝점입니다.](img/state-loop.png)

**각도를 바꾼 2번 줄은 상태만 고쳤습니다.** 끝점은 파생값이라 ①을 할 때까지 그대로입니다. `mj_forward`는 ①만 합니다. forward는 '앞으로'라는 뜻이지만 시간은 흐르지 않습니다. `mj_step`은 ①을 하고 ②로 끝나므로 파생값에는 한 스텝 전의 값이 남습니다. 2단원에서 `mj_forward`를 빼면 한 스텝 전의 높이가 나온다고 한 것도 이 때문입니다. 1절의 0은 ①을 한 번도 하지 않은 새 데이터의 값입니다.

**상태가 바뀐 뒤에 월드 좌표를 읽으려면 먼저 `mj_forward`를 부르세요.** 부르지 않아도 막대의 움직임은 달라지지 않습니다. 다음 `mj_step`이 ①부터 하기 때문입니다.

뷰어와 실험실은 시간이 멈춰 있을 때 `mj_forward`를 대신 불러 줍니다. 슬라이더로 각도를 바꾸면 막대의 끝도 함께 움직이므로 이 차이는 파이썬에서만 보입니다.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 4절부터 이어도 됩니다.

## 4. 상태에 든 숫자 세기

이 Scene의 지금 모습을 적으려면 숫자가 몇 개 필요할까요? 막대는 각도 하나면 됩니다. 공은 어느 쪽으로든 움직이고 돌 수 있으므로 위치와 방향을 모두 적어야 합니다. 막대와 공에 필요한 개수를 더해 종이에 적고, `state.py`의 복사본으로 `qpos`를 출력해 확인하세요.

```bash
cp tutorials/00-mujoco/state.py logs/state.py
```

`logs/state.py`의 맨 아래에 세 줄을 더하고 저장합니다.

```python
print("nq", model.nq, "nv", model.nv)
print(data.qpos.round(3))
print(data.joint("ball").qpos.round(3))
```

```bash
uv run --locked python logs/state.py
```

2절의 출력 아래에 다음 세 줄이 더 나옵니다.

```text
nq 8 nv 7
[0.5 0.4 0.  0.6 1.  0.  0.  0. ]
[0.4 0.  0.6 1.  0.  0.  0. ]
```

`nq`는 `qpos`에 든 숫자의 개수이고 답은 8입니다. 숫자는 파일에 적은 관절의 순서대로 놓입니다.

| 숫자 | 관절 | 뜻 |
| --- | --- | --- |
| `0.5` | 회전 관절 `pivot` | 파일에 적은 자세에서 돌아간 각도(rad) |
| `0.4 0. 0.6` | 자유 관절 `ball` | 공의 월드 좌표 x, y, z(m) |
| `1. 0. 0. 0.` | 자유 관절 `ball` | 공의 방향(쿼터니언). 이 값은 돌지 않은 방향 |

직선 관절의 숫자는 파일에 적은 자세에서 옮겨 간 거리(m)입니다.

`nv`는 `qvel`에 든 숫자의 개수입니다. v는 velocity(속도)의 첫 글자입니다. 1초에 몇 rad를 도는지를 **각속도**라고 하고 단위는 rad/s입니다. 막대의 각속도 하나, 공이 x, y, z 방향으로 움직이는 속도 셋, 공의 각속도 셋을 더해 7이고 5단원의 자유도와 같습니다. `qpos`는 방향을 네 수로 적으므로 하나가 더 많습니다. 시간까지 더하면 이 Scene의 상태에 든 숫자는 8 + 7 + 1 = 16개입니다.

출력의 마지막 줄은 공의 숫자만 이름으로 꺼낸 것입니다. 파일 앞쪽에 관절을 더 넣으면 숫자의 자리는 밀리지만 이름은 그대로입니다. 그래서 1단원과 달리 `<freejoint name="ball"/>`로 이름을 붙였습니다. 숫자가 하나인 관절은 `data.joint("pivot").qpos[0]`과 같이 `[0]`을 붙여 읽습니다.

## 5. 각도만 되돌리고 다시 놓기

막대를 0.5rad에서 놓으면 0.2초 뒤에 0.0795rad에 있습니다. 이때 각도만 0.5로 되돌리고 0.2초를 더 진행하면 이번에도 0.0795rad가 될까요? [restart.py](restart.py)는 1번에서 막대를 처음 놓고, 2번과 3번에서 다시 놓습니다. 4번은 6절에서 설명합니다.

```python
data.joint("pivot").qpos[0] = 0.5
swing("2 only angle = 0.5")

mujoco.mj_resetData(model, data)
data.joint("pivot").qpos[0] = 0.5
swing("3 after mj_resetData")
```

`swing`은 막대를 놓는 순간의 시간, 각도, 속도와 0.2초 뒤의 각도를 출력합니다. 예상을 적고 실행하세요.

```bash
uv run --locked python tutorials/00-mujoco/restart.py
```

```text
                      time     angle       velocity        0.2 s later
1 new data            0.000 s  0.5000 rad   0.0000 rad/s   0.0795 rad
2 only angle = 0.5    0.200 s  0.5000 rad  -2.7026 rad/s  -0.1253 rad
3 after mj_resetData  0.000 s  0.5000 rad   0.0000 rad/s   0.0795 rad
4 keyframe start      0.000 s  0.5000 rad   0.0000 rad/s   0.0795 rad
```

소수점 아래 셋째 자리까지 위와 같으면 2번을 1번과 비교하세요.

2번의 막대는 맨 아래를 지나 반대쪽까지 갔습니다. 각도는 되돌렸지만 속도 −2.7026rad/s가 남아 있었기 때문입니다. 음수는 각도가 줄어드는 쪽으로 돈다는 뜻입니다. 시간도 0.200초에서 이어졌습니다. 상태에서 하나만 고치면 나머지는 그대로입니다.

3번의 `mj_resetData`는 시간과 `qpos`, `qvel`을 모두 처음 값으로 되돌립니다. 이 일을 **초기화**라고 합니다. 뷰어의 `Backspace`도 같은 일을 합니다. 각도도 0으로 돌아가므로 0.5를 다시 넣었습니다.

## 6. 키프레임에서 시작 자세 불러오기

4번은 시작 자세를 `two_things.xml`에서 가져왔습니다. 파일에서 다음 부분을 찾아보세요.

```xml
<keyframe>
  <key name="start" qpos="0.5  0.4 0 0.6  1 0 0 0"/>
</keyframe>
```

이름을 붙여 저장한 상태를 **키프레임**(keyframe)이라고 합니다. 여덟 숫자의 순서는 4절의 표와 같습니다. 시간과 `qvel`은 적지 않았으므로 기본값인 0입니다. 파일을 불러와도 키프레임은 저절로 적용되지 않습니다. 프로그램에서는 다음 줄로 불러옵니다.

```python
mujoco.mj_resetDataKeyframe(model, data, model.key("start").id)
```

`model.key("start").id`는 키프레임의 번호이고 0부터 셉니다. 불러온 것은 상태뿐이므로 월드 좌표를 읽으려면 `mj_forward`를 이어서 부릅니다.

뷰어에서도 불러와 봅시다.

```bash
uv run --locked python -m mujoco.viewer --mjcf=tutorials/00-mujoco/two_things.xml
```

1. `Shift+Tab`, `Space`, `Backspace`를 차례로 누릅니다. 막대가 늘어져 있습니다.
2. 왼쪽 메뉴의 **Simulation**에서 **Key** 옆의 `-1`을 클릭합니다. `start`의 번호인 `0`으로 바뀌고 막대가 0.5rad로 기울어집니다. **Key**가 보이지 않으면 메뉴 위에서 휠을 아래로 굴리세요.

![PAUSE가 표시된 뷰어. 왼쪽 메뉴의 Key가 0입니다. 막대의 끝은 왼쪽으로 올라가 있고 공은 떠 있습니다.](img/state-key.png)

3. `Space`를 누릅니다. 막대가 흔들리고 공이 떨어집니다.
4. **Load key**를 클릭합니다. 막대와 공이 `start`로 돌아가 다시 움직입니다. 다 봤으면 창을 닫으세요.

**실험실에서 해 보기** · [실험실](lab.html#state)의 `7 · 막대와 공`에서 **저장한 자세: start**와 **100스텝**을 차례로 누르세요. `pivot` 슬라이더 옆의 수가 `restart.py`의 4번과 같은 0.0795가 됩니다. 이어서 공을 하나 더 넣고 `qpos`의 숫자가 모두 몇 개가 되는지 세어 보세요.

## 7. 움직이는 순간을 키프레임으로 적기

`restart.py`의 2번처럼 이미 돌고 있는 막대를 키프레임으로 적어 봅시다.

```bash
cp tutorials/00-mujoco/two_things.xml logs/two_things.xml
```

```bash
cp tutorials/00-mujoco/restart.py logs/restart.py
```

1. `logs/two_things.xml`에서 `start` 아래에 키프레임 `moving`을 더하세요. 막대의 각도는 `0.5`, 각속도는 `-2.7026`이고 공은 `start`와 같은 위치에 멈춰 있습니다. 속도는 `qvel`에 숫자 일곱 개로 적습니다.
2. `logs/restart.py`에서 `file`의 값을 `"logs/two_things.xml"`로 고치고, 마지막 두 줄의 `start`를 `moving`으로 고치세요.

두 파일을 저장하고 실행합니다.

```bash
uv run --locked python logs/restart.py
```

4번의 마지막 각도가 2번과 같은 −0.1253rad이면 맞게 적은 것입니다.

<details>
<summary>풀이</summary>

```xml
<keyframe>
  <key name="start" qpos="0.5  0.4 0 0.6  1 0 0 0"/>
  <key name="moving" qpos="0.5  0.4 0 0.6  1 0 0 0" qvel="-2.7026  0 0 0  0 0 0"/>
</keyframe>
```

`qvel`의 첫 숫자가 막대의 각속도입니다. 나머지 여섯은 공의 것이고 공이 멈춰 있으므로 0입니다. 시간과 공의 위치는 2번과 다르지만 막대의 각도와 속도가 같으므로 막대는 똑같이 움직입니다.

</details>

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 상태 | 시간, 관절값, 관절 속도. 이것만 저장해 두면 그 순간의 위치와 속도를 되살릴 수 있음 | 숫자 16개 |
| 파생값 | 상태로부터 계산한 값. 다시 계산하기 전까지 그대로임 | 끝점의 `xpos` |
| `mj_forward` | 시간을 진행하지 않고 파생값을 지금 상태에 맞추는 함수 | `state.py`의 3번 줄 |
| 관절값(`qpos`) | 파일에 적은 자세에서 움직인 양. 자유 관절은 월드 좌표와 방향 | 0.5rad |
| 관절 속도(`qvel`), 각속도 | 관절이 움직이는 속도, 그 가운데 도는 속도(rad/s) | −2.7026rad/s |
| `nq`, `nv` | `qpos`와 `qvel`에 든 숫자의 개수 | 8과 7 |
| 초기화(`mj_resetData`) | 상태를 모두 처음 값으로 되돌리는 일 | `restart.py`의 3번 |
| 키프레임(`keyframe`) | 이름을 붙여 저장한 상태. `mj_resetDataKeyframe`으로 불러옴 | `start` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 월드 좌표가 0이거나 한 스텝 전의 값입니다. | 읽기 전에 `mj_forward`를 부르지 않았습니다. |
| `unsupported format string passed to numpy.ndarray.__format__` | `qpos` 뒤에 `[0]`이 빠졌습니다. 숫자가 하나인 관절의 `qpos`도 배열이라 `[0]`으로 꺼냅니다. |
| `Invalid name 'ball'. Valid names: ['pivot']` | 자유 관절에 이름이 없습니다. `<freejoint name="ball"/>`로 고치세요. |
| `Invalid name 'moving'. Valid names: ['start']` | 프로그램이 불러온 파일에 `moving`이 없습니다. `file`의 값을 고쳤는지, XML을 저장했는지 확인하세요. |
| `invalid qvel size, expected 7, got 8` | 공의 각속도를 방향처럼 네 수로 적었습니다. 세 수로 고치세요. |
| 7절에서 4번의 `velocity`가 0.0000입니다. | 프로그램이 여전히 `start`를 불러옵니다. `model.key("start")`의 이름도 고치세요. |
| 키프레임을 불러오면 공이 엉뚱한 곳에 있습니다. | `qpos`에서 숫자 하나를 빠뜨려 그 뒤의 숫자가 앞당겨졌습니다. 모자라도 오류는 나오지 않습니다. 여덟 개인지 세어 보세요. |
| **Load key**를 클릭해도 막대가 늘어져 있습니다. | **Key**가 `-1`입니다. 클릭해 `0`으로 바꾸세요. |

## 확인하고 넘어가기

1. `mj_forward`를 부른 다음 `data.joint("pivot").qpos[0]`에 1을 넣고 `data.site("tip").xpos`를 읽었습니다. 어느 각도의 좌표가 나오나요?
2. `restart.py`에는 `mj_forward`가 없습니다. 그래도 출력한 각도와 속도가 맞는 까닭은 무엇인가요?
3. 회전 관절이 하나인 막대와 공 두 개가 있으면 `nq`와 `nv`는 각각 얼마인가요?
4. `two_things.xml`에서 `<compiler angle="radian"/>`을 지우면 막대는 몇 도까지 돌 수 있나요?

<details>
<summary>답</summary>

1. 1을 넣기 전의 각도로 계산한 좌표입니다. 1rad일 때의 좌표를 읽으려면 `mj_forward`를 다시 부릅니다.
2. 각도와 속도는 상태라서 `mj_step`이 끝나면 이미 새 값입니다. `mj_forward`는 `xpos` 같은 파생값을 읽을 때 필요합니다.
3. `nq`는 1 + 7 + 7 = 15, `nv`는 1 + 6 + 6 = 13입니다.
4. 1.6도입니다. 이 줄이 없으면 파일의 `range`는 도 단위입니다.

</details>

이제 파이썬에서 관절값을 읽고 쓰고, 저장한 순간으로 돌아갈 수 있습니다. 5절에서 각도만 되돌린 막대는 돌던 속도를 잃지 않았습니다. 그렇다면 감쇠가 0인 수레를 3초 동안 밀다가 손을 떼면 몇 초 뒤에 멈출까요? 예상을 적어 두세요. [다음 단원](08-force.md)에서 수레의 속도를 재어 확인합니다.
