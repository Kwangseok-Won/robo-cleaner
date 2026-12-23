# 13 · 처음 보는 로봇 파일에서 무엇을 읽을 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 센서와 기록](12-sensors.md) · [용어 사전](words.md)

이 과정의 Scene 파일은 길어야 57줄이었습니다. 이번에는 다른 사람이 만든 262줄짜리 로봇팔 파일을 엽니다. 처음 보는 이름과 숫자가 가득하지만 아는 태그도 있습니다. 그것만 찾아 읽으면 무엇을 알 수 있을까요? 읽은 숫자로 팔이 몇 kg을 들 수 있는지 계산하고, 실행해서 확인합니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [count.py](count.py) | Scene에 몸체, 관절, 구동기가 몇 개인지 출력합니다. |
| [arm.py](arm.py) | 로봇팔의 어깨를 두 가지 방법으로 −60도로 보냅니다. |
| [lift.py](lift.py) | 앞으로 뻗은 팔에 무게를 싣고 어깨가 처진 각도를 잽니다. |
| [read_first.xml](read_first.xml) | 7절에서 혼자 읽을 Scene입니다. |

## 1. 로봇팔을 내려받아 움직여 보기

SO-101은 책상 위에 놓고 쓰는 작은 로봇팔입니다. 여러 로봇의 MJCF 파일을 모아 둔 [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/robotstudio_so101)에서 내려받습니다. 9단원 끝에서 받았다면 건너뛰세요.

```bash
uv run --locked python scripts/fetch_model.py
```

`PASS`로 시작하는 줄이 세 개 나오면 뷰어로 엽니다.

```bash
uv run --locked python -m mujoco.viewer --mjcf=.menagerie/models/robotstudio_so101-8b739c94709abfe1/scene.xml
```

`Tab`을 눌러 왼쪽 메뉴를 접으세요. 노란 부품 사이의 검은 덩어리는 모터이고 집게 옆의 검은 판은 카메라입니다. 이 팔은 몇 군데에서 돌거나 구부러질까요? 세어서 적으세요.

오른쪽 메뉴의 **Control**을 클릭하면 구동기마다 슬라이더가 나옵니다. `shoulder_pan`의 가운데를 누른 채 왼쪽으로 끌어 −1.2쯤에서 놓으면 팔이 돌아 옆모습이 보입니다. 나머지도 하나씩 끌어 어디가 움직이는지 보고 0 근처로 되돌리세요. `shoulder_lift`와 `elbow_flex`는 왼쪽(−)으로 끌어야 합니다. 오른쪽(+)으로 끌면 팔이 숙여져 집게가 바닥에 닿습니다. `gripper`의 0은 왼쪽 끝 가까이에 있습니다.

![뷰어의 로봇팔 옆모습에 여섯 관절의 이름을 적은 그림. 받침에서 집게 쪽으로 shoulder_pan, shoulder_lift, elbow_flex, wrist_flex, wrist_roll, gripper입니다.](img/robot-arm-control.png)

여섯 군데입니다. 집게처럼 물건을 다루는 팔의 끝을 **손끝**(end effector)이라고 합니다.

## 2. 파일에서 몸체와 관절 찾기

여섯 관절은 어디에 적혀 있을까요? 방금 연 `scene.xml`은 21줄뿐이고 바닥과 조명, 배경만 적혀 있습니다. 팔은 둘째 줄이 가져옵니다.

```xml
<include file="so101.xml"/>
```

`include`는 다른 파일의 내용을 그 자리에 넣는 태그입니다. 뷰어는 열어 두고, 터미널을 하나 더 열어 저장소 루트에서 `so101.xml`을 복사한 뒤 편집기로 엽니다.

```bash
cp .menagerie/models/robotstudio_so101-8b739c94709abfe1/so101.xml logs/so101.xml
```

