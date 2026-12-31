# robo-cleaner · 책상 정리 로봇팔

**SO-101 Pick & Place**

**목표** · 로봇팔이 책상 위 상자를 사진으로 찾아 빈 수납장에 넣고, 빈 곳을 확인하지 못하면 집지 않습니다.

처음이면 [**한 페이지 요약**](docs/one_page.md)부터 봅니다. 에피소드마다의 목표와 결과, 아직 안 되는 것을 모았습니다.

MuJoCo 시뮬레이션 [v1.0](docs/release.md). 실물 로봇에서는 실행하지 않았습니다.

배치를 조금씩 바꾼 새 시드 30회에서 요구사항을 모두 준수했습니다. 어두우면 빈 곳이 있어도 멈추고, 팔이 2mm만 낮아도 거의 실패합니다([알려진 문제](docs/release.md#알려진-문제)).

**[11일차 한 에피소드 영상](docs/demo/day11/bin8.mp4)** · [경로와 단계별 시각](docs/demo/day11/path.svg) · [판정과 로그](docs/integration.md#한-에피소드의-영상과-기록) · [24초 안착·정지 비교](docs/img/bin_demo.mp4) · [직접 실행하기](docs/review.md)

| 단안 카메라 입력 · 6번은 사용 중 | 8.30초 후 · 8번에 안착 |
| :---: | :---: |
| ![6번 바닥만 가려진 수납장 세 개](docs/img/bin_input.png) | ![8번에 넣고 아래 상자는 남긴 모습](docs/img/bin_result.png) |

테두리 마커로 번호를 읽고 바닥 격자로 빈 곳을 찾습니다.

7번과 8번 중 탑에 가까운 8번을 골랐습니다.

MuJoCo에서 자동 선택 52건을 모두 통과했고,
모든 수납장에 이미 상자가 놓여있어서 남은 자리가 없는 12건은 집기 전에 멈췄습니다.

## 어떤 방식으로 제어하나

**v1.0에서 SO-101은 멈춰서 사진을 한 장 찍고, 경로를 한 번에 계산한 뒤, 관절마다 PD 위치 제어(PID에서 적분을 뺀 방식)로 따라갑니다.** 모델 예측 제어(MPC), 강화학습, VLM은 쓰지 않습니다. [쓰지 않는 까닭과 실물 팔에서 달라지는 것](docs/control.md) · [무르고 밀리는 팔에서 강화학습을 견준 결과](docs/robust_control.md)

처음 집은 집게가 비었으면 물러나서 사진과 경로 계산을 한 번 더 합니다. 두 번째도 비면 마지막 사진을 찍고 끝냅니다.

| 무엇을 정하나 | 지금 쓰는 방식 | 얼마나 자주 |
| --- | --- | --- |
| 어디로 옮길지 | 위에서 찍은 사진 한 장. 마커와 바닥 격자를 읽음 | 집으러 갈 때마다 한 번 |
| 어떤 경로로 갈지 | 손끝이 갈 자리마다 관절 각도를 구하는 역기구학 | 집으러 갈 때마다 한 번 |
| 관절을 몇 도로 둘지 | 단계마다 3차 곡선으로 이은 목표 각도 | 0.02초마다 |
| 모터를 얼마나 세게 밀지 | PD 위치 서보 | 0.005초마다 |

<a id="처음-한-번"></a>

## Getting Started

두 층으로 쌓은 상자에서 위 상자를 빈 수납장으로 옮기는 시뮬레이션입니다.

**Requirements**

- Windows 11 or Linux.
  - On Windows, v1.0 has not been tested yet.
- [git](https://git-scm.com/downloads)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
  - uv는 먼저 최신으로 올립니다. 오래된 uv는 Python 3.15의 테스트 판을 받습니다.
  - Python과 [나머지 패키지](docs/env.md)는 uv가 받습니다.
- `sudo apt update && sudo apt install libegl1 libgl1` for headless rendering on Ubuntu or Debian.
  - `apt`가 없는 Linux에서는 `libEGL.so.1`과 `libGL.so.1`이 든 패키지를 설치합니다.
- 약 1GB 디스크 여유 공간

**Installation** · 저장소를 받고, 폴더로 들어가 설치한 뒤 버전을 확인합니다.

```bash
git clone https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync --locked
uv run --locked python -c "import mujoco, numpy; print(mujoco.__version__, numpy.__version__)"
```

마지막 줄에 `4.1.0 2.5.5`가 나오면 됩니다.

**실행**

- headless Linux에서는 터미널을 열 때마다 `export MUJOCO_GL=egl`을 먼저 실행합니다.

```bash
uv run --locked python src/run.py --seed 200 --condition layout
```

**정상이면 이렇게 나옵니다.** `episode_id`는 실행할 때마다 다릅니다.

```json
{"seed": 200, "condition": "layout", "bin_id": 7, "episode_id": "…", "outcome": "success", "elapsed_s": 8.3, "reason": "", "safety": "clear", "environment": "core"}
```

`"outcome": "success"`로 나오면
윗쪽 상자를 7번 수납장에 놓았으면서 [요구사항](docs/requirements.md#빈-수납장-선택)을 지킨 것입니다.

단계별 시각은 `logs/run_200.csv`에, 사진은 `results/runs/`에 남습니다.

앞에 나오는 `WARNING: Attaching a spec with an empty prefix …`는 신경 쓰지 않아도 됩니다.

**설치 테스트에서 고친 것**

새 폴더에서 이 순서만 따라 해 보고 고쳤습니다.

만들지 않은 사람이 해 보는 테스트는 남아 있습니다.

- 새 Ubuntu에서 실행이 끊겨 그림 라이브러리 두 개를 필요한 것에 더했습니다.
- uv 0.11이 Python 3.15.0b4를 받아 uv를 먼저 올리도록 했습니다.
- 그림을 그리지 못할 때 나오던 긴 오류를 한 줄로 줄이고 [대응 표](docs/runbook.md#실행이-안-될-때)에 넣었습니다.

**read more** · [브라우저에서 눌러 보는 소개 Scene](docs/web_pages.md#소개-scene) · [배치마다 보는 30회 평가](docs/web_pages.md#평가-화면) · [8번 안착과 운반 실패 시간 그래프](docs/img/compare_chart.png) · [PC에서 두 설정 비교하기](docs/web_pages.md#설정-비교) · [실행하는 동안 로그 보기](docs/web_pages.md#실행하는-동안-보기) · [브라우저에서 로봇 움직이기](docs/web_pages.md#웹-제어) · [매일 돌리는 순서와 문제 대응](docs/runbook.md) · [알려진 문제](docs/release.md#알려진-문제) · [읽는 순서](docs/structure.md#처음-볼-때-읽는-순서)

## 빈 수납장 고르기

[선택 기준과 결과](docs/multi_bin.md) · [쉬운 것부터 다섯 난이도](docs/roadmap.md#수납장-선택-난이도) · [배치 방법](docs/setup.md#수납장-두-개와-세-개) · [센서 설치 가이드](docs/sensor_installation.md)

```bash
uv run --locked robo-cleaner --seed 0  # 시드 0은 6번을 채웁니다.
```

`--record`를 붙이면 모델과 자세도 저장합니다. [실행 로그 화면](docs/web_pages.md#사진과-3d-자세-함께-보기)에서 사진과 함께 3D로 봅니다. 다른 사람에게 보낼 때는 [HTML 파일 하나](docs/monitoring.md#한-에피소드를-파일-하나로-만들기)로 만듭니다.

[runner](docs/integration.md#시드로-한-에피소드-실행하기)가 사진에서 목적지를 고르고 `logs/run_0.csv`에 15개 단계를 남깁니다.

**[마커와 바닥 격자 11장을 A4 한 장으로 줄인 실험](docs/fewer_marks.md)** · 휴대폰 세 대로 함께 보면, 수납장 한 개와 상자 한 개부터 두 층 탑까지 다섯 난이도에서 30회씩 모두 지켰습니다. 시뮬레이션에서만 확인했고 로봇에는 아직 넣지 않았습니다.

**[8번 안착과 운반 실패 비교하기](docs/review.md#8번-안착과-운반-실패-비교하기)** · 같은 5.350초에 한쪽은 집게의 두 턱이 모두 상자에 닿았고, 다른 쪽은 한 턱만 닿아 멈췄습니다. 운반 실패는 비교하려고 집게를 일찍 열어 일부러 낸 것입니다.

[MuJoCo WASM 화면](docs/img/compare_grip.png)과 [RViz 2 최종 화면](docs/img/compare_rviz.png)에서 같은 두 에피소드를 확인할 수 있습니다.

**Sensor(vision)**: [설치 도면과 점검표](static/sensor_installation.pdf) · [인쇄용 마커와 바닥 격자](static/bin_markers.pdf)
- 실물 카메라는 아직 설치하지 않았습니다.
- 첫 설치는 [Samsung Galaxy S8+](https://en.wikipedia.org/wiki/Samsung_Galaxy_S8#Camera) 한 대입니다. 두 번째는 Galaxy S7 edge, 세 번째는 Galaxy Grand Max로 [정했습니다](docs/camera.md#어떤-카메라로-시작하나).
- 상판 위 0.650m에서 수직으로 내려다봅니다.

[조명과 카메라 1–3대](docs/bin_views.md) · 8번 바닥에 그림자가 지면 7번을 골랐습니다. [집기 전 실험](scripts/bin_views.py) · [과제별 배치와 광량 표](static/camera_matrix.xlsx)

## 다른 동작 실험

위 과제에 쓰는 기본 동작과, 동작을 하나씩 더해 본 [연습](docs/one_page.md#에피소드마다의-목표와-결과)입니다.

정해 둔 배치에서 조건마다 한 번씩 시뮬레이션했으므로 결과를 성공률로 읽지 않습니다.

### 공중 회전과 탑 실험

**SO-101이 두 층에서 위 상자만 들어 공중에서 뒤집었습니다.**<br />
[핵심 영상 · 9초](docs/img/air_turn.mp4) · [90°와 180° 비교](docs/air_turn.md) · [탑 실험 난이도](docs/roadmap.md#탑-실험-난이도)

| 수직으로 들기 | 옆면이 위로 | 밑면이 위로 |
| :---: | :---: | :---: |
| ![들어 올린 상자](docs/img/air_0.png) | ![90° 기울이기](docs/img/air_90.png) | ![180° 뒤집기](docs/img/air_180.png) |

MuJoCo에서 두 턱(jaw)으로 쥐었을 때 회전 가동 범위:
- 90.04°
- 179.53–179.56°

뒤집은 채 내려놓기와 실물 구동이 남아 있습니다.

`PASS in-air turn`이 나오면 성공입니다.

```bash
uv run --locked python scripts/air_turn.py --angle 180
```

- [높이](docs/tower_height.md) · 평행과 교차 모두 3층 위에 한 개를 더 놓았습니다. 5층에서 아래 상자가 밀렸습니다.
- [집게 경로](docs/tower_paths.md) · 두 층 탑을 양방향으로 돌고 좌우로 넘었습니다.
- [쌍둥이 탑](docs/tower_bridge.md) · 두 층 탑 두 개에 다리를 놓았습니다. 꼭대기와 다리 방향 8가지가 모두 통과했습니다.

### 윗면을 유지하고 옮기기
**두 층에서 맨 위 상자만 집어 옮깁니다.**<br />
[SO-101](models/README.md)이 카메라 한 대로 탑(tower)을 찾습니다.

상자를 수직으로 든 뒤 방향을 유지하거나 손목을 시계 방향으로 90° 돌립니다.

| 제자리 · 교차해 쌓기 | 탑 옆 상판 | 수납장 안 |
| :---: | :---: | :---: |
| ![서로 직각으로 쌓인 두 상자](docs/img/top_home.png) | ![상판에 내려놓은 위 상자](docs/img/top_desk.png) | ![위 상자만 넣은 수납장](docs/img/top_bin.png) |

**[방향 유지와 90° 회전 비교 · 27초](docs/img/top_box.mp4)** · [측정 결과](docs/top_box.md) · [난이도 순서](docs/roadmap.md#쌓기와-회전) · [실물 준비](docs/setup.md)

MuJoCo 고정 배치 결과:
* [AM7T-106MP 탁자](docs/setup.md#am7t-106mp-배치)에서 AprilTag와 ArUco로 [기존 동작 34건](docs/tests.md#공통-탁자와-작업-영역)과 [맨 위 상자 12건](docs/tests.md#맨-위-상자만-옮기기)이 모두 통과했습니다.

아직 실물 검증은 남아 있습니다.

```bash
uv run --locked python scripts/top_box.py home
uv run --locked python scripts/top_box.py desk --angle -90 --tag 4x4
uv run --locked python scripts/top_box.py bin --angle -90 --out results/top
```

`PASS top box`가 나오면 성공입니다.

마지막 명령은 `results/top/`에 카메라 입력과 결과를 저장합니다.

[상판 크기](scenes/table.xml)를 바꾸면 [작업 경계](docs/scene.md#공통-탁자)를 다시 계산합니다.

팔의 최대 작업 반경은 300mm입니다.

### 상판(탁자 표면)에서 집어 손목 돌리기

| 제자리 · −90° | 수납장 · −45° | 다른 상자 위 · −180° |
| :---: | :---: | :---: |
| ![원래 자리에 방향을 바꿔 놓은 상자](docs/img/wrist_home.png) | ![수납장에 비스듬히 놓은 상자](docs/img/wrist_bin.png) | ![반 바퀴 돌린 뒤 쌓은 상자](docs/img/wrist_stack.png) |

**[손목 회전 영상](docs/img/wrist.mp4)** · [측정 결과](docs/wrist_place.md) · [난이도 순서](docs/roadmap.md#쌓기와-회전) · [실물 준비](docs/setup.md)

```bash
uv run --locked python scripts/wrist_place.py home --angle -90 --out results/home
uv run --locked python scripts/wrist_place.py bin --angle -45 --out results/bin
uv run --locked python scripts/wrist_place.py stack --angle -180 --out results/stack_turn
```

`PASS wrist`가 뜨면 성공입니다.

`home`에 `--undo`를 붙이면 손목을 다시 돌려 처음 방향까지 복원합니다.

### 책상에서 굴리기

**[반대로 굴려 제자리로](docs/img/return.mp4)** · [90° 기울여 쌓기](docs/img/tilt_90.mp4) · [180° 뒤집어 쌓기](docs/img/tilt_180.mp4) · [측정 결과](docs/roll_stack.md)

굴릴 때마다 End-effector의 끝만 옆으로 비켜 다시 찍습니다.

90° 굴려 쌓기는 11.02초, 180°는 14.74초가 걸렸습니다.

반대로 굴려 되돌린 네 경우의 위치 오차는 최대 2.35mm였습니다.

<details>
<summary>굴리기 순서와 실행 명령</summary>

| 한 번 굴리기 | 두 번째 굴리기 | 밑면을 위로 쌓은 뒤 |
| :---: | :---: | :---: |
| ![처음 윗면이 옆으로 넘어가는 순간](docs/img/roll_45.png) | ![처음 밑면이 위로 올라오는 순간](docs/img/roll_135.png) | ![8번 마커가 위를 향한 채 쌓인 상자](docs/img/roll_final.png) |

```bash
uv run --locked python scripts/roll_stack.py --angle 180 --return-to-start --out results/back_180
uv run --locked python scripts/roll_stack.py --angle 90 --out results/roll_90
uv run --locked python scripts/roll_stack.py --angle 180 --probe-hold --out results/roll_180
```

왕복은 `PASS roll and return`, 쌓기는 `PASS roll and stack`이 나오면 성공입니다. 결과 폴더에 촬영한 사진과 5ms 간격의 각도·접촉 기록(`roll.csv`)이 남습니다. `--probe-hold`는 [중간 각도를 0.5초간 유지할 수 있는지](docs/roll_stack.md#중간-각도도-유지할-수-있나)도 확인합니다.

</details>

<details>
<summary>기본 쌓기 · 굴리지 않고 바로 쌓기</summary>

**카메라 한 대로 같은 크기의 단색 상자 두 개를 찾아 쌓습니다.**<br />
[SO-101](models/README.md)이 5번 상자를 들어 6번 위에 놓습니다. 아래 상자도 자유롭게 움직입니다.

| 카메라 입력 | 집어 올리기 | 쌓은 뒤 |
| :---: | :---: | :---: |
| ![책상과 두 상자에 붙인 마커 여섯 개](docs/img/stack_top.png) | ![오른쪽 상자를 들어 올리는 팔](docs/img/stack_carry.png) | ![집게가 물러난 뒤 두 층으로 쌓인 상자](docs/img/stack_settle.png) |

**[MuJoCo 영상 보기 · 10초](docs/img/stack_boxes.mp4)** · [측정 결과](docs/stack_boxes.md) · [카메라 설치와 상자 제작](docs/setup.md) · [난이도 순서](docs/roadmap.md#쌓기와-회전)

고정 배치에서 AprilTag와 ArUco 모두 **7.30초**에 안착을 확인했습니다. 두 중심의 수평 거리는 각각 2.68mm와 2.70mm였습니다. 실물은 아직 확인하지 않았습니다.

```bash
uv run --locked python scripts/stack_boxes.py --out results/stack
```

[쌓기 실험](scripts/stack_boxes.py)이 성공하면 `PASS two boxes stacked`가 표시됩니다. `results/stack/`에 입력 사진과 동작 그림 세 장이 남습니다.

</details>

<details>
<summary>첫 과제 · 상자 하나를 수납장에 넣기</summary>

| 카메라 입력 | 집어 올리기 | 수납장에 놓기 |
| :---: | :---: | :---: |
| ![책상과 상자, 수납장에 붙인 마커 여섯 개](docs/img/pick_top.png) | ![그리퍼가 단색 상자를 들어 올린 모습](docs/img/pick_lift.png) | ![수납장에 안착한 상자](docs/img/pick_settle.png) |

[수납장 실험](docs/pick_place.md)에서도 두 마커 모두 7.30초에 안착했습니다. 운반 중 벽 위 여유는 최소 22mm였습니다.

```bash
uv run --locked python scripts/pick_place.py --out results/pick
```

</details>

<details>
<summary>Scene v0 · 기구와 카메라 검사</summary>

기존 [Scene v0](scenes/desk_v0.xml)는 블록 다섯 개와 수납장 두 개를 씁니다. 이 배치에서 팔의 도달 범위와 가림, 카메라의 위치 추정 오차를 측정합니다.

| Scene v0 · 준비 자세 | 위 카메라 · 대기 자세 |
| :---: | :---: |
| <img src="docs/img/scene_v0.png" width="420" alt="책상에 고정한 SO-101과 블록 다섯 개, 수납장 두 개"> | <img src="docs/img/scene_v0_top.png" width="420" alt="팔을 뒤로 접어 블록 다섯 개가 모두 보이는 모습"> |

### 10일차까지의 시뮬레이션 결과

- [카메라 위치 추정 실험](docs/vision.md)에서 관절 영점이 정확할 때 무작위 배치 20개의 블록 위치 오차는 중앙값 0.4mm, 최대 0.9mm였습니다.
- 위치를 미리 지정한 [6일차 기구 실험](docs/mechanism.md)에서는 긴 블록 한 개를 옮기고 안착을 확인하기까지 **5.80초**가 걸렸습니다.
- 손목 관절각 0°에서 손끝이 [목표 21곳](docs/img/reach.png)에 모두 닿았습니다.
- 준비 자세에서는 정사각형 블록 윗면의 8.71%만 보였습니다.
  - [대기 자세](docs/sensors.md#위-카메라의-시야와-가림)에서는 100% 보였습니다.

![왼쪽은 팔이 손잡이가 달린 마커 카드를 물고 카메라에 보여 주는 모습, 오른쪽은 사진에서 찾은 물건의 자리를 선으로 그린 모습](docs/img/camera_only.png)

왼쪽은 마커 카드를 보여 주며 카메라가 어디에 달렸는지 재는 모습입니다. 마커는 교재의 표식으로, 번호를 흑백 무늬로 적은 정사각형입니다. 오른쪽 사진의 검은 선은 마커로 구한 카메라 포즈(위치와 방향)로, 분홍 선은 Scene 파일에 적힌 카메라 포즈로 계산한 물건의 자리입니다.

[ROS 2 판정 서비스](docker/README.md#ros-2-판정-서비스-검증)로 8번 안착과 운반 실패를 판정하고, 응답 유실 뒤 재전송한 결과도 한 행만 기록합니다. [RViz 2 재생](docker/README.md#wsl에서-한-에피소드-재생하기)은 기록한 에피소드를 사용합니다.

```bash
uv run --locked python scripts/check_scene.py
uv run --locked python scripts/pick_poc.py
uv run --locked python scripts/pick_by_camera.py --tolerance
```

[Scene 검사](scripts/check_scene.py)의 `5 0.5`는 블록 5개와 총질량 0.5kg을 뜻합니다.

[집기 실험](scripts/pick_poc.py)이 성공하면 마지막 줄에 `PASS one-block mechanism check (known poses)`가 나옵니다.

[위치 오차 실험](scripts/pick_by_camera.py)은 고정 배치의 집기 위치와 각도를 조금씩 바꾸며 안착할 수 있는 범위를 출력합니다.

### Scene v0를 열거나 그림으로 저장하기

```bash
uv run --locked python scripts/view_scene.py
uv run --locked python scripts/render_scene.py --out overview.png
uv run --locked python scripts/render_scene.py --key standby --camera top --width 640 --height 480 --out top.png
```

첫 명령은 뷰어를 엽니다.

창을 닫고 [그림 저장 명령](scripts/render_scene.py)을 실행하면 저장소 루트에 PNG 두 장이 생깁니다.

</details>

<details>
<summary>Docker로 실행하기 · WSL2 또는 Linux</summary>

저장소 루트에서 ROS 2 Lyrical, RViz 2와 MuJoCo가 담긴 [이미지를 빌드](scripts/docker.sh)합니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
bash scripts/docker.sh
```

검사가 끝나면 `PASS ROS 2 + MuJoCo`가 표시됩니다. 마지막 명령은 컨테이너 셸을 엽니다.

WSLg에서 `bash scripts/docker.sh replay --recheck`로 [세 번의 촬영과 집기 전 정지](docker/README.md#재촬영과-집기-전-정지)를 봅니다. `bash scripts/docker.sh replay`를 실행하면 [수납장 선택부터 안착까지 한 에피소드](docker/README.md#wsl에서-한-에피소드-재생하기)를 볼 수 있습니다. 화면 없이 확인할 때는 `--headless`를 붙이세요. [새로 실행한 재촬영 기록](docs/multi_bin.md#집기-전-세-번-촬영하기)은 `bash scripts/docker.sh replay --recheck --latest`로 봅니다.

[Docker 사용법](docker/README.md)에서 오프라인 실행 방법과 배포 파일의 구성·출처를 확인하세요.

</details>

<details>
<summary>개발 환경과 Scene v0 부분 실험</summary>

로봇을 Scene 파일에서 떼기 전에 Windows 11, CPython 3.15.2, MuJoCo 4.1.0에서 Scene 검사 31개가 통과했습니다. 뗀 뒤에는 Linux, CPython 3.15.3에서 통과했습니다.

[개발 환경 명세](docs/env.md)와 [패키지 설정](pyproject.toml)에서 버전을 확인할 수 있습니다.

| 검사 | 확인할 내용 |
| --- | --- |
| [check_reach.py](scripts/check_reach.py) | 손끝이 닿는 범위 |
| [check_jaw_clearance.py](scripts/check_jaw_clearance.py) | 턱 방향에 따른 카메라 받침과 위팔의 간섭 |
| [check_drive.py](scripts/check_drive.py) | 자세별 관절 토크 |
| [check_sensors.py](scripts/check_sensors.py) | 위 카메라에서 보이는 블록 윗면의 비율 |
| [find_blocks.py](scripts/find_blocks.py) | 카메라가 구한 블록과 수납장의 위치 오차 |
| [compare_views.py](scripts/compare_views.py) | 미리 알려 주는 것과 카메라 수에 따른 위치 오차 비교 |
| [compare_lights.py](scripts/compare_lights.py) | 빛이 달라질 때 찾은 물건과 위치 오차 비교 |
| [compare_things.py](scripts/compare_things.py) | 블록과 다른 사물의 신뢰도 비교 |
| [check_camera.py](scripts/check_camera.py) | [실물 카메라](docs/camera.md)로 찍은 사진에서 잰 블록의 위치 오차 |

각 검사는 `uv run --locked python scripts/check_reach.py`처럼 실행합니다.

```bash
uv run --locked robo-cleaner
uv run --locked pytest -q tests
uv run --locked ruff check .
```

</details>

## 문서와 일차

처음이라면 [읽는 순서](docs/structure.md#처음-볼-때-읽는-순서)부터 봅니다.
- [산출물 목록](docs/register.md): 문서별 버전
- [개발 기록](docs/dev_log.md): 설계 변경 내역 등
- [개발 이력](docs/history.md): 색 분류를 철회한 까닭과 날짜별로 바뀐 것

| 일차 | 주제 | 자료 |
| --- | --- | --- |
| 1 | 팀과 저장소 | [팀 차터](docs/charter.md) · [산출물 목록](docs/register.md) · [저장소 주소](docs/register.md#repository) |
| 2 | 문제 정의 | [문제 정의](docs/problem.md) |
| 3 | 성공 기준 | [요구사항](docs/requirements.md) · [수납장 안착과 정지](docs/tests.md#빈-수납장-선택) |
| 4 | Scene과 구조 | [구성표](docs/scene.md) · [Scene v0](scenes/desk_v0.xml) · [시스템 구조](docs/architecture.md) · [안전 개념](docs/architecture.md#d08-안전-개념) |
| 5 | 기능과 개념 | [기능 분해](docs/functions.md) · [블록도](docs/img/function_blocks.svg) · [개념 설계](docs/concept.md) · [개발 환경](docs/env.md) |
| 6 | 기구 설계 | [집기 실험](docs/mechanism.md) · [로봇과 Scene](docs/scene.md#로봇과-scene을-합치기) · [도달 범위](docs/img/reach.png) · [배치 조건](docs/scene.md#구성표) |
| 7 | 구동과 센서 | [구동과 전원](docs/drive.md) · [센서](docs/sensors.md) · [부품표](docs/bom.md) · [촬영 조건](docs/scene.md#구동과-촬영-조건) · [Eye-to-hand (Third-person) 카메라 영상](docs/img/scene_v0_top.png) |
| 8 | 동작과 위험 | [상태 전이](docs/behavior.md) · [정지 기준](docs/risk.md) · [위험 목록](docs/plan.md) |
| 9 | 개발 기준 | [시스템 구조](docs/architecture.md) · [모듈과 함수](docs/software.md) · [데이터 흐름 SVG](docs/img/software_flow.svg)<br />[테스트와 추적표](docs/tests.md) · [개발 계획](docs/wbs.md) · [산출물 목록](docs/register.md) |
| 10 | 저장소 구조와 카메라 | [구조 대응표](docs/structure.md) · [모듈을 만드는 순서와 명세](docs/spec/README.md) · [설정 숫자](config/robo_cleaner.toml)<br />[코드](src/robo_cleaner/) · [테스트](tests/) · [개발 기록](docs/dev_log.md)<br />[카메라로 위치 구하기](docs/vision.md) · [실물 카메라로 먼저 확인하기](docs/camera.md) · [로드맵](docs/roadmap.md) |
| 11 | 통합과 데모 | [통합 기록](docs/integration.md) · [영상](docs/demo/day11/bin8.mp4) · [단계 CSV](docs/demo/day11/logs/run_bin8.csv) · [판정 CSV](docs/demo/day11/logs/results.csv) · [공통 실행기](docs/spec/run.md) · [통합 테스트](docs/tests.md#실행기와-코어-통합-결과) |
| 11 | 비교 실험과 기록 | [외부 검토 가이드](docs/review.md) · [시연과 난이도](docs/integration.md) · [단계별 기록](docs/integration.md#어느-단계에서-멈췄는지-남기기) · [공통 로거](docs/spec/logger.md) · [U-09](tests/unit/test_logger.py) · [I-04와 T-07](docs/tests.md#i-04와-t-07-판정-및-기록-검증) · [ROS 2 검증 결과](docs/tests.md#ros-2-서비스에서-i-04와-t-07-검증) · [관제 흐름도](docs/monitoring.md) · [MuJoCo WASM 검증](docs/monitoring.md#브라우저에서-자세-대조하기) · [RViz 2 재생](docs/monitoring.md#rviz-2에서-한-에피소드-재생하기) |
| 11 | 집기 전 재촬영 | [8번 선택 → 7번 우회 → 정지](docs/multi_bin.md#집기-전-세-번-촬영하기) · [RViz 2 재생](docker/README.md#재촬영과-집기-전-정지) |
| 12 | 30회 평가와 결함 기록 | [평가 결과 23/30](docs/eval.md) · [결함 여섯 건](docs/defects.md) · [에피소드별 결과](docs/demo/day12/layout.csv) · [평가 도구](scripts/eval30.py) |
| 13 | 결함 수정과 v1.0 | [릴리스 노트](docs/release.md) · [고친 결함 다섯 건](docs/fixes.md) · 같은 시드와 새 시드에서 각 30/30 · [에피소드별 결과](docs/demo/day13/) |
| 14 | 인수 테스트와 파일럿 제안 | [사용자가 하는 일로 본 결과](docs/uat.md) · [오차를 넣어 본 결과와 파일럿 제안](docs/pilot.md) · 사진 잡음과 두 배 무거운 상자에는 30/30, 서보가 실물만큼 무르면 하나도 옮기지 못함 |
| 15 | 설치 안내와 운영 절차 | [처음 한 번](#처음-한-번) · [설치부터 기록 찾기까지](docs/README.md) · [매일 돌리는 순서와 증상별 대응](docs/runbook.md) · [배포 묶음](docs/register.md#배포-묶음) |
| 16 | 7일 운영과 최종 정리 | [운영 리포트](docs/ops_report.md) · [최종 정리](docs/final.md) · [한 페이지 요약](docs/one_page.md) · [마커를 A4 한 장까지 줄인 실험](docs/fewer_marks.md) · 렌즈에 지문이 묻었다고 가정하고 기록으로 원인을 찾음 |


| 구분 | 항목 | 내용 |
| --- | --- | --- |
| 작업 환경 | AM7T-106MP · 1,000 × 600 × 720mm | [평면도](docs/img/am7_layout.svg) · [크기 변경](docs/scene.md#공통-탁자) · [경계 테스트](tests/integration/test_table_workspace.py) |
| 빈 수납장 선택 | 두 개와 세 개, 번호 지정과 자동 선택 | [실험](docs/multi_bin.md) · [테스트](docs/tests.md#빈-수납장-선택) |
| 탑 실험 | 돌리기, 높이, 회피, 다리 놓기 | [난이도](docs/roadmap.md#탑-실험-난이도) · [결과](docs/tests.md#탑-실험) |
| 맨 위 상자 | 두 층에서 위 상자만 옮기기 | [실험](docs/top_box.md) · [영상](docs/img/top_box.mp4) |
| 손목 회전 | 제자리, 수납장, 다른 상자 위 | [실험](docs/wrist_place.md) · [영상](docs/img/wrist.mp4) |
| 굴려 쌓기 | 90°와 180° | [Scene](scenes/roll_stack.xml) · [실험](docs/roll_stack.md) · [왕복 영상](docs/img/return.mp4) |
| 쌓기 | 같은 상자 두 개 | [Scene](scenes/stack_boxes.xml) · [실험](docs/stack_boxes.md) · [영상](docs/img/stack_boxes.mp4) |
| 범위 변경 | 한 상자 집어 옮기기 | [Scene](scenes/pick_place.xml) · [실험](docs/pick_place.md) · [실물 준비](docs/setup.md) |

<details>
<summary>폴더 구성과 교안에서 달라진 점</summary>

1일차 교안 15쪽의 폴더에서 시작해 10일차 교안 8쪽의 표준 구조로 넓혔습니다. 파일마다 놓을 자리는 [구조 대응표](docs/structure.md)에 있습니다.

![1일차 교안 15쪽](static/day1-page15.png)

| 폴더 | 내용 |
| --- | --- |
| [src/robo_cleaner/](src/robo_cleaner/) | 감지·판단·행동·안전·기록·연결 여섯 층.<br />어떤 파일이 있는지는 [구조 대응표](docs/structure.md)에 있습니다 |
| [config/](config/) · [models/](models/) · [scenes/](scenes/) | 설정 숫자, 로봇 모델, 로봇이 없는 Scene XML |
| [tests/](tests/) | 단위·전이·통합·시스템 테스트와 동기화 도구의 테스트 |
| [scripts/](scripts/) | 부분 실험과 동기화 도구 |
| [docs/](docs/) · [docs/spec/](docs/spec/) · [docs/img/](docs/img/) | 설계 문서, 코드 명세, 실험 그림 |
| [static/](static/) | 교안에서 참고한 그림 |
| `logs/` · `results/` | 실행할 때 생기는 기록. git에는 올리지 않으므로 [처음 실행한 뒤](docs/README.md#기록은-어디에-남나)에 보입니다 |

- 5일차 기능 블록도는 [SVG](docs/img/function_blocks.svg)로 저장했습니다.
  - 과정의 개발 환경 표는 확인이 필요합니다.
- 4일차부터 내려받아 쓰던 로봇 모델은 10일차 교안 10쪽에 따라 [`models/`](models/README.md)에 뒀습니다.
- 7일차에는 4일차의 XML과 배치를 유지하고 Scene 구성표에 구동과 촬영 조건을 추가했습니다.
- 9일차 모듈과 일정은 개발 계획입니다.
- [로드맵](docs/roadmap.md)은 교안이 요구하지 않는 문서입니다.
  - 단계 번호는 [팀 차터](docs/charter.md#범위)의 묶음 번호와 같습니다. 1단계 다음은 [웹 관제](docs/roadmap.md#2단계-웹-관제-모바일-원격제어와-알림)입니다.

</details>

<details>
<summary>Scene v0의 요구사항과 테스트, 인터페이스, 기능의 대응 관계</summary>

[인터페이스](docs/architecture.md#인터페이스-표)는 ①–⑨로 표시합니다.

S 번호는 D08에서 안전 항목, D04에서 상태 전이 테스트를 가리킵니다.

| 정리 조건 | D03 요구사항 | 확인 테스트 | D06 인터페이스 | D08 안전 개념 | 기능 | 형태 비교 |
| --- | --- | --- | --- | --- | --- | --- |
| 빈 수납장에 안착하거나 집기 전 정지 | [수납장 선택](docs/requirements.md#빈-수납장-선택) | [선택·재판단](docs/tests.md#빈-수납장-선택) | ①, ②, ③, ⑥, ⑧ | S-04 | F-01, F-02, F-04, F-06, F-07 | 사용 |
| "떨어뜨리지 않고" | R-02 | T-03 | ⑧ | S-02 | F-04, F-05, F-07 | |
| "2분 안에" | R-03 | T-04 | ③, ⑧ | S-04 | F-03, F-05, F-07 | 사용 |
| (실패해도 에피소드를 끝냄) | R-04 | T-05 | ④, ⑦, ⑨ | | F-08 | |
| (안전) | R-05 | T-06 | ③, ④, ⑤, ⑦, ⑧ | S-01, S-03 | F-09 | 사용 |
| (여러 에피소드의 기록) | R-06 | T-07 | ⑧, ⑨ | | F-10 | |

[개념 설계](docs/concept.md)에서는 상자 한 개의 수납 가능성, R-03, R-05로 세 가지 후보를 비교해 책상에 고정한 SO-101을 골랐습니다.

</details>

## 라이선스

Copyright (C) 2026 Kwangseok-Won and contributors

이 저장소의 코드, 설정과 문서는 [GNU AGPL 3판 또는 그 이후 판](LICENSE)(`AGPL-3.0-or-later`)으로 공개합니다. 누구나 쓰고 고칠 수 있습니다. 남에게 주거나 고친 판을 네트워크로 쓰게 하면, 받거나 쓰는 사람에게 그 소스도 같은 조건으로 줍니다. 지킬 것 [세 가지](docs/licenses.md)를 먼저 읽습니다. 보증은 없습니다.

SO-101 모델(Apache-2.0)과 교안의 그림처럼 [우리가 만들지 않은 것](docs/licenses.md#우리가-만들지-않은-것)에는 적용하지 않습니다. YOLO, COCO와 DINOv3를 함께 쓸 때의 조건은 [라이선스와 함께 쓸 수 있는 것](docs/licenses.md#yolo-coco-dinov3와-맞나)에 있습니다.
