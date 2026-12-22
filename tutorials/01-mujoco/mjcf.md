# 처음부터 MJCF 작성하기 · 모터가 달린 진자

[1장](README.md) · [태그와 속성 사전](reference.md) · [VS Code 설정](editors.md) · [완성 XML](pendulum.xml) · [실행 코드](swing.py)

같은 막대를 같은 각도에서 놓고 한 번은 중력에 맡기고, 다음에는 모터로 밀어 봅니다. 0.2초 뒤에는 어느 쪽 끝이 높을까요? 이 예제는 로봇 파일을 내려받지 않고도 실행할 수 있습니다.

```sh
uv run --locked python tutorials/01-mujoco/swing.py
```

```text
torque=0.0 t=0.200 angle=0.0795 z=0.1506
torque=0.2 t=0.200 angle=0.6782 z=0.1943
```

토크를 가한 쪽이 약 4.37 cm 높습니다. 이제 [완성 파일](pendulum.xml)을 옆에 열고 같은 구조를 직접 만들어 보세요. 실험용 파일은 `logs/my-pendulum.xml`로 저장하면 원본을 유지할 수 있습니다.

## 1. 월드와 단위 정하기

MJCF는 XML로 물리 모델을 적는 MuJoCo의 형식입니다. 꺾쇠 속 이름이 **태그**, `이름="값"`이 **속성**입니다. 여는 태그는 같은 이름으로 닫고, 자식이 없으면 `/>`로 끝냅니다. 아래가 첫 파일 전체입니다.

```xml
<mujoco model="pendulum">
  <compiler angle="radian" autolimits="true"/>
  <option timestep="0.002" gravity="0 0 -9.81"/>
  <worldbody>
  </worldbody>
</mujoco>
```

- 이 실습에서는 길이 m, 질량 kg, 시간 s를 일관되게 씁니다. `gravity`의 세 수는 x, y, z 방향 가속도입니다. 음의 z 방향으로 물체가 떨어집니다.
- `timestep`은 한 스텝에 진행할 시뮬레이션 시간입니다. 여기서는 100스텝이 0.2초입니다.
- `angle="radian"`을 명시해 관절 범위의 단위를 고정합니다. MJCF에서 이 설정의 기본값은 `degree`입니다. Python에서 이 회전 관절의 상태는 rad 단위입니다.

## 2. 지지대와 움직이는 막대 만들기

다음을 `<worldbody>`와 `</worldbody>` 사이에 넣습니다. 먼저 몸체를 중첩해 부모와 자식 관계를 적고, 움직여야 하는 자식 안에 관절을 둡니다.

```xml
<body name="base">
  <geom type="box" pos="0 0.041 0.35" size="0.03 0.03 0.02" mass="0.5"/>
  <body name="arm" pos="0 0 0.35">
    <joint name="pivot" type="hinge" axis="0 1 0" range="-1 1" damping="0.02"/>
    <geom name="bar" type="box" pos="0 0 -0.1" size="0.01 0.01 0.1"
          mass="0.3" rgba="0.2 0.5 0.9 1"/>
    <site name="tip" pos="0 0 -0.2" size="0.01"/>
  </body>
</body>
```

| 이름 | 기준 좌표계와 의미 |
| --- | --- |
| `base` | 관절이 없으므로 월드에 고정됩니다. 지지대 형상의 `pos`는 지지대 자체의 중심만 옮깁니다. |
| `arm` | 부모 `base` 원점에서 위로 35 cm에 몸체 원점을 둡니다. |
| `pivot` | `pos`를 생략해 몸체 원점에서 y축으로 회전합니다. 범위는 ±1 rad입니다. `autolimits`가 범위로부터 제한 사용을 추론하고 `damping`이 회전 속도에 비례해 운동을 줄입니다. |
| `bar` | 원점 아래 10 cm에 중심을 둡니다. 상자의 세 반길이를 두 배로 하면 2 × 2 × 20 cm입니다. 이 예제에서는 형상과 질량으로 관성을 계산합니다. |
| `tip` | 막대 끝에 붙인 측정점입니다. 질량이나 충돌을 추가하지 않습니다. |

