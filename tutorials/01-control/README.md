# 01 실습 · 두 관절로 손끝을 직선 위에 옮기기

[자습서 목차](../README.md) · [먼저 한 관절 진자 만들기](../01-mujoco/mjcf.md) · [다음 장 · MJWarp](../02-warp/README.md)

두 관절을 돌려 손끝을 **오른쪽 아래에서 왼쪽 위로** 옮겨 봅시다. 손끝이 지나야 할 점을 알려 주면 어느 관절을 얼마나 돌려야 할까요? 그 각도를 명령해도 팔에 계속 힘이 걸리면 목표에 정확히 도착할까요?

## 1. 1초와 4초의 결과를 예상해 보세요

[uv를 설치](../README.md)한 뒤 저장소 루트에서 실행합니다. CPU와 루트의 잠금 파일만 사용합니다. SO-101 모델이나 GPU 없이도 실행할 수 있습니다.

```sh
uv run --locked python tutorials/01-control/track.py --html logs/arm.html
```

생성한 **`logs/arm.html`**을 브라우저에서 여세요. WSL에서는 `explorer.exe logs`로 폴더를 열 수 있습니다. 저장소의 `replay.html`은 데이터가 들어가기 전의 틀입니다. 파일을 덮어쓰지 않으므로 다음 실험에서는 새 이름을 지정하세요.

1. 청록색은 각도를 명령한 팔, 주황색은 토크를 계산해서 보낸 팔입니다. 마름모는 손끝이 따라갈 목표점입니다.
2. 처음 보이는 **1초**에 목표가 정지합니다. 어느 쪽 손끝이 더 가까운지 읽으세요.
3. 그래프 끝의 **4초**를 누르세요. 순위가 그대로인가요? 슬라이더를 왼쪽 끝으로 옮겨 처음부터 재생해 보세요.

![목표가 멈춘 1초에 위치 서보와 모터 PID의 팔 자세와 오차를 비교하는 재생 화면](preview.png)

| 제어 방식 | 이동과 정지 구간을 합친 최대 오차 | 1초 | 4초 |
| --- | ---: | ---: | ---: |
| 위치 서보 | 23.035 mm | 1.536 mm | 3.455 mm |
| 모터와 PD 제어 | 23.035 mm | 1.536 mm | 3.455 mm |
| 모터와 PID 제어 | 16.905 mm | 14.673 mm | 0.053 mm |

오차는 **같은 시각**의 목표와 실제 손끝 사이 직선거리입니다. 표는 기본 설정에서 0.002초마다 측정한 값이고 재생 화면은 0.01초 간격입니다. 첫 두 줄의 관절각이 모든 시점에서 일치하는지 프로그램이 확인하므로 화면에는 두 방식 중 서보만 그립니다. PID가 1초에 더 멀어도 마지막에는 더 가깝습니다. 원인을 아래에서 찾아봅시다.

## 2. 회전 관절 두 개로 팔 만들기

[links.xml](links.xml)을 보세요. 2R에서 R은 회전 관절(revolute joint)입니다. 각 관절은 z축 주위로 한 방향의 회전 자유도를 가지며, 팔은 xy 평면에서 움직입니다.

| MJCF의 표시 | 팔에서 뜻하는 것 |
| --- | --- |
| `<default>` 안의 `<joint type="hinge" axis="0 0 1" .../>` | 두 관절이 공유하는 회전축과 설정입니다. +z에서 내려다볼 때 양의 각도가 반시계 방향입니다. |
| `<geom fromto="0 0 0  0.24 0 0" .../>` | 첫 링크 캡슐의 두 반구 중심을 로컬 좌표로 지정합니다. 두 점 사이는 24 cm입니다. |
| `<body name="forearm" pos="0.24 0 0">` | 팔꿈치가 위팔의 끝에 붙습니다. 어깨를 돌리면 팔꿈치 위치도 움직입니다. |
| `<site name="tip" pos="0.16 0 0" .../>` | 팔꿈치에서 두 번째 링크의 x축을 따라 16 cm 떨어진 손끝 표식입니다. |
| `<include file="links.xml"/>` | 두 모델이 같은 팔을 사용하도록 공통 XML의 루트 안에 있는 요소들을 여기에 삽입합니다. |

[서보 모델](servo.xml)과 [모터 모델](motor.xml)은 액추에이터를 바꿔 비교합니다. GUI가 있는 컴퓨터에서는 다음 명령을 **하나씩** 실행하고 오른쪽 Control 패널의 첫 입력을 작게 움직여 보세요. 첫 창을 닫으면 다음 명령을 실행할 수 있습니다.

