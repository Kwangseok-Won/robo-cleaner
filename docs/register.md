# 산출물 목록: 책상 정리 로봇팔

16일차 · 상태 작성 · v0.91

- 수납과 쌓기 · [수납장에 넣기](requirements.md#단색-상자-한-개), [빈 수납장 선택](requirements.md#빈-수납장-선택), [상자 두 개 쌓기](requirements.md#상자-두-개-쌓기)
- 회전과 탑 · [손목 회전](requirements.md#손목-회전), [굴리기와 복원](requirements.md#굴려-쌓기), [맨 위 상자](requirements.md#맨-위-상자만-옮기기), [공중 회전](requirements.md#공중에서-기울이기와-뒤집기), [탑 실험](requirements.md#탑-실험)

[색 분류 에피소드 철회](requirements.md#공통-요구사항과-검증)로 종료한 번호는 이전 기록에서만 씁니다.

양식은 1일차 교안 14쪽의 예시안을 따랐습니다.<br />
"관련 요구사항" 열은 1일차 교안 14쪽의 머리말 예를 따라 더했습니다.

![1일차 교안 14쪽. 작성자, 검토자, 상태, 버전을 기록하는 산출물 목록 예시](../static/day1-page14.png)

| ID | 산출물 | 실무 명칭 | 스테이지 | 작성 | 검토 | 상태 | 버전 | 파일 | 관련 요구사항 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| D01 | 문제 정의서 | Problem Statement | 01 | 개인 | 개인 | 작성 | v0.12 | [problem.md](problem.md) | 없음 |
| D02 | 팀 차터 | Project Charter | 01 | PM | 개인 | 작성 | v0.14 | [charter.md](charter.md) | 없음 |
| D03 | 요구사항 명세 | Requirements Specification | 02 | PM | QA | 작성 | v0.29 | [requirements.md](requirements.md) | R-02–R-06 |
| D04 | 테스트 목록과 요구사항 추적표 | Test Plan and Traceability Matrix | 03 | QA·운영 | 개인 | 작성 | v0.57 | [tests.md](tests.md) | R-02–R-06 |
| D05 | 개발 계획과 완료 기준 | Work Breakdown Structure | 03 | PM | 개인 | 작성 | v0.80 | [wbs.md](wbs.md) | R-02–R-06 |
| D05 | 프로젝트 위험 목록 | Risk Register | 03 | PM | 개인 | 작성 | v0.14 | [plan.md](plan.md) | R-02–R-06 |
| D06 | 시스템 구조 | System Architecture | 03 | 시뮬레이션 | 개발·QA | 작성 | v1.9 | [architecture.md](architecture.md),<br />[아키텍처 다이어그램](img/architecture.svg) | R-02–R-06 |
| D07 | Scene 구성표 | Scene Specification | 03 | 시뮬레이션 | 개인 | 작성 | v0.29 | [scene.md](scene.md), [table.xml](../scenes/table.xml),<br />[top_box.xml](../scenes/top_box.xml), [roll_stack.xml](../scenes/roll_stack.xml), [stack_boxes.xml](../scenes/stack_boxes.xml), [pick_place.xml](../scenes/pick_place.xml), [desk_v0.xml](../scenes/desk_v0.xml) | R-02, R-05 |
| D08 | 안전 개념 | Safety Concept | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.15 | [risk.md](risk.md) | R-02, R-03, R-05 |
| 설계 ① | 기능 분해서 | Functional Decomposition | 03 | PM | QA | 작성 | v0.14 | [functions.md](functions.md),<br />[function_blocks.svg](img/function_blocks.svg) | R-02–R-06 |
| 설계 ② | 개념 설계서 | Concept Design | 03 | PM | 팀 전원 | 작성 | v0.13 | [concept.md](concept.md) | R-03, R-05 |
| 없음 | 개발 환경 명세 | Development Environment | 03 | 개발 | 개인 | 작성 | v0.25 | [env.md](env.md) | 없음 |
| 없음 | 라이선스와 함께 쓸 수 있는 것 | Licences | 미정 | PM | 개발 | 작성 | v0.1 | [licenses.md](licenses.md), [LICENSE](../LICENSE), [테스트](../tests/test_licenses.py) | 없음 |
| 설계 ③ | 기구 설계 | Mechanical Design | 03 | 시뮬레이션 | 개발·QA | 검토 | v0.10 | [mechanism.md](mechanism.md),<br />[도달 확인 그림](img/reach.png) | R-02, R-03, R-05 |
| 설계 ④ | 구동과 전원 검토 | Drives and Power | 03 | 시뮬레이션 | 개인 | 작성 | v0.12 | [drive.md](drive.md) | R-03, R-05 |
| 설계 ⑤ | 센서 설계 | Sensor Design | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.13 | [sensors.md](sensors.md) | R-02–R-06 |
| 설계 ⑥ | 부품표 | Bill of Materials | 03 | PM | 개인 | 작성 | v0.12 | [bom.md](bom.md) | R-05 |
| 설계 ⑦⑨ | D06 소프트웨어 구조 | Software Architecture | 03 | 개발 | 팀 전원 | 작성 | v1.6 | [software.md](software.md),<br />[데이터 흐름 SVG](img/software_flow.svg) | R-02–R-06 |
| 설계 ⑧ | 동작 설계 | Motion Design | 03 | 시뮬레이션 | 개발·QA | 작성 | v0.18 | [behavior.md](behavior.md),<br />[정상 동작과 재시도](img/behavior_flow.svg),<br />[정지와 판정](img/behavior_stop.svg) | R-02–R-06 |
| 없음 | 제어 방식 | Control Approach | 04 | 개발·시뮬레이션 | QA | 작성 | v0.5 | [control.md](control.md), [재는 코드](../scripts/check_control.py), [테스트](../tests/integration/test_control.py) | R-02–R-05 |
| 없음 | 구조 대응표 | Repository Structure Map | 04 | 개발·QA | 팀 전원 | 작성 | v0.45 | [structure.md](structure.md) | R-02–R-06 |
| 없음 | 코드 명세 | Module Specifications | 04 | 개발·QA | 팀 전원 | 작성 | v0.17 | [모듈을 만드는 순서](spec/README.md),<br />[명세 양식](spec/_template.md), [점검표 양식](spec/_check_template.md),<br />[config.md](spec/config.md), [이전 판정 함수 철회](spec/judge.md), [sim.md](spec/sim.md), [로거 명세](spec/logger.md), [구현](../src/robo_cleaner/logging/logger.py), [U-09](../tests/unit/test_logger.py), [실행기 명세](spec/run.md), [실행기](../src/robo_cleaner/run.py), [인수 검사](../tests/integration/qa_run.py) | R-02–R-06 |
| 없음 | 카메라 실험 | Vision Experiment | 04 | 시뮬레이션·개발 | QA | 작성 | v0.9 | [vision.md](vision.md),<br />[보정과 결과 그림](img/camera_only.png) | 없음 |
| 없음 | 실물 카메라 확인 | Camera Check | 04 | 시뮬레이션·개발 | QA | 작성 | v0.9 | [camera.md](camera.md),<br />[인쇄할 종이와 결과 그림](img/camera_check.png) | 없음 |
| 없음 | 통합과 데모 | Integration and Demo | 04 | 개발·시뮬레이션 | QA | 작성 | v0.17 | [integration.md](integration.md), [실행기 측정값](demo/day11/launcher.json), [한 에피소드 영상](demo/day11/bin8.mp4), [경로와 단계](demo/day11/path.svg), [로그](demo/day11/logs/), [두 번의 대조](demo/day11/repeat.json),<br />[안착·정지 비교](img/bin_demo.mp4), [I-04와 T-07](tests.md#i-04와-t-07-판정-및-기록-검증), [사건](demo/bin8_events.jsonl), [결과](demo/bin8_results.csv), [ROS 2 검증](tests.md#ros-2-서비스에서-i-04와-t-07-검증), [요청별 보고서](demo/ros2_judge.json), [사건](demo/ros2_events.jsonl), [결과](demo/ros2_results.csv) | R-02–R-06 |
| 없음 | 30회 평가 | Evaluation Report | 05 | QA·운영 | PM | 작성 | v0.6 | [eval.md](eval.md), [평가 도구](../scripts/eval30.py), [배치](../scripts/bin_layout.py), [그림](img/eval_day12.svg),<br />[배치만 바꾼 30회](demo/day12/layout.csv), [카메라](demo/day12/camera.csv), [따뜻한 빛](demo/day12/warm.csv), [차가운 빛](demo/day12/cold.csv), [빛 25%](demo/day12/dim.csv), [사건 기록](demo/day12/events.jsonl) | R-02–R-06 |
| 없음 | 결함 기록 | Defect Log | 05 | QA·운영 | 개발 | 작성 | v0.3 | [defects.md](defects.md) | R-02–R-06 |
| 없음 | 결함 수정 기록 | Defect Fix Record | 05 | 개발 | QA | 작성 | v0.3 | [fixes.md](fixes.md), [그림](img/eval_day13.svg), [에피소드별 결과](demo/day13/), [결함 테스트](../tests/integration/test_defects.py) | R-02–R-06 |
| 없음 | v0.9.1 릴리스 노트 | Release Notes | 05 | QA | PM | 작성 | v0.8 | [release.md](release.md) | R-02–R-06 |
| 없음 | 인수 테스트 | User Acceptance Test | 06 | PM | 사용자 역할 미정 | 작성 | v0.2 | [uat.md](uat.md), [테스트](../tests/integration/test_acceptance.py) | R-02–R-06 |
| 없음 | 시뮬레이션의 한계와 파일럿 제안 | Pilot Proposal | 06 | PM | 팀 전원 | 작성 | v0.4 | [pilot.md](pilot.md), [그림](img/eval_day14.svg), [오차별 결과](demo/day14/), [오차를 넣는 코드](../scripts/bin_errors.py) | R-02–R-06 |
| 없음 | README | README | 07 | 시뮬레이션·운영 | 팀 전원 | 작성 | v0.3 | [README.md](../README.md), [테스트](../tests/test_readme.py) | R-06 |
| 없음 | 문서 안내 | Documentation Guide | 미정 | 개발 | QA | 작성 | v0.2 | [docs/README.md](README.md), [테스트](../tests/test_readme.py) | 없음 |
| 없음 | 외란에 강한 제어 | Robust Control Study | 06 | 개발·시뮬레이션 | QA | 작성 | v0.2 | [robust_control.md](robust_control.md), [그림](img/robust_control.svg), [에피소드별 결과](demo/robust/), [고전 보정](../scripts/steady_arm.py), [견주는 코드](../scripts/compare_controls.py), [테스트](../tests/integration/test_compare_controls.py) | R-02–R-06 |
| 없음 | 학습한 보정 | Learned Correction | 06 | 개발 | QA | 작성 | v0.1 | [설명과 가중치](../models/correction/README.md), [배우는 코드](../scripts/learn_correction.py), [여러 에피소드를 한꺼번에 실행하는 코드](../scripts/pick_batch.py), [팔에서 쓰는 코드](../scripts/learned_arm.py), [학습 곡선](img/learning.svg) | R-02–R-06 |
| 없음 | 운영 절차 | Runbook | 07 | 시뮬레이션·운영 | 팀 전원 | 작성 | v0.11 | [runbook.md](runbook.md) | R-02–R-06 |
| 없음 | 운영 리포트 | Operation Report | 08 | QA·운영 | 팀 전원 | 작성 | v0.2 | [ops_report.md](ops_report.md), [그림](img/ops_day16.svg), [에피소드별 결과](demo/day16/), [사진을 보는 도구](../scripts/watch_pictures.py) | R-02–R-06 |
| 없음 | 최종 정리 | Project Closeout | 08 | 팀 전원 | 팀 전원 | 작성 | v0.2 | [final.md](final.md) | R-02–R-06 |
| 없음 | 관제 화면 검토 | Monitoring Design Review | 미정 | 개발 | QA | 작성 | v0.26 | [monitoring.md](monitoring.md), [관제 흐름도](img/monitoring_flow.svg), [웹](img/compare_grip.png)과 [RViz 2](img/compare_rviz.png) 비교, [시간 그래프](img/compare_chart.png), [단계별 표](demo/bin_stages.csv), [사건 여섯 줄](demo/recheck.jsonl), [재촬영](../docker/demo/recheck.mcap), [첫 사진](demo/bin_top.mcap), [RViz 2 설정](demo/bin_top.rviz)과 [화면](img/bin_rviz2.png) | R-06 |
| 없음 | 웹 화면 열어 보기 | Web Pages | 미정 | 개발 | QA | 작성 | v0.9 | [web_pages.md](web_pages.md), [화면 코드](../web/pages/), [소개 Scene](img/intro_scene.png), [평가 화면](img/eval_page.png), [설정 비교](img/settings_page.png), [실행 로그](img/log_page.png), [사진과 3D 자세](img/run_page.png)와 [웹 제어](img/control_page.png) 사진 | R-02–R-06 |
| 없음 | 개발 이력 | Development History | 미정 | 개발 | QA | 작성 | v0.8 | [history.md](history.md) | R-02–R-06 |
| 없음 | 한 페이지 요약 | One-Page Summary | 08 | PM | QA | 작성 | v0.2 | [one_page.md](one_page.md), [위에서 찍은 사진](img/one_page_photo.png), [놓은 뒤](img/one_page_placed.png), [모두 찬 배치](img/one_page_stop.png) | R-02–R-06 |
| 없음 | 외부 검토 가이드 | Reviewer Quick Start | 미정 | 개발 | QA | 작성 | v0.9 | [review.md](review.md) | R-02, R-03, R-05, R-06 |
| 없음 | 수납장 2개와 3개에서 빈 곳 고르기 | Empty Bin Selection | 04 | 시뮬레이션·개발 | QA | 작성 | v0.10 | [multi_bin.md](multi_bin.md), [기본 실험](../scripts/multi_bin.py), [집기 전 재촬영](../scripts/bin_recheck.py), [비교 실험](../scripts/compare_episodes.py), [RViz 2 재생](../docker/README.md#wsl에서-한-에피소드-재생하기) | R-02, R-03, R-05, R-06 |
| 없음 | 조명과 카메라 수에 따른 수납장 선택 | Bin Lighting and Camera Views | 04 | 시뮬레이션·개발 | QA | 작성 | v0.5 | [bin_views.md](bin_views.md), [실험](../scripts/bin_views.py), [조합표](../static/camera_matrix.xlsx)와 [계산하는 코드](../scripts/camera_matrix.py) | R-02, R-03, R-05 |
| 없음 | 휴대폰 한 대와 마커 한 장 | One Phone, One Mark | 미정 | 개발 | QA | 작성 | v0.1 | [one_mark.md](one_mark.md), [인쇄용 마커](../static/desk_mark.pdf), 코드([책상](../scripts/plain_desk.py), [찾기](../src/robo_cleaner/perception/perception.py), [내 사진으로 확인](../scripts/see_desk.py), [그림](../scripts/draw_desk.py)), [명세](spec/perception.md), 테스트([사진](../tests/integration/test_perception.py), [그림자](../tests/unit/test_shadows.py), [에피소드](../tests/integration/test_one_mark.py), [조명](../tests/integration/test_desk_light.py), [내 사진](../tests/integration/test_see_desk.py)), [결과 표](demo/one_mark/) | R-02, R-03, R-05 |
| 없음 | 마커 줄이기와 카메라 자리 | Marker Reduction and Camera Placement | 미정 | 개발 | QA | 작성 | v0.2 | [fewer_marks.md](fewer_marks.md), [모양으로 찾기](../scripts/bin_shapes.py), [실험](../scripts/compare_marks.py), [그림](img/fewer_marks.svg), 사진([난이도 1](img/marks_level1.png), [5](img/marks_level5.png), [지금](img/marks_now.png)), [결과 표](demo/marks/), 테스트([모양](../tests/integration/test_bin_shapes.py), [비교](../tests/integration/test_compare_marks.py)) | R-02, R-03, R-05 |
| 없음 | 단색 상자 한 개 옮기기 | Pick and Place | 04 | 시뮬레이션·개발 | QA | 작성 | v0.2 | [pick_place.md](pick_place.md), [실험](../scripts/pick_place.py) | R-02, R-03, R-05 |
| 없음 | 공중에서 기울이기와 뒤집기 | In-Air Turn | 04 | 시뮬레이션·개발 | QA | 작성 | v0.2 | [air_turn.md](air_turn.md), [실험](../scripts/air_turn.py), [영상](img/air_turn.mp4) | R-02, R-03, R-05 |
| 없음 | 탑 주위 집게 경로 | Tower Clearance | 04 | 시뮬레이션·개발 | QA | 작성 | v0.3 | [tower_paths.md](tower_paths.md), [실험](../scripts/tower_paths.py) | R-02, R-03, R-05 |
| 없음 | 탑의 높이 | Tower Height | 04 | 시뮬레이션·개발 | QA | 작성 | v0.2 | [tower_height.md](tower_height.md), [실험](../scripts/tower_height.py) | R-02, R-03, R-05 |
| 없음 | 두 탑에 다리 놓기 | Tower Bridge | 04 | 시뮬레이션·개발 | QA | 작성 | v0.2 | [tower_bridge.md](tower_bridge.md), [실험](../scripts/tower_bridge.py) | R-02, R-03, R-05 |
| 없음 | 맨 위 상자만 옮기기 | Top Box Transfer | 04 | 시뮬레이션·개발 | QA | 작성 | v0.2 | [top_box.md](top_box.md), [실험](../scripts/top_box.py), [영상](img/top_box.mp4) | R-02, R-03, R-05 |
| 없음 | 손목 회전 | Wrist Turn | 04 | 시뮬레이션·개발 | QA | 작성 | v0.4 | [wrist_place.md](wrist_place.md), [실험](../scripts/wrist_place.py), [영상](img/wrist.mp4) | R-02, R-03, R-05 |
| 없음 | 굴리기와 복원 | Roll and Stack or Return | 04 | 시뮬레이션·개발 | QA | 작성 | v0.5 | [roll_stack.md](roll_stack.md), [실험](../scripts/roll_stack.py), [90° 영상](img/tilt_90.mp4), [180° 영상](img/tilt_180.mp4), [왕복 영상](img/return.mp4) | R-02, R-03, R-05 |
| 없음 | 단색 상자 두 개 쌓기 | Box Stacking | 04 | 시뮬레이션·개발 | QA | 작성 | v0.3 | [stack_boxes.md](stack_boxes.md), [실험](../scripts/stack_boxes.py), [영상](img/stack_boxes.mp4), [마커](../static/stack_markers.pdf) | R-02, R-03, R-05 |
| 없음 | 카메라 센서 설치 가이드 | Camera Installation Guide | 04 | 시뮬레이션·개발 | QA | 작성 | v0.3 | [sensor_installation.md](sensor_installation.md), [현장용 PDF](../static/sensor_installation.pdf) | R-02, R-03, R-05 |
| 없음 | 실물 준비 | Physical Setup | 04 | 시뮬레이션·개발 | QA | 작성 | v0.14 | [setup.md](setup.md), [설치도](img/setup.svg), [AM7T-106MP 배치](img/am7_layout.svg), [수납장용 인쇄본](../static/bin_markers.pdf) | R-05 |

일차별 변경과 확인하지 못한 항목은 [개발 기록](dev_log.md)에 남겼습니다.

작성과 검토 열은 맡을 역할입니다. 검토와 승인이 끝나면 상태를 바꿉니다.

5일차 교안은 그날의 문서에 D 번호를 붙이지 않습니다.

기능 분해서와 개념 설계서의 머리말은 스테이지와 설계 번호(03 Design ①, 03 Design ②)로 시작합니다(5일차 교안 13쪽, 5일차 교안 17쪽).

![기능 분해서 예시](../static/day5-page13.png)
![개념 설계서 예시](../static/day5-page17.png)

## 배포 묶음

릴리스를 넘겨줄 때 함께 주는 것입니다(15일차 교안 6쪽).

| 넘겨줄 것 | 어디에 있나 |
| --- | --- |
| 코드 | [이 저장소](https://github.com/Kwangseok-Won/robo-cleaner). [릴리스 노트](release.md#이번-버전)에 적힌 태그를 받습니다. 태그를 붙이기 전에는 이 버전의 마지막 커밋이고, 지금은 `main`입니다. 운영 절차에는 15일차 이후의 커밋이 필요합니다 |
| 라이선스 | [AGPL-3.0-or-later](../LICENSE)와 [함께 쓸 수 있는 것](licenses.md) |
| 환경 | [패키지 버전](../pyproject.toml)과 [잠근 목록](../uv.lock), [개발 환경 명세](env.md) |
| 설치 안내 | [설치부터 기록 찾기까지](../README.md#처음-한-번) |
| 운영 절차 | [매일 돌리는 순서와 증상별 대응](runbook.md) |
| 알려진 문제 | [릴리스 노트](release.md#알려진-문제), [결함 기록](defects.md) |
| 설계 근거 | [개발 기준](wbs.md#개발-기준)에 적은 문서와 버전 |

아직 없는 것은 만들지 않은 사람의 설치 시험, Windows에서 이 버전을 돌린 결과, PM의 릴리스 승인과 태그입니다.

## 읽는 법

- 상태는 작성 → 검토 → 승인 순서로 바뀝니다(1일차 교안 14쪽).
- 초안은 근거를 더 갖춰야 하는 문서입니다(5일차 교안 8쪽).
  - 이 프로젝트에서는 초안 표시를 첫 버전(v0.1)에만 씁니다.
- 4일차에는 D06, D07, D08의 틀을 잡았습니다(5일차 교안 10쪽).
  - D07은 6·7·10일차, D08은 8·9·10일차, D06은 9·10일차에 개정했습니다.
  - Scene v0의 무작위 배치와 속도 제한은 별도 과제입니다. [수납장 코어](tests.md#실행기와-코어-통합-결과)에서 I-01–I-05를 확인했습니다.
- 5일차 교안 8쪽의 1주차 말 목표는 D02 승인, D01·D03 검토입니다.
  - 이 프로젝트에서는 개정한 문서를 작성으로 표시합니다.
  - 실제로 검토나 승인을 받으면 상태를 바꿉니다.
  - 9일차까지의 문서는 2026-12-22에 모두 직접 읽고 검토로 바꿨습니다. 승인한 문서는 아직 없습니다.
  - 그 뒤 전이표 23행을 더하며 고친 동작 설계, D04, D08은 다시 읽을 때까지 작성으로 둡니다.
  - 10일차에 옮긴 파일의 경로만 고친 문서는 내용이 같으므로 버전과 상태를 그대로 뒀습니다.
  - 10일차에 개발 순서를 바꾸고 카메라 실험을 더하면서 고친 문서는 다시 읽을 때까지 작성으로 둡니다.
- 문서를 고치면 버전을 올립니다(예: v0.1 → v0.2).
  - 상태가 바뀔 때도 버전을 올립니다.
  - 검토를 마친 D06은 9일차 교안 10쪽의 예시처럼 v1.0으로 올렸습니다.
- 모듈의 명세는 버전을 붙이지 않고 [초안과 승인만](spec/README.md#명세-목록) 구분합니다(10일차 교안 18쪽).
- 문서마다 맨 위에 같은 머리말을 붙입니다.
  - 1일차 교안 14쪽의 예: "D03 · 요구사항 명세 · 작성 김PM · 검토 박QA · 상태 검토 · v0.3 · 관련 R-01–R-06 / T-01–T-07"

## Repository

https://github.com/Kwangseok-Won/robo-cleaner

## 교안 이미지

![5일차 교안 10쪽](../static/day5-page10.png)
![5일차 교안 8쪽](../static/day5-page8.png)
![9일차 교안 10쪽](../static/day9-page10.png)
![10일차 교안 18쪽](../static/day10-page18.png)
