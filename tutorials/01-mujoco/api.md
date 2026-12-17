# Python으로 관절, 손끝, 접촉력 읽기

[1장](README.md) · [MJCF 작성](mjcf.md) · [태그와 속성](reference.md) · [URDF 변환](urdf.md)

파란 블록이 책상 위에 가만히 있어도 힘이 작용할까요? [inspect_scene.py](inspect_scene.py)는 [책상 Scene](../../scenes/desk_v0.xml)을 읽어 블록의 위치, 어깨 회전에 따른 손끝의 이동, 책상이 블록을 받치는 힘을 확인합니다. 창이나 GPU 없이 실행할 수 있습니다.

```sh
uv run --locked python scripts/fetch_model.py
uv run --locked python tutorials/01-mujoco/inspect_scene.py
```

MuJoCo 4.1.0에서 얻은 결과입니다. 마지막 자리는 계산 환경에 따라 달라질 수 있습니다.

```text
nq=41 nv=36 nu=6 nsensor=0
block_blue_0: qpos[34:41] qvel[30:36]
shoulder_lift: ctrl[1]=-0.22 rad
J=(3, 36) dy/dpan=-0.1800 m/rad
t=0.500 s drift=0.108 mm normal=0.981 N
```

## 1. 이름으로 찾고 필요한 값만 복사하세요

예제에서 `import mujoco as mj`, `import numpy as np`로 두 라이브러리에 짧은 이름을 붙였습니다. `m`은 Scene을 컴파일한 모델, `d`는 이번 실험의 상태와 계산 결과입니다. 같은 모델에 `mj.MjData(m)`를 여러 개 만들면 원래 자세를 보존한 채 다른 자세를 테스트할 수 있습니다.

| 하고 싶은 일 | 호출 | 확인할 값이나 효과 |
| --- | --- | --- |
| XML 파일 또는 문자열 읽기 | `mj.MjModel.from_xml_path(path)`, `mj.MjModel.from_xml_string(xml)` | 성공하면 `MjModel`을 돌려줍니다. `path`에는 파일 경로 문자열을 넣습니다. |
| 초기화하기 | `mj.mj_resetData(m, d)`, `mj.mj_resetDataKeyframe(m, d, m.key("ready").id)` | 각각 기본 상태와 저장된 준비 자세로 `d`를 되돌립니다. |
| 좌표와 센서값 갱신하기 | `mj.mj_forward(m, d)` | 시간은 그대로 두고 현재 상태로 파생값을 계산합니다. 초기화나 `qpos` 직접 변경 뒤에 호출하세요. |
| 시간 진행하기 | `mj.mj_step(m, d, nstep=100)` | 100스텝 진행합니다. 마지막 자세의 좌표를 읽을 때 `mj_forward`로 다시 맞춥니다. |
| 질량과 실제 위치 찾기 | `m.body("block_blue_0").mass[0]`, `d.body("block_blue_0").xpos` | 모델의 질량(kg)과 현재 월드 좌표(m)입니다. `m.body(...).pos`는 모델에서 부모 기준으로 정의한 값입니다. |
| 제어 입력 찾기 | `d.ctrl[m.actuator("shoulder_lift").id]` | SO-101의 위치 제어기는 목표 각도(rad)를 받습니다. 현재 각도는 `d.joint("shoulder_lift").qpos[0]`으로 따로 확인합니다. |

### 왜 위치와 속도의 배열 길이가 다를까요?

파란 블록의 자유 관절 하나는 위치 3개와 방향을 나타내는 쿼터니언 4개를 사용합니다. 속도는 선속도 3개와 각속도 3개입니다. 팔과 집게의 회전 관절 6개를 더하면 `nq = 6 + 5 × 7 = 41`, `nv = 6 + 5 × 6 = 36`입니다. `nu = 6`은 제어 입력 수입니다.

`inspect_state`는 이름이 없는 자유 관절을 `m.body("block_blue_0").jntadr[0]`으로 찾습니다. 이 값은 해당 물체의 첫 관절 번호입니다. 이 관절의 위치와 속도가 어디서 시작하는지는 각각 `m.jnt_qposadr`와 `m.jnt_dofadr`에서 찾습니다. 이 Scene에서 위치는 `qpos[34:41]`, 속도는 `qvel[30:36]`입니다. 파이썬 슬라이스는 오른쪽 끝 번호를 포함하지 않습니다.

**기록할 때는 복사하세요.** `before = d.body("block_blue_0").xpos`는 MuJoCo가 갱신하는 메모리를 계속 가리킵니다. 처음 위치와 마지막 위치를 비교하려면 `before = d.body("block_blue_0").xpos.copy()`로 저장하세요.

## 2. 손끝의 움직임과 접촉력을 수치로 확인하세요

**손끝** · `check_jacobian`에서 자코비안은 각 관절의 속도가 손끝 속도에 얼마나 기여하는지 나타내는 표입니다. 위치에 해당하는 3행은 x, y, z축이고 36열은 `qvel` 순서입니다.

```python
jac = np.zeros((3, m.nv))
mj.mj_jacSite(m, d, jac, None, m.site("gripperframe").id)
column = int(m.joint("shoulder_pan").dofadr[0])
```