```sh
uv run --locked python -m mujoco.viewer --mjcf tutorials/01-control/servo.xml
uv run --locked python -m mujoco.viewer --mjcf tutorials/01-control/motor.xml
```

두 모델에서 `ctrl[0] = 0.1`의 의미가 다릅니다. 서보는 어깨의 **목표 각도 0.1 rad**를 받고, 기어비 1인 모터는 **토크 0.1 N·m**를 가합니다. 일정한 토크를 계속 주면 관절 한계까지 갈 수 있습니다. 뷰어는 XML만 불러오므로 아래 파이썬의 외부 토크와 목표 경로는 적용되지 않습니다.

## 3. 목표 좌표를 두 각도로 바꾸기

어깨 각도를 `q1`, 팔꿈치가 위팔에 대해 꺾인 각도를 `q2`라 하면 두 번째 링크의 방향은 `q1 + q2`입니다. 각도로 손끝을 구하는 **순기구학**은 다음과 같습니다.

```text
x = L1 cos(q1) + L2 cos(q1 + q2)
y = L1 sin(q1) + L2 sin(q1 + q2)
```

[track.py](track.py)의 `inverse(x, y)`는 반대로 점에서 각도를 구하는 **역기구학**을 풉니다. 어깨·팔꿈치·손끝을 꼭짓점으로 한 삼각형에 코사인 법칙을 적용합니다.

```text
c  = (x² + y² − L1² − L2²) / (2 L1 L2)
q2 = acos(c)
q1 = atan2(y, x) − atan2(L2 sin(q2), L1 + L2 cos(q2))
```

- 두 길이가 0.24 m와 0.16 m이므로 원점에서 0.08 m보다 가깝거나 0.40 m보다 먼 점에는 닿을 수 없습니다. 이 범위 안에서도 관절 한계를 확인합니다.
- 보통 팔꿈치를 양쪽으로 꺾는 두 해가 있습니다. 여기서는 `q2 ≥ 0`인 해를 일관되게 사용합니다. 각도 단위는 rad입니다.
- 목표는 첫 1초 동안 `(0.30, 0.10)`에서 `(0.12, 0.30)`까지 이동합니다. `target()`의 진행률 `3u² − 2u³`은 양 끝에서 기울기가 0이어서 부드럽게 출발하고 멈춥니다. 0.5초에는 목표가 `(0.21, 0.20)`이고 두 각도는 약 `(0.177, 1.559)`입니다.

프로그램은 목표 각도를 실제 모델의 `qpos`에 넣고 `mj_forward`로 2,001개 목표점을 복원해 식을 검사합니다. 이후의 동역학 실험에서는 시작 자세만 직접 지정하고 매 스텝 `ctrl`을 보냅니다.

## 4. 각도를 명령하는 방법과 토크를 명령하는 방법

```xml
<!-- servo.xml의 어깨 -->
<position joint="shoulder" kp="14" kv="0.85" ctrlrange="-2.5 2.5" forcerange="-2 2"/>
<!-- motor.xml의 어깨 -->
<motor joint="shoulder" gear="1" ctrlrange="-2 2"/>
```

위치 서보는 내부에서 `14 × (목표 각도 − 현재 각도) − 0.85 × 현재 각속도`로 토크를 만듭니다. 여기서는 기어비가 1이므로 서보의 `forcerange`와 모터의 `ctrlrange` 모두 관절 토크를 ±2 N·m로 제한합니다. 모터에 같은 식을 직접 구현한 것이 표의 두 번째 줄입니다.

[simulate()](track.py)에서 적분 이득 `ki`를 더하면 세 번째 줄이 됩니다. 각 변수는 어깨와 팔꿈치 두 값을 담은 배열입니다.

```python
error = goal - data.qpos
torque = KP * error + ki * integral - KD * data.qvel
```

| 항 | 묻는 질문 | 코드의 역할 |
| --- | --- | --- |
| P · 비례 | 지금 얼마나 빗나갔나? | 각도 오차가 클수록 더 큰 토크를 줍니다. |
| I · 적분 | 어느 쪽으로 얼마나 오래 빗나갔나? | 부호 있는 오차에 시뮬레이션 간격 0.002초를 곱해 더합니다. 토크 한계에서 같은 방향의 누적은 멈춥니다. |
| D · 미분 | 관절이 얼마나 빨리 움직이나? | 여기서는 측정 각속도에 음의 이득을 곱해 움직임을 감쇠합니다. 목표 속도는 이 항에 넣지 않습니다. |

