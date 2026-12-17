# MJCF와 URDF를 양방향으로 변환하기

[1장](README.md) · [진자 만들기](mjcf.md) · [태그와 속성](reference.md) · [변환 코드](convert.py)

URDF는 ROS에서 로봇의 링크와 관절 관계를 기술할 때 많이 쓰는 XML 형식입니다. MJCF는 로봇과 함께 접촉 조건, 모터, 센서, 주변 환경도 기술합니다. 여기서는 같은 진자를 두 형식으로 옮겨 보고 **어떤 값이 실제로 보존됐는지** 검사합니다.

## 1. 왕복 실습

저장소 루트에서 실행합니다. [변환기](https://pypi.org/project/mjcf-to-urdf/0.1.1/)가 포함된 자습서 전용 환경을 사용합니다.

```sh
uv sync --project tutorials --locked
uv run --project tutorials --locked python tutorials/01-mujoco/convert.py --out logs/pendulum
```

| 파일 | 확인할 내용 |
| --- | --- |
| [원본 pendulum.xml](pendulum.xml) | `base` 안에 `arm`이 있고 `pivot` 관절이 연결됩니다. |
| `logs/pendulum/pendulum.urdf` | 두 `link`와 이를 연결하는 `joint`가 형제 요소로 나옵니다. |
| `logs/pendulum/roundtrip.xml` | 다시 MuJoCo가 읽을 수 있는 MJCF입니다. 관성과 관절 한계가 명시되어 있습니다. |

기존 폴더를 덮어쓰지 않습니다. 두 번째 실행은 다른 경로를 쓰거나 `--out`을 빼세요. 후자는 임시 폴더에서 검사만 하고 끝납니다.

## 2. 같은 부분을 두 형식으로 읽기

아래는 생성한 URDF에서 뽑은 관절입니다. MJCF의 `<body name="arm" pos="0 0 0.35">`와 그 안의 `<joint>`를 나란히 보세요.

```xml
<joint name="pivot" type="revolute">
  <origin xyz="0 0 0.35" rpy="0 0 0" />
  <parent link="base" />
  <child link="arm" />
  <axis xyz="0 1 0" />
  <limit lower="-1" upper="1" effort="0.2" velocity="2.0" />
  <dynamics damping="0.02" />
</joint>
```

| MJCF | URDF | 변환할 때 확인할 점 |
| --- | --- | --- |
| `<mujoco>`와 중첩된 `body` | `<robot>`, `link`, `joint` | 단일 로봇의 루트 링크와 부모·자식 관계를 찾습니다. 부모에 고정한 몸체는 보통 `fixed` 관절로 연결합니다. |
| `hinge` / `slide` | `revolute` 또는 `continuous` / `prismatic` | 범위가 없는 회전 관절에는 `continuous`를 씁니다. 축은 관절 좌표계에서 비교합니다. |
| `body pos`, `joint pos`, `quat` | 관절의 `origin xyz rpy` | 관절 중심이 몸체 원점에서 떨어져 있으면 형상과 관성의 원점도 함께 옮겨야 합니다. URDF의 고정축 roll, pitch, yaw는 rad입니다. MJCF 쿼터니언 순서는 w, x, y, z입니다. |
| `geom` | `visual`과 `collision` | 표시와 충돌을 구분합니다. 예제 막대의 MJCF 반길이 `0.01 0.01 0.1`은 URDF 상자 전체 길이 `0.02 0.02 0.2`가 됩니다. |
| `inertial` 또는 형상에서 추정한 관성 | `inertial/origin`, `mass`, `inertia` | 질량 중심, 관성 텐서와 그 기준축을 함께 확인합니다. 축이 바뀌면 대각 원소만 복사할 수 없습니다. |
| `range`, `damping` | `limit lower upper`, `dynamics damping` | 회전은 rad, 이동은 m입니다. MJCF의 각도 단위와 관절 기준값 `ref`도 확인하세요. |
| `ctrlrange`, `forcerange`, `gear` | `limit effort velocity` | 모터 입력, 출력, 관절 토크와 속도는 각각 다릅니다. URDF의 `effort`는 MuJoCo 4.1에서 관절의 `actuatorfrcrange`로 들어옵니다. 구동기는 따로 추가합니다. |

## 3. URDF → MJCF

MuJoCo가 URDF를 직접 읽습니다. 다음 예는 1단계에서 만든 파일을 읽고 **고정 링크 이름을 남겨** 다른 XML로 저장한 뒤 새 파일을 다시 컴파일합니다. 자신의 URDF를 쓸 때는 입력 경로를 바꾸세요.

```sh
uv run --locked python - <<'PY'
from pathlib import Path
import mujoco as mj

src = Path("logs/pendulum/pendulum.urdf")
dst = src.with_name("imported.xml")
spec = mj.MjSpec.from_file(str(src))
spec.compiler.fusestatic = False
spec.compile()
with dst.open("x", encoding="utf-8", newline="\n") as file:
    file.write(spec.to_xml())
model = mj.MjModel.from_xml_path(str(dst))
print(model.njnt, model.nu, model.joint("pivot").range)
PY
```

예제의 출력은 `1 0 [-1.  1.]`입니다. 회전축은 남고 모터는 사라집니다. 다른 로봇에서는 `pivot`을 해당 관절 이름으로 바꾸세요. 고정 링크가 사라지는 경우 `fusestatic`, 표시 형상이 사라지면 `discardvisual`을 확인합니다. 원본이 Xacro이면 먼저 ROS 환경에서 `xacro robot.urdf.xacro > expanded.urdf`처럼 일반 URDF로 펼칩니다.

## 4. MJCF → URDF

`MjSpec.to_xml()`의 출력 형식은 MJCF입니다. 반대 방향은 [convert.py](convert.py)의 `export_pendulum`에서 외부 라이브러리 `mjcf-to-urdf==0.1.1`을 호출합니다. 인자로 XML 경로를 전달하면 URDF 문자열이 나옵니다.

```python
from mjcf_to_urdf import mjcf_file_to_urdf

text = mjcf_file_to_urdf("tutorials/01-mujoco/pendulum.xml")
```

이 버전의 변환기가 생략한 감쇠와 속도 한계를 예제에서 보완합니다. 감쇠는 컴파일한 모델에서 읽습니다. **속도 2 rad/s는 실습용 가정**입니다. 실제 로봇에는 구동기 사양과 제어기 제약을 확인해 값을 넣으세요. 토크 한계 0.2 N·m는 전달비가 1인 이 예제의 모터 출력 한계에서 옵니다. 이 코드는 진자의 `pivot` 관절을 대상으로 합니다. 다른 로봇에는 각 관절에 맞춰 한계와 감쇠를 따로 검토해야 합니다.

## 5. 호환성을 판정하는 방법

- **보존 확인** · 예제는 두 모델의 관절축, 범위, 감쇠, 질량, 질량 중심, 상자 크기를 비교합니다. −0.5, 0, +0.5 rad에서 막대의 월드 좌표와 회전 행렬, 관절 공간 질량 행렬도 대조합니다.
- **손실 확인** · 원본에 하나씩 있던 모터, 센서, 측정점, 키프레임은 왕복 뒤 0개입니다. 원래 토크를 가하는 실험을 재현하려면 해당 요소를 다시 연결하세요. XML을 읽을 수 있다는 사실만으로 동역학이 같다고 볼 수 없습니다.
- **ROS에서 확인** · ROS 환경에 `check_urdf`가 있다면 `check_urdf logs/pendulum/pendulum.urdf`로 트리를 검사하세요. ROS 2 Lyrical의 `urdf_parser_py`에서도 아래 명령으로 확인할 수 있습니다. 예제는 루트 `base`, 링크 2개, 관절 1개입니다. 이 파서는 `visual`과 `collision`의 선택 속성 `name`에 경고를 표시할 수 있습니다.

```sh
python3 - <<'PY'
from urdf_parser_py.urdf import URDF
r = URDF.from_xml_file("logs/pendulum/pendulum.urdf")
print(r.get_root(), len(r.links), len(r.joints))
PY
```

**SO-101에 적용한다면** [책상 전체](../../scenes/desk_v0.xml)에서 바닥, 블록, 수납장까지 내보내지 말고 `scripts/fetch_model.py`가 알려 준 로봇 폴더의 `so101.xml`부터 살펴보세요. 메시 경로는 원본 XML 위치, `meshdir`, URDF의 `package://` 해석 방법에 따라 달라집니다. 변환기가 메시 파일을 함께 복사한다고 가정하지 마세요. 목표 시스템에서 메시 경로와 축척, 회전축, 충돌 형상, 손끝 위치를 다시 확인합니다. 카메라, 접촉 제약, 제어기, 키프레임은 별도의 MJCF 파일로 관리하면 URDF를 다시 가져올 때 재사용하기 쉽습니다.

공식 자료 · [MuJoCo의 URDF 확장](https://mujoco.readthedocs.io/en/4.1.0/modeling.html#urdf-extensions) · [ROS 2 URDF 튜토리얼](https://docs.ros.org/en/lyrical/Tutorials/Intermediate/URDF/URDF-Main.html) · [변환기 범위와 제약](https://github.com/jeff-hykin/mjcf-to-urdf)