각도가 0이면 끝점 높이는 0.35 − 0.2 = 0.15 m입니다. 각도 θ만큼 기울면 높이는 `0.35 - 0.2 * cos(θ)`가 됩니다. `swing.py`는 이 식과 MuJoCo 좌표를 대조합니다. 부모의 `pos`를 바꾸는 경우와 자식 형상의 `pos`만 바꾸는 경우를 구분하세요. 지지대의 y 0.041은 막대와 부딪히지 않게 뒤로 물린 거리입니다.

## 3. 모터, 센서, 시작 자세 연결하기

다음 세 묶음은 `</worldbody>` **뒤**와 `</mujoco>` 사이에 둡니다. 관절 이름 `pivot`을 두 군데에서 참조합니다.

```xml
<actuator>
  <motor name="drive" joint="pivot" gear="1" ctrlrange="-0.2 0.2" forcerange="-0.2 0.2"/>
</actuator>
<sensor>
  <jointpos name="angle" joint="pivot"/>
</sensor>
<keyframe>
  <key name="start" qpos="0.5" ctrl="0"/>
</keyframe>
```

`motor`는 직접 구동기입니다. 여기서는 전달비가 1이므로 입력 0.2가 관절에 0.2 N·m의 토크로 작용합니다. `ctrlrange`는 입력, `forcerange`는 구동기 출력 한계입니다. SO-101의 `position` 구동기는 목표 각도를 받으므로 같은 숫자의 의미가 달라집니다. `jointpos`는 실제 회전각을 읽습니다.

`key`는 초기 상태를 저장합니다. 모델을 읽은 직후에 자동으로 적용되지 않으므로 [실행 코드](swing.py)에서 `mj_resetDataKeyframe`으로 `start`를 불러온 뒤 `data.ctrl`에 입력을 씁니다. 두 실험 사이에는 같은 키프레임을 다시 적용합니다.

## 4. 직접 쓴 파일 검사하기

저장소 루트에서 실행하세요. 이 명령은 위에서 작성한 **복사본**을 읽습니다.

```sh
uv run --locked python - <<'PY'
import mujoco as mj
m = mj.MjModel.from_xml_path("logs/my-pendulum.xml")
d = mj.MjData(m)
mj.mj_resetDataKeyframe(m, d, m.key("start").id)
mj.mj_forward(m, d)
print(m.nq, m.nv, m.nu, m.nsensor)
print(d.site("tip").xpos.round(4))
PY
```

정상이라면 `1 1 1 1`과 약 `[-0.0959 0.0 0.1745]`가 나옵니다. `qpos="0.5"`를 `qpos="0"`으로 바꾸고 다시 실행하면 끝점이 `[0 0 0.15]`로 내려옵니다.

| 증상 | 먼저 볼 곳 |
| --- | --- |
| 이름을 찾지 못함 | `joint="pivot"`과 `<joint name="pivot">`의 철자, 대소문자를 대조합니다. |
| 크기가 두 배 | 상자와 원통의 `size`에서 반길이를 쓰는 항목을 확인합니다. |
| 막대가 움직이지 않음 | 움직일 `body`에 관절을 두었는지, 키프레임을 불러왔는지, `mj_step`을 호출했는지 확인합니다. |
| 좌표가 한 스텝 늦음 | 마지막 스텝 뒤 `mj_forward`로 파생값을 갱신합니다. |

더 읽기 · [공식 모델 작성법](https://mujoco.readthedocs.io/en/4.1.0/modeling.html) · [예제에 사용한 태그와 속성](reference.md) · [URDF로 옮기기](urdf.md) · [Python에서 읽고 제어하기](api.md)

[5장의 심화 실습](../05-dynamics/README.md)에서는 이 진자의 끝점 좌표를 직접 구하고, 막대를 0.5rad에 붙들어 둘 토크를 계산합니다.
