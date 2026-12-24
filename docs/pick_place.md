# 단안 카메라로 상자 한 개 옮기기

04 Development · 시뮬레이션·개발 작성 · QA 검토 · 상태 작성 · v0.1 · 관련 R-02, R-03, R-05

[합격 기준](requirements.md#단색-상자-한-개) · [상자 제작과 카메라 설치](setup.md) · [쌓기와 회전](roadmap.md#쌓기와-회전)

**SO-101이 사진 한 장에서 상자와 열린 수납장을 찾습니다.** 팔을 움직이기 전에 목적지를 정합니다. 수납장에 상자를 넣으면 바닥 마커가 가려지기 때문입니다.

| 0초 · 위에서 촬영 | 4.20초 · 들어 올리기 | 7.30초 · 안착 확인 |
| :---: | :---: | :---: |
| ![책상 4곳과 상자, 수납장에 붙인 마커](img/pick_top.png) | ![두 턱으로 상자 양옆을 잡은 모습](img/pick_lift.png) | ![집게를 열고 물러난 뒤 수납장 안에 남은 상자](img/pick_settle.png) |

가운데와 오른쪽은 관찰용 그림입니다. 제어에는 왼쪽 사진 한 장만 씁니다.

## 실행하기

저장소 루트에서 실행합니다. 화면이 없는 Linux에서는 먼저 `export MUJOCO_GL=egl`을 실행합니다.

```bash
uv sync --locked
uv run --locked python scripts/pick_place.py --out results/pick
uv run --locked python scripts/pick_place.py --tag 4x4
uv run --locked pytest -q tests/integration/test_pick_place.py
```

- 첫 실험은 AprilTag 36h11을 씁니다. `results/pick/`에 입력 사진 `top.png`와 `lift.png`, `carry.png`, `settle.png`를 저장합니다.
- 두 번째는 ArUco 4×4 50으로 바꿔 같은 배치를 확인합니다.
- 마지막 줄이 `PASS one box in one bin`으로 시작하면 성공입니다. `STOP`이면 원인을 확인한 뒤 다시 실행합니다.

## 한 장에서 위치를 구하는 방법

1. [Scene](../scenes/pick_place.xml)에 SO-101과 마커를 붙입니다. 종이에는 질량과 충돌을 주지 않습니다. 상자는 자유 관절로 움직이며 두 턱과의 접촉으로 들어 올립니다.
2. [사진에서](../scripts/pick_place.py) 마커 1–4의 모서리 16개를 찾습니다. 카메라의 화각과 [자로 잰 책상 좌표](setup.md#마커-인쇄와-배치)로 카메라 위치와 방향을 구합니다.
3. 마커 5는 상판에서 40mm, 6은 5mm 위에 있습니다. 각각 종이 두께 0.1mm를 더합니다. 픽셀에서 뻗은 시선이 그 높이와 만나는 곳이 모서리입니다. 네 점의 평균이 중심입니다.
4. 상자 마커의 윗변과 아랫변에서 긴 변의 방향을 구합니다. [그리퍼](../scripts/pick_by_camera.py)를 먼저 돌려 짧은 쪽 40mm를 물고, 들어 올린 뒤 수납장으로 옮기며 손목 방향을 맞춥니다.

**높이는 미리 잰 값입니다.** 층수가 바뀌는 탑이나 옆으로 세운 상자에는 이 계산을 그대로 쓰지 않습니다.

## 어떤 때 멈추나

- 번호가 빠지거나 겹치면 움직이지 않습니다. 책상 마커의 모서리를 사진에 다시 그렸을 때 관측한 위치와 2픽셀 넘게 어긋나도 멈춥니다.
- 상자·수납장 마커의 모서리가 정해 둔 정사각형에서 3mm 넘게 벗어나면 멈춥니다. 두 값은 [첫 실험 설정](../config/robo_cleaner.toml)입니다.
- 수납장 바깥 면에서 상자 중심까지의 거리가 상자 밑면 대각선의 절반 이하면 집지 않습니다. 두 방향 모두 관절 목표를 구하지 못해도 멈춥니다.

## MuJoCo 결과

[집기와 판정](../scripts/pick_poc.py)은 관절 명령을 따라가며 5ms마다 손끝과 낙하를 확인합니다. 시뮬레이터의 실제 위치와 접촉은 결과를 검사할 때 씁니다.

| 고정 배치 · 각 1회 | AprilTag | ArUco |
| --- | ---: | ---: |
| 들어 올린 뒤 상자 밑면 높이 | 54.76mm | 54.77mm |
| 운반 중 벽 위 최소 여유 | 22.00mm | 22.01mm |
| 운반 중 양쪽 턱 접촉 | 240/240회 | 240/240회 |
| 바닥 안착과 집게 분리 | 통과 | 통과 |
| 대기 자세부터 정지 확인까지 | 7.30초 | 7.30초 |

시간은 시뮬레이션 기준입니다. 수납장의 벽은 월드 좌표축에 나란히 고정합니다. [변경 배치 테스트](../tests/integration/test_pick_place.py)는 상자를 회색으로 바꾸고 상자·수납장·카메라를 옮겨 다시 집습니다. 무작위 배치의 성공률이나 실물 성능은 측정하지 않았습니다.

팔을 펼 때 구동기 다섯 개가 동시에 토크 한계에 닿았습니다. [전원과 하중](drive.md)을 실물에서 확인하기 전에는 이 관절 명령을 실물 팔에 보내지 않습니다.

## 참고한 모델

[MuJoCo 예제](https://github.com/google-deepmind/mujoco/tree/main/model)의 [container.xml](https://github.com/google-deepmind/mujoco/blob/main/model/replicate/container.xml)은 벽 하나를 90°씩 돌려 네 면을 만듭니다. 여기서는 안쪽 폭과 두께를 직접 잴 수 있도록 바닥판과 벽 네 장을 각각 상자로 만들었습니다. [SO-101 모델](../models/README.md)은 두 Scene에서 함께 씁니다.