편집기의 찾기(`Ctrl+F`)로 아는 태그부터 찾읍시다. `body name`과 `joint axis`는 몇 번씩 나오나요? 어느 몸체가 어느 몸체 안에 있나요?

몸체는 여덟 개, 관절은 여섯 개입니다. 몸체가 담긴 순서대로 그리면 이렇습니다. 오른쪽은 그 몸체의 관절입니다.

```text
base                             (no joint)
  shoulder                       shoulder_pan
    upper_arm                    shoulder_lift
      lower_arm                  elbow_flex
        wrist                    wrist_flex
          gripper                wrist_roll
            camera_mount         (no joint)
            moving_jaw_so101_v1  gripper
```

4단원의 식탁과 컵처럼 안쪽 몸체는 바깥쪽 몸체를 따라갑니다. 그래서 관절 `shoulder_pan`은 팔 전체를 돌리고, 관절 `gripper`는 집게의 한쪽만 움직입니다. 관절이 없는 두 몸체는 부모에 고정되어 있습니다.

121번째 줄에 어깨를 숙이는 관절이 있습니다. 몇 도까지 돌 수 있을까요?

```xml
<joint axis="0 0 1" name="shoulder_lift" type="hinge" range="-1.7453293 1.7453293" class="sts3215"/>
```

넷째 줄에 `angle="radian"`이 있으므로 `range`의 단위는 라디안입니다. 1.7453 × 180 ÷ 3.1416 = 100이므로 어깨는 앞뒤로 100도씩 돌 수 있습니다. `class`는 3절에서 봅니다.

MuJoCo도 똑같이 셀까요? [count.py](count.py)에는 이런 줄이 여섯 개 있습니다. 점 뒤의 `n`은 개수를 뜻합니다.

```python
print("bodies         ", model.nbody)
print("shapes         ", model.ngeom)
```

```bash
uv run --locked python tutorials/00-mujoco/count.py
```

```text
bodies          9
shapes          51
joints          6
numbers in qpos 6
ways to move    6
actuators       6
```

차례로 몸체, 형상, 관절, `qpos`의 숫자, 자유도, 구동기의 개수입니다. 여섯 수가 위와 같으면 다음으로 넘어가세요. 몸체가 하나 더 많은 것은 월드도 세기 때문입니다. 형상은 4절에서 나눠 봅니다.

## 3. 줄에 없는 값을 default에서 찾기

모터는 얼마나 세게 비틀 수 있을까요? `shoulder_lift`의 구동기는 256번째 줄에 있습니다.

```xml
<position class="sts3215" name="shoulder_lift" joint="shoulder_lift" ctrlrange="-1.74533 1.74533"/>
```

11단원의 위치 서보인데 `kp`도 `forcerange`도 없습니다. 적지 않은 값은 기본값을 따르고, 그 기본값도 파일에서 정할 수 있습니다. `default class="sts3215"`를 찾으세요. 설명과 `geom` 줄을 빼면 다음과 같습니다.

```xml
<default class="sts3215">
  <joint damping="0.60" frictionloss="0.052" armature="0.028"/>
  <position kp="998.22" kv="2.731" forcerange="-2.94 2.94"/>
</default>
```

`default`는 여러 줄이 함께 쓸 기본값을 적는 태그이고 `class`는 그 묶음의 이름입니다. `class="sts3215"`라고 적은 줄은 자기 줄에 없는 속성만 이 묶음에서 가져옵니다. 그래서 어깨 모터는 2.94N·m까지 비틀 수 있습니다. `sts3215`는 모터의 제품 이름이고, 여섯 모터가 이 묶음을 씁니다.

**처음 보는 로봇 파일에서도 어느 몸체가 어디에 붙어 있는지, 관절이 어디까지 도는지, 모터가 얼마나 세게 비트는지 읽을 수 있습니다.** 이 과정의 파일에 없던 태그는 `default`, 4절에서 볼 `mesh`, 몸체의 질량을 직접 적는 `inertial` 셋뿐입니다.

