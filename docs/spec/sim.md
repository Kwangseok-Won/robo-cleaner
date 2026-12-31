# 코드 명세 — io/sim.py

> 04 Development · 작성 에이전트 · 검토 개발·QA · 상태 승인 · 위임(12월 31일) · 근거 [Scene 구성표 D07](../scene.md#로봇과-scene을-합치기), [모듈 표](../software.md#모듈과-함수)

지금은 로봇과 Scene을 합치는 함수, 그리고 사진 속 팔과 견줄 그림을 그리는 `ArmView`가 있습니다. 한 에피소드를 진행하는 `reset`, `advance`, `capture`는 [W01](../wbs.md#무엇이-끝나면-다음-작업을-시작하나)을 시작할 때 이 명세에 더합니다.

## 함수

| 함수 | 입력 (단위) | 출력 (단위) | 근거 |
| --- | --- | --- | --- |
| `load_spec(scene)` | Scene 파일의 경로. 생략하면 [`scenes/desk_v0.xml`](../../scenes/desk_v0.xml) | 로봇을 붙인 `MjSpec`. 실험에서 마커나 다른 사물을 더할 때 씁니다 | 10일차 교안 10쪽 |
| `load_model(scene)` | 위와 같음 | 위의 것을 컴파일한 `MjModel` | 10일차 교안 10쪽 |
| `ArmView()`의 `bend(joints)` | 관절각 여섯 개(rad). `shoulder_pan`부터 `gripper`까지 | 그 자세의 `ArmView` | [감지 명세](perception.md) |
| `ArmView()`를 부르면 | 카메라의 포즈(4×4, m)와 렌즈(초점 거리와 크기, px) | 픽셀마다 팔의 겉면까지의 거리(m, 팔이 없으면 0)와 그 자리가 모터인지 | [감지 명세](perception.md) |

모델 파일의 경로 `ARM`과 Scene 파일의 경로 `SCENE`도 여기서 정합니다.

## 규칙

| 번호 | 코드가 지킬 것 | 확인할 테스트 |
| --- | --- | --- |
| R1 | 로봇은 `models/`에서, 작업 환경은 `scenes/`에서 읽어 `arm_mount`에 붙입니다. Scene 파일에는 로봇이 없습니다 | 로봇이 없는 것은 U-11 1개.<br />붙은 자리는 없음 |
| R2 | 팔의 관절과 구동기 여섯 개가 [D06의 ⑤](../architecture.md#인터페이스-표)에 적힌 순서로 맨 앞에 옵니다 | U-11 1개 |
| R3 | 팔의 관절 범위, 구동기 값과 계산 옵션은 모델 파일과 같습니다. 이름 앞에 `r_` 같은 접두사를 붙이지 않습니다. 그래서 두 번 나오는 경고 가운데 파이썬의 것은 끕니다 | U-11 1개, [S01](../tests.md#먼저-확인한-범위) |
| R4 | `standby`와 `ready`에서 팔의 관절각은 설정 파일에서 읽습니다. 블록은 Scene 파일에 적힌 자리에 둡니다 | U-11 2개, S01 |
| R5 | `arm_mount`가 없는 Scene을 주면 빠진 이름을 알리고 멈춥니다 | U-11 1개 |
| R6 | `src/`에서 `mujoco`를 가져오는 파일은 `io/`에만 있습니다 | 검토자가 눈으로. `git grep -nw mujoco -- src` |
| R7 | `ArmView`는 팔의 모델과 받은 관절각만 씁니다. Scene, 물건과 카메라의 실제 자리는 읽지 않습니다. 다 쓰면 `close()`로 그림에 쓴 메모리를 돌려줍니다 | U-04, [한 장 마커 에피소드](../../tests/integration/test_one_mark.py) 1개 |

## 설정값

- `posture_rad.standby`, `posture_rad.ready`: 키의 이름이 그대로 시작 자세(키프레임)의 이름이 됩니다.

## 하지 않는 것

- 시간을 진행하거나 사진을 찍거나 블록을 무작위로 놓지 않습니다. W01에서 더합니다.
- 블록, 수납장, 카메라의 위치를 제어 쪽에 넘기지 않습니다. 다만 돌려준 모델에는 모든 위치가 들어 있으므로 부르는 쪽이 지킵니다. 실제 좌표(⑧)는 판정만 씁니다. 지금은 [`bin_motion.py`](../../scripts/bin_motion.py)와 [`bin_record.py`](../../scripts/bin_record.py)이고, `logging/episode_judge.py`를 만들면 그리로 옮깁니다. `--control`로 고르는 보정도 시뮬레이션의 상태(`MjData`)를 통째로 받지만 관절 엔코더와 보낸 명령만 읽습니다. 신경망에 주는 모터의 부하는 엔코더와 마지막으로 보낸 명령으로 계산한 값입니다. 명령이 20ms보다 늦게 닿는 팔에서는 서보가 아직 이전 명령을 따르므로, [실제 서보가 알려 줄 부하와 다릅니다](../robust_control.md#이-결과만으로-알-수-없는-것). [고전 보정](../../tests/integration/test_steady_arm.py)과 [신경망](../../tests/integration/test_learned_arm.py)의 테스트가 숨은 값을 바꿔도 명령이 그대로인지 확인합니다.
- 책상 마커와 마커 카드는 붙이지 않습니다. [카메라 실험](../../scripts/find_blocks.py)과 [수납장 실험](../../scripts/multi_bin.py)처럼 필요한 쪽이 `load_spec()`의 결과에 더합니다.
- `tests/`를 고치지 않습니다.

## 점검 결과

찾은 곳은 에이전트가 적었습니다. 저장소 주인이 12월 31일에 [승인을 맡겨](README.md#승인을-맡긴-명세), 에이전트가 규칙마다 코드와 대조하고 결과를 적었습니다. 사람이 다시 대조한 것은 아닙니다. 규칙은 `scenes/`의 다섯 파일을 모두 읽어 대조했습니다. U-11은 그 가운데 `desk_v0.xml`만 봅니다.

| 규칙 | 코드에서 찾은 곳 | 결과 |
| --- | --- | --- |
| R1 | `spec.body("arm_mount")`, `attach_body(arm.body("base"), "", "")` | 같음 |
| R2 | Scene 파일에서 `arm_mount`가 첫 번째 `body` | 같음 |
| R3 | `attach_body`의 접두사와 접미사가 빈 문자열, `warnings.filterwarnings(...)`. 계산 옵션은 Scene 파일의 `option` | 같음 |
| R4 | `load_config()["posture_rad"]`, `spec.add_key(name=name, qpos=joints, ctrl=joints)` | 같음 |
| R5 | `if mount is None: raise ValueError(...)` | 같음 |
| R6 | `src/robo_cleaner/io/sim.py` 한 곳 | 같음 |
| R7 | `ArmView.__init__()`이 읽는 파일은 `ARM` 하나, `ArmView.close()` | 같음 |

로봇을 Scene 파일에서 떼기 전과 후의 출력을 대조한 결과는 [개발 기록](../dev_log.md#교안의-구조와-규칙을-마저-맞추기)에 있습니다.
