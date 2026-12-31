# 단안 카메라로 같은 상자 두 개 쌓기

04 Development · 시뮬레이션·개발 작성 · QA 검토 · 상태 작성 · v0.3 · 관련 R-02, R-03, R-05

[MuJoCo 영상](img/stack_boxes.mp4) · [합격 기준](requirements.md#상자-두-개-쌓기) · [인쇄용 마커](../static/stack_markers.pdf) · [상자 제작](setup.md)

**오른쪽 5번 상자를 왼쪽 6번 위에 놓습니다.** 두 상자는 같은 단색이고 크기(60×40×40mm)와 질량(100g)도 같습니다. 아래 상자를 책상에 고정하지 않았습니다.

| 위 카메라 입력 | 들어 올리기 | 내려놓기 직전 | 집게가 물러난 뒤 |
| :---: | :---: | :---: | :---: |
| ![윗면의 마커 두 개와 책상 기준점 네 개](img/stack_top.png) | ![집게로 5번을 들어 올린 모습](img/stack_carry.png) | ![6번 바로 위에 정렬한 5번](img/stack_lower.png) | ![집게와 떨어져 두 층으로 놓인 상자](img/stack_settle.png) |

네 장은 12월 31일에 지금의 탁자([AM7T-106MP](setup.md#am7t-106mp-배치))에서 한 번 실행해 찍었습니다. 위의 영상은 12월 24일, 탁자를 바꾸기 전에 만들어 상판이 더 깊습니다.

## 수납장에 넣을 때와 달라진 점

- [수납장](pick_place.md)의 안쪽은 110×110mm입니다. 이번에는 60×40mm인 윗면에 같은 크기의 밑면을 맞춥니다. 6번 마커도 5번과 같은 30mm로 줄입니다.
- 대기 자세에서 찍은 사진 한 장(640×480)으로 두 상자의 중심과 긴 변 방향을 구합니다. 책상 마커 1–4의 위치와 상자 높이 40mm는 미리 압니다.
- 집게가 5번의 폭 40mm를 물고 들어 올립니다. 옮기는 동안 손목을 돌려 두 상자의 긴 변을 맞춥니다. 상자 윗면은 계속 위를 향합니다.
- 아래 상자가 밀리지 않도록 위 상자의 중심 목표를 상판 위 66mm로 잡았습니다. 쌓인 뒤의 중심 높이 60mm에 집게가 처지는 만큼 여유 6mm를 더했습니다.
- 집게를 떼면 5번이 6번에, 6번이 책상에 힘을 전달해야 합니다. 집게가 물러난 뒤 5ms마다 [정렬과 안착](requirements.md#상자-두-개-쌓기)을 확인합니다.

[Scene](../scenes/stack_boxes.xml)에서 두 상자는 모두 자유 관절(free joint)로 움직입니다. [실험 코드](../scripts/stack_boxes.py)는 팔의 구동기에만 명령을 줍니다. 옆에서 본 화면과 영상의 거리 표시는 결과를 확인하는 용도입니다.

## 결과

12월 24일에 MuJoCo 4.1.0에서 고정 배치로 한 에피소드씩 실행했습니다. 7.30초에 마지막 검사를 마쳤습니다. 탁자를 바꾼 뒤 다시 실행해도 표의 값은 모두 같았습니다. 영상은 AprilTag 실행의 처음과 끝을 잠시 멈춰 보여 줍니다.

| 측정값 | AprilTag 36h11 | ArUco 4×4 | 기준 |
| --- | ---: | ---: | ---: |
| 운반 중 두 상자 사이의 최소 수직 간격 | 12.11mm | 12.11mm | 0mm 초과 |
| 아래 상자가 처음 위치에서 가장 멀리 밀린 거리 | 0.108mm | 0.107mm | 5mm 이하 |
| 두 중심의 최종 수평 거리 | 2.68mm | 2.70mm | 5mm 이하 |
| 두 중심의 최종 높이 차이 | 39.79mm | 39.79mm | 40±1mm |
| 긴 변의 최종 방향 차이 | 0.65° | 0.67° | 5° 이하 |
| 0.5초간 연속 안착 | 100/100회 | 100/100회 | 모두 통과 |

[추가 테스트](../tests/integration/test_stack_boxes.py)에서는 카메라를 10mm 옮기고 아래 상자를 x축으로 12mm, y축으로 6mm 옮겨 20° 돌렸습니다. AprilTag로 쌓은 뒤 수평 거리는 3.21mm였습니다.

무작위 배치 성공률과 실물 성능은 측정하지 않았습니다. [90°와 180° 굴려 쌓기](roll_stack.md)에서는 집기 전에 상자의 면을 바꿉니다.

## 다시 실행하기

저장소 루트에서 실행합니다. 화면이 없는 Linux에서는 먼저 `export MUJOCO_GL=egl`을 실행합니다.

```bash
uv run --locked python scripts/stack_boxes.py --out results/stack
uv run --locked python scripts/stack_boxes.py --tag 4x4
uv run --locked pytest -q tests/integration/test_stack_boxes.py
```

첫 명령은 `results/stack/`에 사진 네 장을 남깁니다. 끝에 `PASS two boxes stacked`가 표시되면 성공입니다.

[마커 PDF](../static/stack_markers.pdf)에서 한 페이지만 골라 100%로 인쇄합니다. 첫 장은 AprilTag, 둘째 장은 ArUco입니다. `uv run --locked python scripts/stack_boxes.py --sheet stack.svg`로 첫 장의 원본을 만들 수 있습니다.
