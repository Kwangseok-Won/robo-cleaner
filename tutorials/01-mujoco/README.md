# 01 · 0.1초 동안 공과 블록은 얼마나 움직일까?

MuJoCo는 물체가 힘을 받거나 서로 닿을 때 위치와 속도가 어떻게 바뀌는지 계산합니다. 공중에 놓은 공과 [책상 위 파란 블록](../../docs/img/scene_v0.png)에 같은 시간 동안 중력이 작용하면 어떤 차이가 생길까요?

[준비](../README.md)를 마친 뒤 저장소 루트에서 실행합니다. 이 장은 CPU만 사용합니다. MuJoCo가 처음이라면 [00 · MuJoCo 처음부터](../00-mujoco/README.md)의 1–9단원을 먼저 읽으세요.

```bash
uv run --locked python tutorials/01-mujoco/step.py
```

```text
ball: t=0.100 s, z=0.50000 -> 0.44850 m
block_blue_0: t=0.100 s, z=0.41500 -> 0.41490 m
```

`t`는 시뮬레이션 속 시간이고 `z`는 물체 중심의 높이입니다. 공은 약 5.15 cm 떨어졌습니다. 책상이 받치는 블록은 접촉 계산 과정에서 약 0.1 mm 내려갔습니다. 마지막 몇 자리는 달라질 수 있습니다.

## 직접 모델을 만들고 싶다면

| 순서 | 학습 내용 |
| --- | --- |
| [편집기 준비](editors.md) | VS Code의 XML 구문 강조, MJCF 자동완성, 오류 진단 |
| [MJCF 작성 실습](mjcf.md) | 한 관절 진자의 모터, 센서, 시작 자세를 작성하고 토크별 끝점 높이 비교 |
| [태그와 속성 사전](reference.md) | 진자, 책상, SO-101에 사용한 태그 31종의 속성과 단위 |
| [Python과 MuJoCo API](api.md) | 내장 함수, NumPy, 손끝 자코비안과 접촉력 계산 |
| [URDF 양방향 변환](urdf.md) | 진자를 URDF로 내보내고 MJCF로 다시 읽어 보존된 값과 손실된 요소 확인 |

**진자 다음에는** [두 관절 로봇팔 제어 실습](../01-control/README.md)에서 목표 좌표를 관절각으로 바꾸고 위치 서보와 모터 PID의 움직임을 브라우저에서 비교할 수 있습니다.

저장소 루트에서 `sh tutorials/check.sh model`을 실행하면 진자, 책상 Scene의 상태와 힘, URDF 왕복 변환을 한 번에 검사합니다. 첫 실행에는 인터넷이 필요합니다.

## 1. Scene을 읽어 보기

[step.py](step.py)의 `BALL`은 MuJoCo의 Scene 기술 형식인 MJCF로 쓴 XML입니다. 공을 정의하는 부분을 먼저 읽어 보세요.

```xml
<body name="ball" pos="0 0 0.5">
  <freejoint/>
  <geom type="sphere" size="0.02" mass="0.1"/>
</body>
```

- `body`는 물체입니다. 여기서 시작 좌표 `(x, y, z)`는 미터 단위로 `(0, 0, 0.5)`입니다.
- `freejoint`는 세 축으로 이동하고 회전할 수 있게 합니다. 이 예에서 이 줄을 빼면 공은 공간에 고정됩니다.
- `geom`은 모양과 충돌 범위를 정합니다. 이 공의 반지름은 2 cm, 질량은 100 g입니다. 공 Scene에는 바닥을 두지 않았습니다.

[desk_v0.xml](../../scenes/desk_v0.xml)에서 `block_blue_0`을 찾아보세요. 상자의 `size`는 각 변 길이의 절반입니다. 책상 윗면이 0.40 m이고 블록 높이의 절반이 0.015 m라서 시작 높이가 0.415 m입니다.

## 2. 시간을 진행하고 높이 읽기

`MjModel`에는 Scene에서 읽은 모양, 질량, 시간 간격 등이 들어 있습니다. `MjData`는 매 순간 바뀌는 위치와 속도, 시간 등을 담습니다. 책상 Scene에서는 `mj_resetDataKeyframe`으로 저장해 둔 준비 자세(`ready`)를 불러옵니다.

[step.py](step.py)의 `observe`에서 다음 부분을 따라가 보세요.

```python
for _ in range(steps):
    mujoco.mj_step(model, data)

mujoco.mj_forward(model, data)
end = float(data.body(body).xpos[2])
```

1. `mj_step`을 한 번 호출하면 이 두 Scene에서는 0.005초가 흐릅니다. 20번이면 0.1초입니다.
2. `mj_forward`는 시간을 더 진행하지 않고 현재 상태에 맞춰 물체 좌표 등 파생값을 갱신합니다.
3. `xpos`는 Scene 전체의 기준 좌표계에서 본 물체의 위치입니다. 파이썬은 0부터 세므로 `[2]`가 세 번째 값인 높이입니다.

## 3. 직접 확인하기

시간을 두 배로 늘리면 공이 떨어진 거리도 두 배가 될까요? 먼저 예상하고 실행해 보세요.

```bash
uv run --locked python tutorials/01-mujoco/step.py --steps 40
```

공의 최종 높이는 약 0.299 m입니다. 낙하 거리는 약 0.201 m로 처음의 네 배에 가깝습니다. 정지 상태에서 중력만 받는 물체의 낙하 거리는 시간의 제곱에 비례합니다. MuJoCo는 시간을 작은 간격으로 나눠 계산하므로 연속 운동 공식과 약간 차이가 납니다.

팔을 붙일 때 나오는 `empty prefix` 경고는 모델을 다시 저장할 때의 주의 사항입니다. 팔 파일을 찾을 수 없다는 오류가 나면 `uv run --locked python scripts/fetch_model.py`를 실행하세요.

[공식 Python 문서](https://mujoco.readthedocs.io/en/stable/python.html) · [Scene 구성표](../../docs/scene.md) · [다음 장에서 여러 Scene을 병렬로 계산하기](../02-warp/README.md)