두 관절에 `qfrc_applied`로 각각 +0.18, −0.10 N·m의 일정한 외부 토크를 줍니다. 정지한 서보가 버티려면 어깨의 실제 각도가 목표보다 `0.18 / 14 ≈ 0.01286 rad` 커야 합니다. 그래야 서보가 반대 방향으로 −0.18 N·m를 냅니다. 그래서 PD에는 작은 오차가 남습니다.

PID는 이동 중 쌓인 오차 때문에 목표가 멈춘 직후에도 추가 토크를 냅니다. 이 실험에서는 그 영향으로 1초에 더 멀어집니다. 시간이 지나면 적분항이 외부 토크를 상쇄해 목표에 가까워집니다. 하나의 시점만으로 제어기를 고르기 어려운 이유입니다.

MuJoCo 4.1의 [내장 PID 액추에이터](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#actuator-pid)도 참고하세요. 기본 입력은 목표 위치와 목표 속도입니다. 이 실습은 적분 누적 과정을 직접 살펴볼 수 있도록 모터의 토크를 파이썬에서 계산합니다.

## 5. 적분 이득을 직접 바꿔 보기

```sh
uv run --locked python tutorials/01-control/track.py --ki 0
uv run --locked python tutorials/01-control/track.py --ki 12 --html logs/arm-12.html
```

`0`이면 세 줄의 오차가 같아집니다. `12`이면 모터 PID의 1초 오차는 약 10.158 mm, 4초 오차는 약 0.852 mm입니다. 기본값 `24`와 비교해 보세요. 1초에 작업을 마쳐야 할 때와 4초 동안 기다릴 수 있을 때 어느 값을 택하겠습니까?

이 팔은 교육용 가상 모델입니다. [책상 Scene](../../docs/scene.md)의 SO-101에도 위치 서보가 있지만 축과 링크, 부하가 달라 여기의 역기구학 식과 제어 이득은 이 두 관절에만 적용합니다.

## 워크숍과 나란히 공부하기

Will C. Forte가 2025년 2월 11일 Rutgers N2E Robotics Club에서 진행한 [워크숍 저장소](https://github.com/willcforte/Introduction-to-MuJoCo-Workshop)와 [녹화 영상](https://www.youtube.com/watch?v=h3W5pSzrWO8)을 함께 볼 수 있습니다. 아래 쪽수는 [워크숍 PDF](https://github.com/willcforte/Introduction-to-MuJoCo-Workshop/blob/da5cf87f22b4f92078d82d068b3f38b2472a918a/docs/mujoco_intro_workshop.pdf) 기준입니다.

| 워크숍 자료 | 여기서 따라 할 부분 |
| --- | --- |
| 14–16쪽 · 자유도와 실습 1 | 2절에서 부모·자식 링크와 관절축 읽기 |
| 17–21쪽 · PID 개요와 실습 2–3 | 2절의 두 뷰어에서 각도와 토크 입력 비교 |
| 22–24쪽 · Python과 실습 4–6 | 4–5절에서 내장 위치 서보와 파이썬 모터 PD·PID 비교 |
| 25–28쪽 · 손끝 좌표와 역기구학 | 3절의 `inverse()`로 좌표에서 관절각 구하기 |

원본 [실습 안내](https://github.com/willcforte/Introduction-to-MuJoCo-Workshop/tree/da5cf87f22b4f92078d82d068b3f38b2472a918a/exercises)는 일부 작성 중입니다. 여기서는 별도의 모델과 코드를 작성해 같은 목표 경로에서 비교합니다. 원본을 따로 실행할 때는 [위치 제어 스크립트](https://github.com/willcforte/Introduction-to-MuJoCo-Workshop/blob/da5cf87f22b4f92078d82d068b3f38b2472a918a/reference/position_PID.py)가 찾는 XML 이름을 실제 파일명 `2R_robotic_arm_motor_position.xml`과 맞추세요. 또한 `compiler angle="radian"`이면 `range="-180 180"`의 단위도 rad입니다. ±180도를 의도한다면 ±π에 해당하는 수치를 씁니다.

공식 문서 · [위치 서보](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#actuator-position) · [모터](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#actuator-motor) · [액추에이터 힘과 전달 방식](https://mujoco.readthedocs.io/en/4.1.0/computation/index.html#actuation-model)
