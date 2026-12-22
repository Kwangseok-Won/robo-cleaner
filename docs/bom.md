# 부품표 · 책상 정리 로봇팔

03 Design ⑥ · 7일차 작성 · 10일차 개정 · PM 작성 · 개인 검토 · 상태 작성 · v0.6 · 관련 R-01, R-05, R-07

부품표(bill of materials, BOM)는 [Scene D07](scene.md)과 [구동·전원 검토](drive.md), [센서 설계](sensors.md)를 연결합니다.

7일차 교안 19쪽의 다섯 칸을 따랐습니다. 팔 한 대를 기준으로 합니다.

![7일차 교안 19쪽](../static/day7-page19.png "7일차 교안 19쪽")

| 부품 | 사양 | 수량 | 시뮬레이션에서는 | 근거 문서 |
| --- | --- | ---: | --- | --- |
| SO-101 기구부와 집게 | 책상에 고정, 팔 5축과 집게 1축 | 1세트 | Menagerie의 `robotstudio_so101` | [기구 설계](mechanism.md) |
| 위치 서보 | 비교 후보 STS3215 12V판,<br />모델 토크 한계 ±2.94N·m | 6개 | 팔 5축과 집게의 위치 구동기 | [구동](drive.md) |
| 모터 제어 보드와 USB 케이블 | 서보 6개 연결,<br />12V판 호환 여부 미정 | 각 1개 사용 | 전기·통신 모델 없음 | [구동](drive.md),<br />[원 부품표](https://github.com/TheRobotStudio/SO-ARM100/blob/main/README.md#L94-L104) |
| 서보용 전원 | 후보 전압 12V, 정격 전류 미정 | 1개 | 전원 모델 없음 | [전원](drive.md#실물-서보와-전원) |
| 책상 고정용 클램프 | 고정점과 허용 모멘트 미정 | 2개 | 받침을 월드에 고정 | [고정 근거](drive.md#받침을-고정하는-이유),<br />[원 부품표](https://github.com/TheRobotStudio/SO-ARM100/blob/main/README.md#L94-L104) |
| 위 카메라 | 일반 컬러 카메라, 세로 화각 50°, 640 × 480픽셀 후보.<br />깊이 카메라는 쓰지 않습니다 | 1대 | `top` | [센서](sensors.md) |
| 마커 카드와 책상 마커 | AprilTag 36h11.<br />카드의 검은 사각형 60mm, 책상용 50mm | 카드 1장,<br />책상용 4장 | [실험 코드](../scripts/find_blocks.py)가 Scene에 더함 | [카메라 실험](vision.md) |
| 손목 카메라 | 세로 화각 61° | 미정.<br />쓸지 정하지 않았습니다 | `wrist_cam` | [센서](sensors.md#어떤-센서로-위치를-구하나) |
| 테스트용 블록 | 각 0.1kg,<br />빨강 2개와 초록 2개, 파랑 1개 | 5개 | `block_red_*`,<br />`block_green_*`,<br />`block_blue_0` | [Scene](scene.md#구성표) |
| 수납장 | 안쪽 11 × 11cm, 벽 높이 3cm | 2개 | `bin_red`, `bin_green` | [Scene](scene.md#구성표) |
| 책상 | 윗면 90 × 100cm, 높이 0.40m | 1개 | `desk` | [Scene](scene.md#구성표) |

## 실물 확인이 필요한 것

- 원 부품표의 팔 한 대 구성은 7.4V판 기준이고 USB 케이블은 2개 묶음입니다.
  - 12V판은 제조사 사양과 보드 호환성, 전원 용량을 확인하기 전까지 비교 후보로 둡니다.
- 받침 고정 강도, 집게의 마찰과 마모, 기어의 유격(backlash), 통신 지연은 현재 Scene에서 판단할 수 없습니다.
- 카메라의 형번, 거치대와 전원, 전원 차단 시 낙하를 막는 방법도 정해야 합니다.