함수가 미리 만든 `jac` 배열을 채웁니다. `None`은 회전에 대한 표를 생략한다는 뜻입니다. `jac[1, column]`이 −0.18 m/rad이므로 준비 자세에서 다른 관절을 고정하고 어깨를 +0.01 rad 돌리면 손끝의 y좌표는 약 1.8 mm 감소합니다. 이 근사는 현재 자세 근처에서만 유효합니다. 예제는 어깨를 실제로 0.000001 rad 돌린 뒤 좌표 변화량을 회전량으로 나눈 값과 비교합니다.

**책상** · `check_support`는 `enumerate(d.contact)`로 접촉 번호와 정보를 함께 읽고 `contact.geom`에서 책상과 파란 블록 쌍을 고릅니다. `mj.mj_contactForce(m, d, i, force)`는 길이 6인 배열에 **접촉 좌표계**의 힘 3개와 토크 3개를 씁니다. 첫 값 `force[0]`이 접촉면에 수직인 힘입니다. 이 Scene에서는 평평한 책상과 블록 사이의 각 접촉점에서 그 값을 더할 수 있습니다.

0.5초 뒤 법선력 합계는 약 0.981 N입니다. 블록 무게 `0.1 kg × 9.81 m/s²`와 1% 이내로 맞는지 검사합니다. `drift`는 처음과 마지막 중심 좌표 사이의 거리입니다. 시뮬레이션 도중 처음 위치에서 가장 멀리 벗어난 거리는 [Scene 검사](../../scripts/check_scene.py)의 `check_state`가 매 스텝 확인합니다.

## 3. 센서가 있는 모델로 바꿔 보세요

책상 Scene은 `nsensor=0`입니다. 좌표와 접촉력은 센서 태그 없이도 계산됩니다. [진자 예제](pendulum.xml)에는 각도를 읽는 `<jointpos name="angle" .../>`가 있습니다. 저장소 루트에서 `uv run --locked python`을 실행하고 다음 코드를 입력하세요.

```python
import mujoco as mj
import numpy as np

m = mj.MjModel.from_xml_path("tutorials/01-mujoco/pendulum.xml")
d = mj.MjData(m)
mj.mj_resetDataKeyframe(m, d, m.key("start").id)
mj.mj_forward(m, d)
print(d.sensor("angle").data[0])
drive = m.actuator("drive")
d.ctrl[drive.id] = np.clip(0.3, *drive.ctrlrange)
mj.mj_step(m, d, nstep=100)
mj.mj_forward(m, d)
print(d.time, d.ctrl[drive.id], d.sensor("angle").data[0])
```

처음 각도는 0.5 rad입니다. `np.clip`이 입력 0.3을 이 모터의 상한 0.2로 제한합니다. 이 예제는 기어비가 1인 모터이므로 0.2 N·m의 토크를 가합니다. 100스텝 뒤에는 약 0.2초, 입력 0.2, 각도 0.678 rad가 표시됩니다. 책상 Scene과 시간 간격도 제어 방식도 다릅니다. 입력을 0으로 바꾸고 초기화부터 다시 실행해 보세요.

## 4. 작업별로 도구 고르기

| 도구 | 바로 써 볼 표현 | 용도 |
| --- | --- | --- |
| Python 내장 함수 | `len(d.ctrl)`, `range(m.nbody)`, `enumerate(d.contact)` | 길이 확인, 물체 번호 순회, 접촉 번호와 값 함께 읽기 |
| Python 내장 함수 | `zip(names, values, strict=True)`, `sum(values)`, `any(flags)`, `all(flags)` | 이름과 값을 짝짓고 개수 불일치 찾기, 합계 및 조건 판정 |
| Python 표준 라이브러리 | `pathlib.Path`, `xml.etree.ElementTree.parse`, `csv.DictWriter` | 파일 경로 조합, XML 구조 확인, 한 스텝당 한 행씩 기록 |
| NumPy | `np.linalg.norm(end - start)`, `np.isfinite(d.qpos).all()`, `np.testing.assert_allclose(a, b, atol=1e-6)` | 거리, NaN·무한대, 부동소수점 오차 검사 |
| MuJoCo | `mj.mj_differentiatePos(m, vel, dt, q1, q2)`, `mj.mj_integratePos(m, q, vel, dt)` | 쿼터니언을 고려해 두 자세로부터 속도(`nv`) 구하기, 속도로 자세(`nq`) 갱신하기. 두 번째 함수는 `q`를 직접 변경합니다. |
| MuJoCo 렌더러 | `mj.Renderer(m)`, `renderer.update_scene(d)`, `renderer.render()` | [Scene을 픽셀 배열로 받아 PNG 저장](../../scripts/render_scene.py) |
| 외부 라이브러리 | [MuJoCo Warp](../02-warp/README.md), [Gymnasium](../03-gymnasium/README.md), [Gymnasium-Robotics](../04-robotics/README.md) | 여러 월드 병렬 계산, 환경의 행동과 보상 정의, 로봇 목표 도달 실습 |

공식 자료 · [Python 내장 함수](https://docs.python.org/ko/3/library/functions.html) · [표준 라이브러리](https://docs.python.org/ko/3/library/) · [NumPy](https://numpy.org/doc/stable/reference/) · [MuJoCo Python 바인딩](https://mujoco.readthedocs.io/en/stable/python.html) · [MuJoCo 함수 목록](https://mujoco.readthedocs.io/en/stable/APIreference/APIfunctions.html)