처음 보는 속성은 건너뛰어도 됩니다. `quat`는 방향을 나타내는 네 수(4단원), `armature`와 `frictionloss`는 모터 안의 관성과 마찰입니다. 둘째 줄의 `option`은 시간 간격을 0.005초로 정하고, [MuJoCo 4.1.0 문서가 새 모델에 권하는 계산 방법](https://mujoco.readthedocs.io/en/4.1.0/modeling.html#tuning-defaults)을 고릅니다.

## 4. 보이는 형상과 부딪히는 형상 나눠 보기

부품 하나를 형상 두 줄로 적은 곳이 많습니다. 위팔의 129번째 줄과 131번째 줄에서 위치와 방향, 색을 빼면 이렇습니다.

```xml
<geom type="mesh" class="visual" mesh="upper_arm_so101_v1"/>
<geom type="box" class="collision" size="0.01 0.02 0.015"/>
```

작은 삼각형을 이어 붙여 만든 모양을 **메시**(mesh)라고 하고, 부품의 모양을 담은 파일에서 불러옵니다. 그런데 상자는 왜 또 있을까요?

3절처럼 묶음을 찾아보면 `visual`에는 `group="2"`, `collision`에는 `group="3"`이 있습니다. 뷰어에서 한꺼번에 켜고 끄는 번호입니다. 뷰어의 빈 곳을 클릭하고 `3`과 `4`를 눌러 숨어 있던 형상을 켠 다음, `2`를 눌러 보이던 형상을 끄세요. 왼쪽 메뉴의 **Group enable**에도 같은 번호가 있습니다.

![왼쪽은 구멍과 나사까지 보이는 노란 로봇팔, 오른쪽은 같은 자세의 회색 상자들과 빨간 집게입니다. 받침은 왼쪽에만 있습니다.](img/robot-arm-shapes.png)

`visual` 형상은 보이기만 하고, 부딪히는 일은 상자처럼 빨리 계산할 수 있는 모양이 맡습니다. 물건을 잡는 집게에만 부딪히는 메시(4번)가 있고, 받침에는 부딪히는 형상이 없습니다. 형상 51개 가운데 부딪히는 것은 바닥까지 31개입니다. 창을 닫으세요.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬었다가 5절부터 이어도 됩니다.

## 5. qpos에 넣을 때와 ctrl에 넣을 때 비교하기

파이썬에서 어깨를 −60도로 보내려면 각도를 어디에 넣어야 할까요? [arm.py](arm.py)는 1번에서 `qpos`에만, 2번에서 `ctrl`에만 넣습니다.

```python
data.joint("shoulder_lift").qpos[0] = goal
data.actuator("shoulder_lift").ctrl[0] = goal
```

어깨는 몇 도에 있을까요? 빈칸을 채우고 실행하세요. 12단원 끝에서 적은 예상은 첫째 줄의 가운데 칸입니다.

| −60도를 넣은 곳 | 0초 | 0.5초 | 1초 |
| --- | --- | --- | --- |
| `qpos` | | | |
| `ctrl` | | | |

```bash
uv run --locked python tutorials/00-mujoco/arm.py
```

```text
              0 s   0.5 s    1 s
1 only qpos  -60.0    0.9    0.0 deg
2 only ctrl    0.0  -60.3  -60.0 deg
```

두 줄이 위와 같으면 적어 둔 표와 비교하세요.

1번에서 어깨는 시간이 흐르기도 전에 −60도에 놓였습니다. 하지만 `ctrl`은 여전히 0이라서 모터가 0도로 되돌렸습니다. 2번에서는 모터가 어깨를 −60도로 돌렸습니다. 0.5초의 0.9와 −60.3은 목표를 지나쳐 흔들리는 중에 잰 값입니다(11단원의 오버슈트).

**팔을 움직이려면 `ctrl`에 넣고, `qpos`는 시작 자세를 정할 때 씁니다.** 실제 로봇에는 `qpos`에 값을 넣을 방법이 없습니다.

## 6. 팔이 들 수 있는 무게 계산하기

앞으로 쭉 뻗은 팔은 몇 kg까지 들 수 있을까요? 어깨의 `shoulder_lift` 모터가 팔과 물건의 무게를 모두 버팁니다.

![앞으로 뻗은 로봇팔을 옆에서 본 그림. 어깨 축의 모터는 최대 2.94N·m, 팔 자신의 무게를 버티는 토크는 0.91N·m, 어깨 축에서 손끝까지의 수평 거리는 0.411m입니다.](img/robot-arm-lift.png)

2.94N·m는 3절에서 읽은 한계이고, 0.91N·m는 10단원처럼 `qfrc_bias`에서 읽었습니다. 물건에 쓸 수 있는 토크는 2.94 − 0.91 = 2.03N·m입니다. 물건 1kg을 버티는 토크는 9.81 × 0.411 = 4.03N·m입니다. 답을 계산한 뒤 0.2kg, 0.4kg, 0.6kg 가운데 무엇을 들면 모터가 버티지 못할지 고르세요.

```bash
uv run --locked python tutorials/00-mujoco/lift.py
```

```text
arm alone 0.91 N m  distance 0.411 m
load 0.0 kg  motor 0.91 N m  sag  0.05 deg
load 0.2 kg  motor 1.72 N m  sag  0.10 deg
load 0.4 kg  motor 2.52 N m  sag  0.14 deg
load 0.6 kg  motor 2.94 N m  sag 12.17 deg
```

첫 줄은 그림의 두 수입니다. `motor`는 모터가 낸 토크, `sag`는 2초 뒤 어깨가 목표보다 처진 각도입니다. 숫자가 위와 같으면 계산과 비교하세요.

**이 자세에서 들 수 있는 무게는 2.03 ÷ 4.03 = 0.50kg입니다.** 일상에서처럼 kg으로 적은 무게입니다. 0.6kg에는 0.91 + 0.6 × 4.03 = 3.33N·m가 필요해서 모터가 2.94N·m에서 포화됐고, 팔은 집게가 바닥에 닿을 때까지 처졌습니다. 로봇의 설명서에 적힌 **가반하중**(payload)은 어느 자세로든 움직이면서 들어도 되는 무게라서, 가만히 버티는 이 한계보다 작습니다. 2.94N·m도 계산으로 정한 값이라 실제 팔의 한계는 재어 봐야 압니다.

[lift.py](lift.py)는 물건을 넣는 대신 그 무게가 어깨를 비트는 토크만 더합니다. 10단원에서처럼 공을 달아도 `inertial`이 있는 몸체는 무거워지지 않기 때문입니다.

```python
data.joint("shoulder_lift").qfrc_applied[0] = load * 9.81 * distance
```

`qfrc_applied`는 모터가 아닌 다른 것이 관절을 비트는 토크입니다. 1절에서처럼 +는 어깨를 숙이는 쪽입니다.

## 7. 처음 보는 파일에서 여섯 수 맞히기

실행하기 전에 여섯 수를 맞힐 수 있을까요? 설명 없이 [read_first.xml](read_first.xml)을 읽어 봅시다. 색과 배경, 조명은 뺐습니다.

```xml
<mujoco model="read_first">
  <compiler angle="radian"/>

  <worldbody>
    <geom name="floor" type="plane" size="1 1 0.1"/>

    <body name="ball" pos="0.5 0 0.4">
      <freejoint name="ball"/>
      <geom name="ball" type="sphere" size="0.05" mass="0.2"/>
    </body>

    <body name="post" pos="0 0 0.25">
      <geom name="post" type="box" size="0.02 0.02 0.25"/>
      <body name="arm" pos="0 0.05 0.25">
        <joint name="elbow" type="hinge" axis="0 -1 0" damping="0.05"/>
        <geom name="arm" type="capsule" size="0.02" mass="0.3" fromto="0 0 0  0.3 0 0"/>
      </body>
    </body>
  </worldbody>

  <actuator>
    <position name="elbow" joint="elbow" kp="5" kv="0.45" ctrlrange="-1.5 1.5"/>
  </actuator>
</mujoco>
```

몸체, 형상, 관절, `qpos`의 숫자, 자유도, 구동기는 몇 개인가요? `elbow`에 양수를 명령하면 팔은 올라갈까요, 내려갈까요? 적었으면 프로그램을 복사합니다.

```bash
cp tutorials/00-mujoco/count.py logs/count.py
```

복사본의 `file`을 `"tutorials/00-mujoco/read_first.xml"`로 고쳐 저장하고 실행하세요.

```bash
uv run --locked python logs/count.py
```

<details>
<summary>답</summary>

```text
bodies          4
shapes          4
joints          2
numbers in qpos 8
ways to move    7
actuators       1
```

몸체는 월드, `ball`, `post`, `arm`입니다. `qpos`는 자유 관절의 7개와 회전 관절의 1개로 8개이고 자유도는 6 + 1 = 7입니다. 축이 `0 -1 0`이므로 오른손 법칙에 따라 양수는 팔을 올립니다.

</details>

**실험실에서 해 보기** · [실험실](lab.html#read)의 `13 · 처음 보는 파일`에서 **구동기(actuator)** 아래의 `elbow`에 45도, 즉 0.785를 적으세요. 팔은 45도에 설까요? **실행**을 누르면 11단원의 막대처럼 조금 못 미친 41.2도에 멈춥니다. **해 볼 일**은 두 가지입니다.

- 구동기 elbow로 팔을 0.7rad 넘게 올려 세우세요.
- 공이 팔 위에 떨어지게 하세요.

## 8. 책상 Scene 읽기

1장에서 쓰는 [desk_v0.xml](../../scenes/desk_v0.xml)에는 같은 팔과 블록 다섯 개, 블록을 담을 통 두 개가 책상 위에 있습니다.

```bash
uv run --locked python -m mujoco.viewer --mjcf=scenes/desk_v0.xml
```

터미널의 `empty prefix` 경고는 무시하세요. `Tab`과 `Shift+Tab`으로 메뉴를 접고 둘러본 뒤 창을 닫으세요. 이 파일에서 처음 보는 태그는 셋입니다. `model`은 다른 파일에 이름을 붙이고, `attach`는 그 파일의 몸체를 안에 든 것까지 가져와 붙입니다. `frame`은 안에 든 것을 통째로 옮겨 팔을 책상 위에 올립니다.

파란 블록 `block_blue_0`의 `geom`에는 모양도 질량도 마찰계수도 없습니다. 몸체에 `childclass`로 묶음을 정하면, 그 안에서 `class`가 없는 줄은 모두 그 묶음을 쓰기 때문입니다. 파일을 편집기로 열어 세 값을 찾으세요. 블록이 책상에 닿으면 마찰계수로 얼마를 쓸까요?

<details>
<summary>풀이</summary>

101번째 줄의 몸체에 `childclass="block"`이 있습니다. 46번째 줄의 `<default class="block">`을 찾아가면 `type="box"`, `mass="0.1"`과 마찰계수 0.5가 나옵니다. 60번째 줄의 책상 `desk`에는 마찰계수가 없으므로 1이고, 닿으면 둘 가운데 큰 1을 씁니다(9단원).

</details>

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 손끝(end effector) | 물건을 다루는 팔의 끝 | 집게 |
| `include` | 다른 파일의 내용을 그 자리에 넣는 태그 | `scene.xml` |
| `default`, 클래스(`class`) | 여러 줄이 함께 쓸 기본값을 적는 태그, 그 묶음의 이름 | `sts3215` |
| `inertial` | 몸체의 질량을 직접 적는 태그. 있으면 형상의 질량은 세지 않음 | 로봇팔의 몸체 |
| 메시(mesh) | 작은 삼각형을 이어 붙여 만든 모양 | 노란 부품 |
| `group` | 뷰어에서 한꺼번에 켜고 끄는 형상의 번호 | 숫자 키 `2`, `3`, `4` |
| 들 수 있는 무게 | 정한 자세에서 팔이 가만히 버틸 수 있는 가장 큰 무게(kg) | 0.50kg |
| 가반하중(payload) | 어느 자세로든 움직이면서 들어도 되는 무게(kg). 가만히 버티는 한계보다 작음 | 6절 |
| `qfrc_applied` | 모터가 아닌 다른 것이 관절을 비트는 토크 | `lift.py` |
| `attach`, `frame` | 다른 파일의 몸체를 가져와 붙이는 태그, 안에 든 것을 통째로 옮기는 태그 | 책상 위의 팔 |
| `childclass` | 몸체 안에서 `class`가 없는 줄이 쓸 묶음을 정하는 속성 | `block_blue_0` |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 슬라이더의 수는 바뀌는데 팔이 움직이지 않습니다. | 시간이 멈춰 있습니다. `Space`를 누르세요. |
| 팔이 바닥에 걸리거나 뒤로 넘어가 그림과 다릅니다. | 여러 슬라이더가 0에서 벗어나 있습니다. **Clear all**을 클릭하면 모두 0으로 돌아갑니다. |
| 4절에서 숫자 키를 눌러도 화면이 그대로입니다. | 키보드 오른쪽의 숫자판을 눌렀습니다. 글자 키 위에 있는 숫자 키를 누르세요. |
| 4절에서 팔이 사라지고 검은 점만 남습니다. | `2`만 눌렀습니다. `3`과 `4`도 누르세요. 검은 점은 카메라의 렌즈입니다. |
| `FAIL could not fetch robotstudio_so101` | 인터넷에 연결되어 있지 않습니다. 연결한 뒤 1절의 첫 명령을 다시 실행하세요. |
| `Error opening file '.menagerie/models/...'` | 로봇팔을 내려받지 않았습니다. 1절의 첫 명령을 실행하세요. |
| 빈 창에 `Error opening file 'assets/...'`가 나옵니다. | `logs/so101.xml`을 뷰어로 열었습니다. 메시 파일은 원래 폴더에만 있으므로 뷰어로는 1절의 `scene.xml`을 여세요. |
| `logs/count.py`가 여전히 9와 51을 출력합니다. | `file`을 고치지 않았거나 저장하지 않았습니다. |
| 뷰어의 창이 열리지 않습니다. | [실험실](lab.html)의 **내 컴퓨터의 모델 폴더 열기**에서 로봇팔이 든 폴더 `robotstudio_so101-8b739c94709abfe1`을 고르세요. 브라우저에서 같은 슬라이더로 움직일 수 있습니다. `.menagerie`가 보이지 않으면 숨긴 폴더를 표시하도록 바꾸세요. |

## 확인하고 넘어가기

1. `so101.xml`에서 여섯 관절의 축은 모두 `0 0 1`입니다. 그런데 `shoulder_pan`은 팔을 좌우로 돌리고 `shoulder_lift`는 숙입니다. 까닭은 무엇일까요?
2. `ctrl`에 라디안 대신 도를 넣어 `data.actuator("shoulder_lift").ctrl[0] = -60`을 실행했습니다. 어깨는 몇 도에서 멈출까요?
3. 뷰어에서 처음 본 자세에서는 팔 자신의 무게를 버티는 토크가 0.57N·m이고 어깨 축에서 손끝까지의 수평 거리가 0.322m입니다. 몇 kg까지 들 수 있나요?
4. 아무것도 들지 않은 어깨도 0.05도 처졌습니다. 0.91N·m와 `kp` 998.22로 이 각도를 계산해 보세요.

<details>
<summary>답</summary>

1. 축도 4단원의 `pos`처럼 몸체의 좌표계에서 잽니다. `upper_arm`은 `quat`로 돌아가 있어서 그 몸체의 z 방향이 월드에서는 옆을 가리킵니다.
2. −100도입니다. MuJoCo는 −60을 라디안으로 읽고 `ctrlrange`의 끝인 −1.745rad로 자릅니다. 오류는 나오지 않습니다.
3. (2.94 − 0.57) ÷ (9.81 × 0.322) = 0.75kg입니다. 팔과 손끝이 어깨 축에 더 가까워서 뻗었을 때보다 무거운 물건을 듭니다. `lift.py`의 복사본에서 `shoulder`와 `elbow`를 `0`으로, `loads`를 `[0.7, 0.8]`로 고치면 0.7kg은 버티고 0.8kg은 버티지 못합니다.
4. 남는 오차는 버티는 토크 ÷ `kp`입니다(11단원). 0.91 ÷ 998.22 = 0.00091rad, 즉 0.05도입니다.

</details>

## 다음에 읽을 장

공 하나가 떠 있는 다섯 줄짜리 파일에서 시작해, 이제 다른 사람이 만든 로봇팔 파일을 읽고 그 팔이 들 수 있는 무게를 계산할 수 있습니다. 궁금한 것부터 골라 읽으세요.

| 궁금한 것 | 읽을 장 | 읽기 전에 알아 둘 것 |
| --- | --- | --- |
| 팔이 처지지 않게 하려면? | [05 · MuJoCo 동역학](../05-dynamics/README.md) | "위치가 같은데 속도는 다를 수 있습니다"와 접혀 있는 계산 연습은 건너뛰어도 됩니다. `qacc`는 각속도가 1초마다 바뀌는 양(각가속도)이고, Euler 적분기는 2단원의 두 식으로 다음 스텝을 구하는 방법입니다. `if compensate:`는 버티는 토크를 미리 더하기로 했을 때만 다음 줄을 실행하고, `+=`는 왼쪽 변수에 오른쪽 값을 더합니다. |
| 손끝을 원하는 좌표로 보내려면 관절을 몇 도씩 돌려야 할까요? | [두 관절 로봇팔](../01-control/README.md)의 3절 | 이 팔은 0도에서 x 방향으로 뻗어 있어서 x는 코사인으로, y는 사인으로 구합니다. `acos`와 `atan2`는 코사인이나 좌표에서 거꾸로 각도를 구하는 함수입니다. |
| 사진 속 블록은 책상 어디에 있을까요? | [05 선택 실습 · 카메라](../05-camera/README.md) | `fovy`는 카메라가 위아래로 보는 각도이고, `compiler`와 관계없이 도 단위입니다. `tan`은 사인을 코사인으로 나눈 값입니다. |
| 같은 책상 여러 개를 한꺼번에 계산하려면? | [02 · MJWarp와 CUDA](../02-warp/README.md) | 여기서 **월드**는 시뮬레이션 하나를 통째로 가리킵니다. |
| 로봇에게 과제를 주고 점수를 매기려면? | [03 · Gymnasium](../03-gymnasium/README.md) | `seed`는 무작위로 뽑는 수를 매번 똑같게 만드는 번호입니다. |
| 토크를 정하는 프로그램을 MuJoCo와 따로 실행하려면? | [00 · ROS 2 처음부터](../00-ros2/README.md) | ROS 2를 설치한 Ubuntu나 저장소의 Docker 이미지에서 실행합니다. |

마지막으로 하나를 예상해 보세요. 어깨와 팔꿈치를 돌려 손끝을 책상의 한 점에 대는 방법은 하나뿐일까요? 답은 [두 관절 로봇팔](../01-control/README.md)의 3절에 있습니다.
