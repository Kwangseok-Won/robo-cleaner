# D07 Scene 구성표: 책상 정리 로봇팔

D07 · Scene 구성표 · 11일차 준비 · 시뮬레이션 작성 · 개인 검토 · 상태 작성 · v0.23

## 공통 탁자

모든 Scene은 [table.xml](../scenes/table.xml)의 상판(`desk`)과 바닥(`floor`)을 불러옵니다.
[AM7T-106MP](setup.md#am7t-106mp-배치)의 가로는 y축 1,000mm, 깊이는 x축 600mm입니다. 상판 두께는 23mm입니다.

| 기준 | 월드 좌표(m) |
| --- | --- |
| 바닥 → 상판 윗면 | z = −0.320 → 0.400 (바닥에서 720mm) |
| 상판 중심 `pos` | (0.200, 0, 0.3885) |
| 상판 반크기 `size` | (0.300, 0.500, 0.0115) |
| 가까운 변 → 먼 변 | x = −0.100 → 0.500 |
| 오른쪽 변 → 왼쪽 변 | y = −0.500 → 0.500 |

**다른 크기의 탁자**를 쓸 때도 받침 원점을 가까운 변에서 100mm 안쪽, 가로 중앙에 둘 수 있습니다.
가로 W, 깊이 D를 m로 바꾼 뒤 `desk`의 x·y 중심을 `(D/2 − 0.100, 0)`, 반크기를 `(D/2, W/2)`로 정합니다.
높이 H, 상판 두께 T도 m로 씁니다. 바닥은 z = 0.400 − H, 상판의 z 중심은 0.400 − T/2, 반두께는 T/2로 두면 윗면이 z = 0.400m에 유지됩니다.

[작업 영역 검사](../scripts/pick_poc.py)는 월드에 고정하고 회전하지 않은 직육면체 상판만 받습니다. 모델마다 네 변과 윗면 높이를 계산합니다. 회전축이 상판 밖이면 멈춥니다. [R-05](requirements.md)의 반경 제한은 그대로입니다.
탁자가 작아지면 마커·상자·수납장과 받침이 여전히 상판 위에 있는지, 카메라에 들어오는지 다시 확인합니다. 배치는 자동으로 옮기지 않습니다.

## 실험별 배치

| 실험 | Scene | 구성 |
| --- | --- | --- |
| [공중 회전](air_turn.md) · [빈 집게 경로](tower_paths.md) | [top_box.xml](../scenes/top_box.xml) | 수납장을 빼고 두 층 탑에서 시작합니다 |
| [높이](tower_height.md) · [다리 놓기](tower_bridge.md) | [stack_boxes.xml](../scenes/stack_boxes.xml) | 실행할 때 자유롭게 움직이는 받침 상자를 추가합니다. 다리 실험은 2층 탑 두 개와 상판 위의 상자 한 개로 시작합니다 |
| [맨 위 상자만 옮기기](top_box.md) | [top_box.xml](../scenes/top_box.xml) | 같은 단색 상자 두 개를 긴 변이 y축과 평행하게 쌓습니다. 두 상자 모두 움직일 수 있습니다 |
| [손목 회전](wrist_place.md) | 제자리와 수납장은 `pick_place.xml`, 쌓기는 `stack_boxes.xml` | 5번의 긴 변을 y축에 맞춰 시작합니다 |
| [굴려 쌓기](roll_stack.md) | [roll_stack.xml](../scenes/roll_stack.xml) | 같은 단색 상자 두 개. 집을 상자의 긴 변은 x축에 나란히 놓고, 집게 끝으로 −y 방향으로 굴립니다 |
| [상자 두 개 쌓기](stack_boxes.md) | [stack_boxes.xml](../scenes/stack_boxes.xml) | 같은 색의 60 × 40 × 40mm 상자 두 개, 각 100g. 둘 다 고정하지 않습니다. 수납장은 없습니다 |
| [빈 수납장 선택](multi_bin.md) | [pick_place.xml](../scenes/pick_place.xml) 또는 [top_box.xml](../scenes/top_box.xml) | 수납장을 두 개 또는 세 개로 늘립니다. 미리 담은 상자에는 마커를 붙이지 않고 고정하지도 않습니다 |
| [단색 상자 한 개 옮기기](pick_place.md) | [pick_place.xml](../scenes/pick_place.xml) | 60 × 40 × 40mm 상자 한 개, 안쪽 110 × 110mm 수납장 한 개. 위 카메라 한 대로 마커를 읽습니다 |
| 색 분류 | [desk_v0.xml](../scenes/desk_v0.xml) | 블록 다섯 개, 수납장 두 개 |

[수납장에 넣기](../scripts/pick_place.py)와 [쌓기](../scripts/stack_boxes.py)는 실행할 때 팔과 [마커 여섯 장](setup.md#마커-인쇄와-배치)을 붙입니다. 6번은 수납장 바닥 또는 아래 상자 윗면에 붙입니다.

[빈 수납장 선택](../scripts/multi_bin.py)에서는 상판에 고정한 수납장을 [테두리 번호](setup.md#수납장-두-개와-세-개)(6번부터)로 구분하고 [바닥 격자 36칸](multi_bin.md#수납장-선택-3단계)으로 빈자리를 확인합니다. 색 이름은 쓰지 않습니다. 상판에서 집을 때와 탑에서 집을 때 모두 5번만 옮깁니다. [표식을 줄이는 실험안](#표식을-줄이는-실험안)에서는 번호와 격자를 따로 다룹니다.

[맨 위 상자만 옮기기](../scripts/top_box.py)는 (190, −80)mm에 쌓은 탑에서 시작합니다. 아래와 위 상자의 중심 높이는 상판에서 각각 20mm와 60mm입니다.
5번은 위 상자에만 붙입니다. 6번은 (70, −170)mm에 둡니다. `bin`에서만 수납장을 두고, `desk`와 `home`에서는 6번을 상판에 붙입니다.

[손목 회전](../scripts/wrist_place.py)은 Scene을 만들 때 5번 방향을 +90°로 정합니다. 쌓기에서는 6번의 긴 변을 −90° 회전용은 x축, −180° 회전용은 y축에 맞춥니다. 동작 중 두 상자는 모두 자유롭게 움직입니다.

[굴려 쌓기](../scripts/roll_stack.py)는 집을 상자의 중심을 상판 위 20mm, (x, y) = (180, 40)mm에 둡니다.
윗면(5번)에 더해 옆면(+y)에 7번, 밑면(−z)에 8번을 붙입니다. 90°씩 굴리면 차례로 7번과 8번이 위를 향합니다. 역굴리기에서는 +y 방향으로 밀어 5번이 위로 돌아오게 합니다.

아래 구성표와 그림, 검사 명령은 **색 분류용 Scene v0** 기준입니다. 양식은 4일차 교안 12쪽의 예시문(로봇 A)을 따랐습니다.

6일차에 배치 조건을, 7일차에 구동과 촬영 조건을 보완했습니다. 10일차에는 위 카메라를 깊이가 없는 일반 카메라로 바꾸고, Scene 파일에서 로봇을 떼어 `models/`로 옮겼습니다.

[기본 수납](pick_place.md)·쌓기·손목 회전·굴리기 문서의 사진과 영상은 탁자를 바꾸기 전 기록입니다. [빈 수납장 선택](multi_bin.md) 사진과 아래 Scene v0 그림은 AM7T-106MP에서 얻었습니다.

Scene 파일의 길이는 m, 질량은 kg입니다.

- 구성표는 물체의 크기를 cm로 적었습니다.
- 책상 윗면의 높이와 블록을 놓는 구간의 거리는 m로 적었습니다.

팔에 관한 숫자의 출처는 모델 파일 `so101.xml`입니다.

## 구성표

| 항목 | 내용 |
| --- | --- |
| 로봇 모델 | [MuJoCo Menagerie의 SO-101](https://live.mujoco.org/?model=github:google-deepmind/mujoco_menagerie/main/robotstudio_so101/scene.xml)(`robotstudio_so101`의 `so101.xml`).<br />관절 5개와 집게 1개입니다.<br />모델은 `models/`에 있고, Scene 파일에는 로봇을 붙일 자리 `arm_mount`만 있습니다 |
| 작업 물체 | 각 0.1kg<br />빨강 2개: 6 × 4 × 4cm<br />초록 2개: 5 × 3.5 × 5cm<br />파랑 1개: 5 × 5 × 3cm<br /> 빨강과 초록은 정리할 물건이고,<br />파랑은 정리 규칙에 없는 물건입니다 |
| 고정물 | [공통 탁자](#공통-탁자)(가로 100 × 깊이 60cm, 윗면 z = 0.40m)<br />정리 수납장 2개(안쪽 11 × 11cm, 벽 높이 3cm, 바닥판 두께 0.5cm, 빨강용과 초록용) |
| 센서 | 위 카메라 `top`(일반 컬러, 책상을 수직으로 내려다봄)<br />손목 카메라 `wrist_cam`(모델의 것, 쓸지 정하지 않음)<br />관절의 각도와 속도<br />구동기의 토크(torque).<br />손가락 접촉 센서는 없습니다 |
| 무작위로 바꿀 값 | 블록의 위치와 방향(-90부터 90도까지)<br />위치의 구간은 회전축에서 0.130–0.225m<br />앞에서 좌우 50도 안,<br />블록 중심끼리 100mm 이상,<br />수납장 외곽을 포함한 직사각형에서 블록 중심까지 37mm 이상입니다(잠정) |
| 플랫폼 결정 | [MuJoCo Menagerie의 SO-101](https://live.mujoco.org/?model=github:google-deepmind/mujoco_menagerie/main/robotstudio_so101/scene.xml)로 정했습니다 |

수납장은 위가 열린 낮은 상자입니다. [Scene v0의 색 분류 기준](requirements.md#scene-v0의-색-분류-기준)에서만 빨강과 초록으로 목적지를 구분합니다.
[Scene 검사](../scripts/check_scene.py)와 [판정 테스트](../tests/unit/test_judge.py)에서 쓰는 이름은 유지합니다. 예를 들어 `block_red_0`은 `bin_red`에, `block_green_0`은 `bin_green`에 넣습니다.

10일차의 [카메라 실험](vision.md)은 이 조건으로 블록을 무작위로 놓습니다. 카드로 카메라를 보정할 때만 [블록 중심을 먼 변에서 50mm 안쪽](../scripts/find_blocks.py)에 둡니다(AM7T-106MP에서 x = 0.450m). 에피소드를 시작할 때 쓸 무작위 배치(`io/sim.py`의 `reset`)는 아직 구현하지 않았습니다. [기구 설계](mechanism.md)에 배치 조건의 근거와 손목 각도에 따른 한계를 적었습니다.

## 구동과 촬영 조건

- 팔의 다섯 관절과 그리퍼는 목표 관절각(rad)을 받습니다. 받침은 월드에 고정합니다.
  - [구동과 전원 검토](drive.md)에 목표 21곳의 정적 토크와 받침 고정 조건을 적었습니다.
  - [부품표](bom.md)에서 모델의 값과 실물로 확인할 값을 구분합니다.
- 위 카메라의 첫 후보는 640 × 480픽셀입니다.
  - 촬영할 때는 빈손으로 대기 자세에 돌아옵니다.
  - [센서 설계](sensors.md)에서 준비 자세와 대기 자세의 가림을 비교했습니다.

## 로봇과 Scene을 합치기

10일차 교안 10쪽에 따라 로봇과 작업 환경을 따로 두고 코드에서 합칩니다.

| 무엇 | 어디 |
| --- | --- |
| 로봇의 모양, 관절, 구동기 | [`models/robotstudio_so101/`](../models/README.md) |
| 탁자·바닥 | [`scenes/table.xml`](../scenes/table.xml) |
| 블록, 수납장, 카메라와 `arm_mount` | [`scenes/desk_v0.xml`](../scenes/desk_v0.xml)에서 공통 탁자를 포함합니다 |
| 시작 자세 `standby`와 `ready`의 관절각 | [`config/robo_cleaner.toml`](../config/robo_cleaner.toml)의 `posture_rad` |
| 로봇과 Scene을 합치는 `load_model()` | [`src/robo_cleaner/io/sim.py`](../src/robo_cleaner/io/sim.py), [명세](spec/sim.md) |

- 검사와 실험은 모두 `io/sim.py`로 로봇과 Scene을 합쳐 씁니다. 실험별 XML만 열면 로봇이 없는 책상이 나옵니다. `table.xml`은 여기에 포함하는 파일입니다.
- `arm_mount`는 Scene 파일에서 다른 물체(`body`)보다 먼저 적습니다. 그래야 모든 관절의 값을 담은 배열 `qpos`에서 팔의 관절 여섯 개가 맨 앞에 옵니다.
- 전에 받아 둔 `.menagerie/` 폴더는 이제 쓰지 않습니다. 지워도 됩니다.

## 확인 코드 기대값

블록은 5개이고 질량의 합은 0.5kg입니다.

MuJoCo 상자의 size는 반크기입니다

6 × 4 × 4cm 블록은 `size="0.03 0.02 0.02"`입니다.

4일차 교안 15쪽의 확인 코드를 이 Scene에 맞게 고치면 출력은 `5 0.5`입니다. 블록만 세므로 로봇이 없는 Scene 파일을 그대로 읽습니다.

```python
import mujoco

m = mujoco.MjModel.from_xml_path("scenes/desk_v0.xml")
blocks = [m.body(i).name for i in range(m.nbody) if m.body(i).name.startswith("block_")]
print(len(blocks), round(sum(m.body(n).mass[0] for n in blocks), 3))
```

## Scene 그림

![Scene v0. 책상 위에 노란색 SO-101 팔이 집게를 아래로 벌리고 있고, 둘레에 블록 다섯 개와 정리 수납장 두 개가 있습니다.](img/scene_v0.png)

![Eye-to-hand (Third-person) 카메라가 본 Scene v0. 팔을 받침 위로 접은 대기 자세라서 블록 다섯 개와 수납장 두 개가 가려지지 않습니다.](img/scene_v0_top.png)

두 그림은 [scripts/render_scene.py](../scripts/render_scene.py) 로 그렸습니다.

첫째는 준비 자세(`ready`)이고 둘째는 대기 자세(`standby`)입니다.

로봇이 있는 Scene을 뷰어로 열 때는 아래 명령을 실행합니다.

```bash
uv run --locked python scripts/view_scene.py
```

## 표식을 줄이는 실험안

[빈 수납장 선택](../scripts/multi_bin.py)은 집기 전 사진 한 장으로 경로를 정합니다. 안착 사진은 기록용입니다. 운반 중에 표식을 가려도 현재 제어기는 목적지를 다시 고르지 않습니다.

- **사진 한 장에서 확인한 결과** · 6번만 채운 탑 배치에서 [기존 조명 테스트](../tests/integration/test_bin_lighting.py)처럼 사진의 해당 부분을 32×32픽셀 흰색으로 가렸습니다. AprilTag와 ArUco 모두 원본에서는 8번을, 8번 바닥 격자 일부를 가리면 7번을 골랐습니다. 여기에 8번 테두리 마커까지 가리면 `Missing marker IDs: [8]`로 멈췄습니다. 팔은 움직이지 않았습니다.
- **한 에피소드에서 확인할 항목** · 집기 전에 위 순서로 표식을 가리며 매번 새로 촬영하고 다시 판단하는 실험을 제안합니다. 각 시각에 읽은 번호, 빈자리 후보, 선택 또는 정지 사유를 남깁니다. [필수 번호가 빠지면](requirements.md#빈-수납장-선택) 이전 선택을 취소하고 집지 않습니다.
- **난이도를 비교할 때** · 한 에피소드 안에서 순서대로 가리면 이전 사진의 정보를 기억하는 효과도 섞입니다. 표식 자체의 효과는 같은 배치와 조명에서 격자만 가린 경우, 테두리 번호만 가린 경우, 둘 다 가린 경우를 각각 새 에피소드로 시작해 비교합니다. 잘못된 선택, 올바른 우회, 집기 전 정지를 따로 셉니다.

## Scene을 고칠 때의 요청문

Scene을 에이전트에게 맡길 때는 이 구성표를 그대로 줍니다(4일차 교안 15쪽).

예를 들어 연필꽂이를 더할 때의 요청문입니다.

```text
[맥락] docs/scene.md 와 scenes/desk_v0.xml 을 먼저 읽어.
[할 일] docs/scene.md 구성표대로 연필꽂이 1개를 scenes/desk_v0.xml 에 넣어.
[조건] 이름은 pen_holder, 단위는 m·kg. 다른 물체의 이름과 위치는 바꾸지 마. 팔을 붙이는 자리(arm_mount)와 option 줄도 바꾸지 마.
[완료 기준] uv run python scripts/check_scene.py 가 '5 0.5'를 출력하고 모든 줄이 PASS.
```

오류가 나면 오류 메시지 전체를 그대로 붙여 다시 요청합니다.

## 참고한 교안

교안의 `10 3.0`은 병 10개와 총질량 3kg을 뜻합니다.

[Scene v0 검사](../scripts/check_scene.py)에서는 블록 5개와 총질량 0.5kg을 뜻하는 `5 0.5`가 첫 줄에 나옵니다.

![4일차 교안 12쪽. 로봇 A가 병을 선반에 진열하는 Scene 구성표 예시](../static/day4-page12.png)

![4일차 교안 15쪽. Scene 수정을 요청하고 물체 수와 질량을 검사하는 예시](../static/day4-page15.png)
