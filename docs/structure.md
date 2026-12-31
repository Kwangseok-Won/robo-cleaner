# 구조 대응표: 책상 정리 로봇팔

04 Development · 10일차 작성 · 16일차 · 개발·QA 작성 · 팀 전원 검토 · 상태 작성 · v0.45 · 관련 R-02–R-06

[시스템 구조 D06](architecture.md) · [모듈과 함수](software.md#모듈과-함수) · [동작 설계](behavior.md) · [테스트 목록 D04](tests.md) · [코드 명세](spec/README.md)

**작업용 모듈과 현재 실행할 수 있는 실험을 층과 파일별로 구분합니다.**

10일차 교안 8쪽의 표준 구조와 11쪽의 순서를 따랐습니다.

"예정"이라고 적은 파일은 [명세를 승인한 뒤에](spec/README.md) 만듭니다.

## ① 블록 → 층 → 폴더

[D06 다이어그램](architecture.md#다이어그램)의 블록을 여섯 층으로 나누고 [모듈 표](software.md#모듈과-함수)의 파일을 넣었습니다. 자리는 `src/robo_cleaner/` 아래입니다.

| 블록 | 층 | 자리 | 함수 | 지금 |
| --- | --- | --- | --- | --- |
| 인식 `perception`<br />(고정 카메라 한 대) | 감지 | [`perception/perception.py`](../src/robo_cleaner/perception/perception.py)와 [`mark.py`](../src/robo_cleaner/perception/mark.py)(마커), [`own_arm.py`](../src/robo_cleaner/perception/own_arm.py)(사진 속의 팔), [`bins.py`](../src/robo_cleaner/perception/bins.py)(수납장), [`box.py`](../src/robo_cleaner/perception/box.py)(상자), [`lens.py`](../src/robo_cleaner/perception/lens.py)(렌즈) | `detect` | 있음. [마커 한 장으로 할 때](one_mark.md)(`--marks one`)만 씀. 기본 방법은 [multi_bin.py](../scripts/multi_bin.py)의 `sense`가 맡음. 멈춰서 찍은 사진을 한 장씩만 보므로 `track`은 없음 |
| 상태 머신 `task` | 판단 | `decision/fsm.py` | `next_state` | 예정 |
| 이동·그리퍼 `arm` | 행동 | `control/arm.py` | `plan`, `control` | 예정 |
| 안전 감시 | 안전 | `safety/safety.py` | `in_workspace`, `watchdog` | 예정 |
| 판정 `episode_judge` | 기록 | `logging/episode_judge.py` | `observe`, `finish` | 예정. 수납장 실험에서는 [동작 판정](../scripts/bin_motion.py)과 [기록 처리](../scripts/bin_record.py)를 사용 |
| 공통 로거 `logger` | 기록 | [`logging/logger.py`](../src/robo_cleaner/logging/logger.py) | `write_event`, `write_result` | 있음. [승인 명세](spec/logger.md) · [U-09](../tests/unit/test_logger.py) |
| 시뮬레이터 `simulator`<br />(카메라와 관절 센서 포함) | 연결 | [`io/sim.py`](../src/robo_cleaner/io/sim.py) | `load_spec`, `load_model`<br />`reset`, `advance`, `capture` | 있음<br />예정 |

안전 감시는 다이어그램에 따로 그리지 않았습니다. [D06](architecture.md#코어가-주고받을-값)에서 `arm`과 `simulator`가 함께 쓰는 함수로 정했습니다.

## ② 다른 설계 문서 → 저장소 자리

| 설계 문서의 것 | 자리 | 지금 |
| --- | --- | --- |
| [기구](mechanism.md): SO-101<br />(위팔 116mm, 아래팔 135mm) | [`models/robotstudio_so101/`](../models/README.md) | 있음. 라이선스와 함께 둠 |
| [공중 회전](air_turn.md) · [집게 경로](tower_paths.md) | [air_turn.py](../scripts/air_turn.py), [tower_paths.py](../scripts/tower_paths.py) | 있음. 두 층에서 뒤집기와 빈 집게의 간격 검사 |
| [높이](tower_height.md) · [다리 놓기](tower_bridge.md) | [tower_height.py](../scripts/tower_height.py), [tower_bridge.py](../scripts/tower_bridge.py) | 있음. 한 개 또는 두 개의 탑 위에 마지막 상자 놓기 |
| [맨 위 상자만 옮기기](top_box.md) | [scripts/top_box.py](../scripts/top_box.py)와 [scenes/top_box.xml](../scenes/top_box.xml) | 있음. 제자리, 탑 옆 상판, 수납장에 놓기 |
| [손목 회전](wrist_place.md) | [scripts/wrist_place.py](../scripts/wrist_place.py)와 기존 수납장·쌓기 Scene | 있음. 집기와 운반 사이에 손목을 돌림 |
| [굴려 쌓기](roll_stack.md) | [scripts/roll_stack.py](../scripts/roll_stack.py)와 [scenes/roll_stack.xml](../scenes/roll_stack.xml) | 있음. 옆면과 밑면에 마커를 더 붙임 |
| [상자 두 개 쌓기](stack_boxes.md) | [scripts/stack_boxes.py](../scripts/stack_boxes.py)와 [scenes/stack_boxes.xml](../scenes/stack_boxes.xml) | 있음. 아래 상자도 움직일 수 있음 |
| [조명과 카메라 수](bin_views.md) | [bin_views.py](../scripts/bin_views.py), [조명](../tests/integration/test_bin_lighting.py), [시점](../tests/integration/test_bin_views.py), [조합표 계산](../scripts/camera_matrix.py)과 [쓰기](../scripts/camera_workbook.py), [조합표의 낱말](../static/camera_matrix.toml), [조합표 테스트](../tests/integration/test_camera_matrix.py) | 있음. 상부 사진으로 빈 수납장을 찾고 보조 시점으로 높이를 확인함 |
| [카메라 센서 설치 가이드](sensor_installation.md) | [print_installation.py](../scripts/print_installation.py), [있는 파일을 바꾸지 않는 저장](../scripts/new_file.py), [테스트](../tests/integration/test_installation_guide.py) | 있음. 가이드를 A4 다섯 쪽의 [현장용 PDF](../static/sensor_installation.pdf)로 인쇄함 |
| [마커 줄이기와 카메라 자리](fewer_marks.md) | [모양으로 찾기](../scripts/bin_shapes.py), [비교 실험](../scripts/compare_marks.py), [그림](../scripts/draw_marks.py), [결과](demo/marks/), 테스트([모양](../tests/integration/test_bin_shapes.py), [비교](../tests/integration/test_compare_marks.py)) | 실험. 릴리스한 실행기에서 Scene을 조립하는 함수와 사진을 읽는 함수만 실행 중에 바꿔, 난이도, 마커 구성, 카메라 수와 자리, 책상 색을 비교함. 로봇은 쓰지 않음 |
| [빈 수납장 선택](multi_bin.md) | [multi_bin.py](../scripts/multi_bin.py), [bin_motion.py](../scripts/bin_motion.py), [수납장·탑 Scene](scene.md#실험별-배치) | 있음. 테두리 번호와 바닥 격자를 읽어 목적지를 정함 |
| [제어 방식](control.md) | [check_control.py](../scripts/check_control.py), [테스트](../tests/integration/test_control.py) | 있음. 관절마다의 PD 식을 모델에서 읽고, 손끝이 목표에서 뒤처진 거리를 단계마다 잼. 제어와 판정은 바꾸지 않음 |
| [수납장 판정과 기록](tests.md#i-04와-t-07-판정-및-기록-검증) | [bin_record.py](../scripts/bin_record.py), [compare_episodes.py](../scripts/compare_episodes.py) | 있음. 동작 단계와 정지 사유를 기록하고 종료 요청 재전송, 판정 결과의 누락·중복을 확인 |
| [두 에피소드의 운반 비교](monitoring.md#두-에피소드의-운반-비교하기) | [브라우저 화면](../web/compare/index.html), [로컬 서버](../scripts/serve_compare.py), [브라우저 테스트](../web/compare/tests/), [RViz 2 재생 파일 생성기](../docker/compare_bag.py) | 있음. 같은 기록을 MuJoCo WebAssembly와 RViz 2에서 재생하고, 웹에서는 상자 높이와 턱 접촉 수를 [시간 그래프](../web/compare/chart.js)로도 표시 |
| [한 에피소드를 파일 하나로](monitoring.md#한-에피소드를-파일-하나로-만들기) | [draw_episode.py](../scripts/draw_episode.py), [테스트](../tests/integration/test_draw_episode.py) | 있음. `--record`로 저장한 자세를 3D 화면과 시간 막대가 든 HTML 파일로 만듦. 이 스크립트만 uv가 만드는 환경을 따로 씀 |
| [소개 Scene](web_pages.md#소개-scene) | [화면](../web/pages/src/intro/), [Scene 기록](../scripts/record_intro.py), [브라우저 테스트](../web/pages/tests/intro.spec.mjs) | 있음. 수납장을 채우거나 비우고 로봇에게 맡겨 고르는 규칙을 봄. 팔은 MuJoCo의 관절 각도를 재생하고 상자는 Rapier로 움직이므로 실험 결과로 쓰지 않음 |
| [평가 화면](web_pages.md#평가-화면) | [화면](../web/pages/src/eval/), [배치 기록](../scripts/record_layouts.py), [브라우저 테스트](../web/pages/tests/eval.spec.mjs) | 있음. 저장한 30회 평가 40개를 배치마다 보고 그때의 설정 파일을 읽음. 새로 실행하거나 판정하지 않음 |
| [설정 비교](web_pages.md#설정-비교) | [화면](../web/pages/src/compare/), [브라우저 테스트](../web/pages/tests/settings.spec.mjs) | 있음. PC 전용. 평가를 돌린 설정과 지금의 설정 가운데 두 개를 나란히 읽음. 고치지 않음 |
| [웹 제어](web_pages.md#웹-제어) | [로봇을 움직이는 프로그램](../scripts/web_control.py), [로봇이 아는 책상](../scripts/known_desk.py), [화면](../web/pages/src/control/), [로봇의 테스트](../tests/integration/test_web_control.py), [브라우저 테스트](../web/pages/tests/control.spec.mjs) | 있음. 개발 서버에서만 엶. 화면은 명령을 보내기만 하고 로봇 쪽에서 검사함. 관절을 하나씩 돌릴 때 물건의 자리는 사진과 로봇이 한 일로만 앎. v0.9.1의 실행기를 그대로 부름 |
| [실행 로그](web_pages.md#실행-로그) | [화면](../web/pages/src/log/), [이어 보는 코드](../web/pages/plugins.js), [브라우저 테스트](../web/pages/tests/log.spec.mjs), [사진과 자세의 테스트](../web/pages/tests/run.spec.mjs), [로봇을 돌려 대조하는 테스트](../tests/integration/test_live_log.py) | 있음. 저장한 사건 기록 다섯 개를 읽음. 개발 서버에서는 `logs/events.jsonl`을 실행하는 동안 이어서 보고, `results/runs`의 사진과 자세를 함께 봄. 입력은 받지 않음 |
| [ROS 2 판정 서비스](architecture.md#판정-서비스-실험) | [JudgeEpisode.srv](../ros2/robo_cleaner_interfaces/srv/JudgeEpisode.srv), [MuJoCo 실행](../scripts/judge_trial.py), [서비스와 결과 토픽](../docker/judge_episode.py), [검사](../docker/check_judge.py), [ROS 2 없이 하는 테스트](../tests/integration/test_judge_service.py) | 종료 요청·응답, 결과 발행·구독과 공통 기록을 연결한 부분 실험 |
| [집기 전 재촬영](tests.md#집기-전-재촬영과-재판단) | [bin_recheck.py](../scripts/bin_recheck.py) | 있음. 8번 선택, 7번 우회, 집기 전 정지를 공통 로거로 기록함. [RViz 2](../docker/README.md#재촬영과-집기-전-정지)에서 사진과 전이를 함께 재생 |
| [단색 상자 한 개 옮기기](pick_place.md) | [scripts/pick_place.py](../scripts/pick_place.py)와 [scenes/pick_place.xml](../scenes/pick_place.xml) | 있음. 한 상자와 한 수납장을 마커로 찾아 운반 |
| 4일차 [Scene v0](scene.md) | [`scenes/desk_v0.xml`](../scenes/desk_v0.xml) | 있음. 로봇은 없음 |
| [공통 탁자와 바닥](scene.md#공통-탁자) | [scenes/table.xml](../scenes/table.xml) | 있음. [실험 코드](../scripts/pick_poc.py)가 모델에서 상판 경계와 윗면 높이를 구함 |
| 숫자: 회전축 위치와 반경 제한, 제어 주기, 상태별 시간, 촬영 크기, 배치 범위, 블록과 수납장의 크기, 인식용 책상 윗면의 월드 좌표 z, 마커 카드의 크기, 시작 자세의 관절각, 판정 기준 | [`config/robo_cleaner.toml`](../config/robo_cleaner.toml) | 있음 |
| 숫자를 읽는 코드 | [`src/robo_cleaner/config.py`](../src/robo_cleaner/config.py) | 있음 |
| 공통 실행기 | [`src/run.py`](../src/run.py) → [`robo_cleaner/run.py`](../src/robo_cleaner/run.py) | [시드로 수납 실행](integration.md#시드로-한-에피소드-실행하기) · [통합 결과](tests.md#실행기와-코어-통합-결과) |
| [30회 평가](eval.md) | [eval30.py](../scripts/eval30.py), [bin_layout.py](../scripts/bin_layout.py), [bin_errors.py](../scripts/bin_errors.py), [draw_eval.py](../scripts/draw_eval.py), [12일차 결과](demo/day12/), [13일차 결과](demo/day13/), [14일차 결과](demo/day14/) | 있음. 시드로 배치를 정해 실행기를 30번 실행하고 요구사항마다 셈. 배치와 오차를 정하는 코드는 테스트에만 쓰고 제어에 넘기지 않음 |
| [외란에 강한 제어](robust_control.md) | [steady_arm.py](../scripts/steady_arm.py), [learned_arm.py](../scripts/learned_arm.py)와 [가중치](../models/correction/README.md), [pick_batch.py](../scripts/pick_batch.py), [learn_correction.py](../scripts/learn_correction.py), [compare_controls.py](../scripts/compare_controls.py), 학습 곡선을 그리는 [draw_learning.py](../scripts/draw_learning.py), [결과](demo/robust/) | 있음. v0.9.1 대신 고를 수 있는 보정 두 가지와 배우는 코드, 같은 배치에서 견주는 코드. `--control`을 붙일 때만 쓰고 v0.9.1은 그대로 둠 |
| 11일차 한 에피소드 | [기존 비교 실험](../scripts/compare_episodes.py), [영상과 기록](demo/day11/) | 고정 배치에서 첫 번째 안착을 추출. [동일 조건으로 다시 실행](integration.md#한-에피소드의-영상과-기록) |
| [모듈 표](software.md#모듈과-함수)의 파일 하나 | `docs/spec/<모듈>.md` | [명세 목록](spec/README.md#명세-목록)에 있음 |
| [인터페이스 표](architecture.md#인터페이스-표)의 데이터와 단위 | 그 명세의 "함수" 칸 | 위와 같음 |
| 단위 테스트 U | `tests/unit/` | [일부 있음](tests.md#단위-테스트). [공통 로거 테스트](../tests/unit/test_logger.py)는 코드보다 먼저 에이전트가 작성 |
| 이전 판정 테스트 호환 | [tests/legacy/judge.py](../tests/legacy/judge.py) | [기존 단위 테스트](../tests/unit/test_judge.py) 전용. 실행 패키지와 현재 판정 흐름에서 제외 |
| 전이 테스트 S | `tests/fsm/` | 비어 있음. QA가 코드보다 먼저 씀 |
| 통합 테스트 | `tests/integration/` | [수납장에 넣기](../tests/integration/test_pick_place.py), [빈 수납장 선택](../tests/integration/test_multi_bin.py), [상자 두 개 쌓기](../tests/integration/test_stack_boxes.py), [손목 회전](../tests/integration/test_wrist_place.py), [굴리기와 복원](../tests/integration/test_roll_stack.py), [맨 위 상자](../tests/integration/test_top_box.py), [탑 실험](tests.md#탑-실험) 있음. [I-04와 T-07](../tests/integration/test_bin_judgement.py)은 수납장 실험에서 코어로 확인.<br />[Scene 검사](../tests/integration/test_check_scene.py), [조명 비교](../tests/integration/test_compare_lights.py), [카메라 확인](../tests/integration/test_check_camera.py) 도구가 잘못된 결과를 통과시키지 않는지도 봄 |
| 시스템 테스트 T와 조건 테스트 C | `tests/system/` | 비어 있음. T-07은 11일차에 [통합 테스트](../tests/integration/test_bin_judgement.py)와 [두 에피소드 실행](../scripts/compare_episodes.py)으로 먼저 확인 |
| [7일 운영과 고장 찾기](ops_report.md) | [watch_pictures.py](../scripts/watch_pictures.py), [draw_ops.py](../scripts/draw_ops.py), [16일차 결과](demo/day16/) | 있음. 에피소드마다 남은 사진에서 흐려진 칸을 찾고, 결과와 함께 그림으로 그림. 제어와 판정에는 쓰지 않음 |
| 파일 검사 | [검사 설정](../.pre-commit-config.yaml), [check_files.py](../scripts/check_files.py), [테스트](../tests/test_check_files.py) | 있음. 모든 PR에서 파일의 이름, JSON, 충돌 표시, 줄 끝의 공백과 개인 키를 봄. `logs/`와 `results/`의 파일을 올리면 막음 |
| 설치 안내와 운영 절차 | [README](../README.md#처음-한-번), [`docs/runbook.md`](runbook.md), [테스트](../tests/test_readme.py) | 있음. 실행하면 어디에 무엇이 남는지와, 멈춘 까닭(`reason`)마다 먼저 볼 파일과 할 일을 적음 |
| 문서마다의 설명 | [`docs/README.md`](README.md), [테스트](../tests/test_readme.py) | 있음. 문서를 더하거나 지우면 이 표도 고쳐야 테스트가 통과함 |
| 개발 기록 | [`docs/dev_log.md`](dev_log.md) | 있음 |
| 실행할 때 생기는 기록 | `logs/events.jsonl`, `logs/results.csv`, `results/` | 폴더까지 Git에서 제외(교안 8쪽). 없으면 실행할 때 생기고, 근거로 남길 것만 `docs/demo/`에 복사함. 사건은 한 줄씩, 판정기가 확정한 결과는 에피소드마다 한 행씩 저장 |

- 단색 상자의 치수와 질량, 마커 크기와 책상 마커의 좌표는 [설정 파일](../config/robo_cleaner.toml)의 `[pick_place]`에서 읽습니다. 쌓을 때의 높이와 정렬 허용 오차는 `[stack_boxes]`, 손목을 돌릴 때의 보정값은 `[wrist_place]`, 굴릴 때의 집게 위치와 동작 시간은 `[roll_stack]`에서 읽습니다.
- `[bin_views]`의 촬영 위치와 조준점은 가상 사진을 만드는 데만 씁니다. 사진 판독에는 렌즈별 화각과 상판 마커, 높이 허용 오차를 씁니다.
- 빈 수납장을 찾을 때 쓰는 테두리 판의 크기와 바닥 격자, 밝기 기준은 `[multi_bin]`에서 읽습니다. 탑에서 수납장으로 옮길 때의 위치 보정값과 집게를 기울이는 한도도 여기에 있습니다. 수납장 좌표는 실험 배치에만 씁니다.
- 사진이 흐려졌는지 볼 때의 칸 크기와 알림 기준은 `[picture_watch]`에서 읽습니다.
- 함께 넣는 외란의 크기는 `[evaluation.together]`, 고전 보정의 값은 `[steady_arm]`, 신경망이 움직일 수 있는 한도와 입력의 눈금은 `[learned_arm]`, 배우는 조건은 `[learning]`에서 읽습니다. `[steady_arm]`이나 `[learned_arm]`을 바꾸면 예전 값으로 배운 [가중치](../models/correction/README.md)를 거절합니다.
- 탑 실험은 `[air_turn]`, `[tower_paths]`, `[tower_height]`, `[tower_bridge]`에서 각각 회전 목표, 경로, 층별 자세, 두 탑 배치를 읽습니다.
- 맨 위 상자를 집을 때의 접근 거리와 들어 올릴 손끝 높이, 위치 보정값은 `[top_box]`에서 읽습니다.
- Scene v0의 촬영 크기는 640×480픽셀로 두었습니다(잠정). 6일차 실험에만 쓴 값과 [아직 정하지 못한 값](architecture.md#정하지-못한-것)은 설정 파일에 넣지 않았습니다.

## 층 규칙

10일차 교안 7쪽의 규칙을 이 프로젝트에 맞춰 적었습니다.

- 층을 건너뛰지 않습니다. 감지는 행동을 부르지 않고 판단만 행동을 부릅니다.
  - [D06](architecture.md#다이어그램)에는 예외가 셋 있습니다. 판단은 `io/sim.py`에 촬영을 직접 요청하고(①), 명령이 끊겨 멈췄다는 알림도 `io/sim.py`에서 직접 받습니다(⑧). 행동은 관절 상태를 `io/sim.py`에서 바로 받습니다(⑦).
- `src/`에서 `mujoco`는 `io/`에서만 가져옵니다. 사진도 `io/sim.py`의 `capture()`가 찍어 감지에 넘깁니다.
  - `git grep -nw mujoco -- src`에 `io/`의 파일만 나와야 합니다.
- 블록과 수납장의 실제 좌표(⑧)는 기록 층의 판정기에만 보냅니다. 감지·판단·행동은 이 좌표도, Scene 파일에 적힌 블록·수납장·카메라의 위치도 읽지 않습니다.
- 실물 로봇으로 옮길 때는 `io/`만 바꾸는 것이 설계의 목표입니다. 그래서 `io/`는 판정용 ⑧을 빼면 영상, 관절 상태, 시각, 정지 알림처럼 실물에서도 얻을 수 있는 값만 넘깁니다.
- `config.py`는 층이 아닙니다. 모든 층이 여기서 숫자를 읽습니다.

층 이름 `logging`과 `io`는 파이썬 표준 모듈과 같습니다.

- `uv run --locked robo-cleaner`로 실행하면 서로 섞이지 않습니다.
- `python src/robo_cleaner/run.py`처럼 파일을 직접 실행하면 이 폴더가 표준 `logging`을 가립니다.
  - 파일을 지정할 때에는 `uv run --locked python src/run.py --seed 0`을 씁니다.

## 처음 볼 때 읽는 순서

코드부터 읽지 않고 바깥에서 안으로 들어갑니다(10일차 교안 29쪽). 목표가 어떻게 바뀌어 왔는지는 [개발 이력](history.md)에 있습니다.

1. [문서 안내](README.md#동작-실험)에 있는 순서대로 [수납장에 넣기](pick_place.md), [빈 수납장 선택](multi_bin.md), [손목 회전](wrist_place.md), [상자 두 개 쌓기](stack_boxes.md), [굴려 쌓기](roll_stack.md), [맨 위 상자만 옮기기](top_box.md)를 차례로 봅니다. 아래는 기존 모듈 설계를 읽는 순서입니다.
2. 이 문서에서 인식, 이동, 판정 같은 모듈이 어느 층과 폴더에 있는지 봅니다.
3. [`pyproject.toml`](../pyproject.toml)과 [`config/`](../config/robo_cleaner.toml)에서 의존성, 실행 명령의 이름, 바꿀 수 있는 숫자를 봅니다.
4. [실행기](../src/robo_cleaner/run.py)가 [수납장 실험](../scripts/multi_bin.py)의 `run`을 부릅니다. [촬영](../scripts/bin_capture.py), [계획·이동](../scripts/bin_motion.py), [정지 감시](../scripts/bin_guard.py), [판정·기록](../scripts/bin_record.py) 순으로 읽습니다.
5. [전이표](behavior.md#상태-전이-테이블)와 [명세](spec/README.md#명세-목록)에서 무엇을 판단하는지 봅니다.
6. 층 폴더를 하나씩 읽습니다.
7. [`tests/`](tests.md)에서 기대하는 동작의 예를 봅니다.

## 이럴 때 어디를 보나

먼저 어느 층의 일인지 정하면 폴더가 정해집니다(10일차 교안 28쪽). 아직 없는 파일은 ①의 "지금" 열에 예정으로 적혀 있습니다.

| 이럴 때 | 층 | 볼 곳 |
| --- | --- | --- |
| 집기 전에 멈춥니다 | 감지, 판단 | 재촬영은 `results/recheck/latest.json`의 `observations`에서 촬영별 번호와 정지 사유를 봅니다. 작업용 노드의 정지는 [전이표](behavior.md#상태-전이-테이블) 14–21행에서 확인합니다. |
| 상자나 빈자리를 잘못 찾습니다 | 감지 | [multi_bin.py](../scripts/multi_bin.py)의 `sense` → 설정의 `[pick_place]`, `[multi_bin]` → [카메라 실험](vision.md) |
| 어디서 멈췄고 어느 코드가 그렇게 판단했는지 찾습니다 | 기록 | [실행 로그](web_pages.md#실행-로그)에서 에피소드를 고릅니다. **문제가 난 곳**에 시각, 단계와 코드의 줄 번호가 나옵니다 |
| 상태의 순서가 이상합니다 | 판단, 기록 | [실행 로그](web_pages.md#실행하는-동안-보기)나 `logs/events.jsonl`에서 같은 `episode_id`의 사건 순번 `seq`를 확인합니다. [재촬영 기록](integration.md#한-에피소드에서-사진-세-장으로-재판단하기)의 `observations[].seq`는 촬영 순번 `capture_seq`와, `observations[].target`은 목적지 `bin_id`와 대조합니다. |
| 엉뚱하게 움직입니다 | 행동 | [제어 방식의 표](control.md#무엇이-얼마나-자주-도나)에서 경로 계산, 목표, 서보 가운데 어디인지 고르고 그 줄의 코드를 봅니다. 단계마다 손끝이 목표에서 벗어난 거리는 [check_control.py](../scripts/check_control.py)로 잽니다. 대기 자세와 준비 자세는 설정의 `posture_rad`에서 읽습니다. `control/arm.py`는 예정이고, 설정의 `[control]`은 아직 아무 코드도 읽지 않습니다. |
| 어떤 방식으로 제어하는지 알고 싶습니다 | 행동 | [제어 방식](control.md). PID, MPC, VLM 가운데 무엇을 쓰고 무엇을 쓰지 않는지와 그 까닭 |
| 수납 결과가 예상과 다릅니다 | 기록 | [수납 기준](requirements.md#빈-수납장-선택)과 [동작 판정](../scripts/bin_motion.py)을 봅니다. 같은 ID의 `logs/events.jsonl` 마지막 사건과 `logs/results.csv`의 행이 다르면 [종료 요청 처리](../scripts/bin_record.py)를 확인합니다. |
| 속도, 거리, 시간을 바꾸고 싶습니다 | | [`config/robo_cleaner.toml`](../config/robo_cleaner.toml)과 그 줄에 적힌 문서.<br />코드는 고치지 않습니다 |
| 로봇의 치수나 관절이 다릅니다 | | [`models/robotstudio_so101/so101.xml`](../models/robotstudio_so101/so101.xml) |
| 탁자 크기를 바꾸고 싶습니다 | | [table.xml](../scenes/table.xml)의 중심과 반크기를 [계산식](scene.md#공통-탁자)에 맞춥니다. |
| Scene v0의 블록, 카메라를 바꾸고 싶습니다 | | [`scenes/desk_v0.xml`](../scenes/desk_v0.xml)과 [Scene 구성표](scene.md).<br />블록이나 수납장의 크기를 바꾸면 설정 파일도 함께 고칩니다 |
| 실물 로봇으로 옮깁니다 | 연결, 행동 | 설계로는 `io/`만 바꿉니다. 지금의 실험 코드는 [실물 팔에서 달라지는 것](control.md#실물-팔에서는-무엇이-달라지나)부터 봅니다. |
| 어디서 시작되는지 찾습니다 | | [`pyproject.toml`](../pyproject.toml)의 `[project.scripts]` → `run.py`의 `cli()` → `main(seed)` |
| 함수가 할 일과 맞는 기준을 찾습니다 | | `docs/spec/<모듈>.md`와 `tests/` |

- 숫자나 함수가 어디서 쓰이는지는 저장소 전체에서 찾습니다. 예를 들어 `git grep -n confidence_min`을 실행하거나 VS Code에서 `Ctrl+Shift+F`를 누릅니다.
- 함수가 만들어진 곳은 VS Code에서 `F12`로, 누가 언제 왜 바꿨는지는 `git log --follow -p <파일>`과 `git blame <파일>`로 봅니다.
- 에이전트에게 물은 답은 검색으로 확인합니다.

## 저장소의 폴더

1일차 교안 15쪽의 폴더에서 시작해 10일차 교안 8쪽의 표준 구조로 넓혔습니다.

![1일차 교안 15쪽](../static/day1-page15.png)

| 폴더 | 내용 |
| --- | --- |
| [src/robo_cleaner/](../src/robo_cleaner/) | 감지·판단·행동·안전·기록·연결 여섯 층 |
| [config/](../config/) · [models/](../models/) · [scenes/](../scenes/) | 설정 숫자, 로봇 모델, 로봇이 없는 Scene XML |
| [scripts/](../scripts/) | 실험, 평가와 동기화 도구 |
| [tests/](../tests/) | 단위·전이·통합·시스템 테스트와 문서를 대조하는 테스트 |
| [web/](../web/) | 브라우저 화면과 그 테스트 |
| [docker/](../docker/) · [ros2/](../ros2/) | ROS 2가 든 이미지와 메시지 정의 |
| [docs/](README.md) | 설계 문서, 명세, 그림과 실행 기록. 문서마다의 설명은 [문서 안내](README.md)에 있습니다 |
| [static/](../static/) | 교안에서 참고한 그림과 인쇄할 PDF |
| [tools/](../tools/) | 커밋 메시지와 PR 대화를 확인하는 도구 |
| `logs/` · `results/` | 실행할 때 생기는 기록. git에는 올리지 않으므로 [처음 실행한 뒤](../README.md#기록은-어디에-남나)에 보입니다 |

4일차부터 내려받아 쓰던 로봇 모델은 10일차 교안 10쪽에 따라 [`models/`](../models/README.md)에 뒀습니다. [로드맵](roadmap.md)은 교안이 요구하지 않는 문서입니다. 단계 번호는 [팀 차터](charter.md#범위)의 묶음 번호와 같습니다.

## 교안과 다르게 둔 것

| 교안 | 이 저장소 | 이유 |
| --- | --- | --- |
| 로봇을 붙일 자리를 코드에서 만듦(10쪽) | Scene 파일의 `arm_mount`에 붙임 | 교안의 코드대로 하면 모든 관절의 값을 담은 배열 `qpos`에서 팔의 관절이 블록보다 뒤에 옵니다 |
| 물건의 자리와 센서의 위치를 Scene 파일과 모델에서 읽음(28쪽, 31쪽) | 사진에서 구함 | 실물에는 그런 파일이 없습니다 |
| 로봇의 이름 앞에 `r_`를 붙임(10쪽) | 붙이지 않음 | 문서와 실험이 모두 모델에 적힌 관절 이름을 씁니다 |
| 자동 빌드와 정적 분석은 강의로만 봄(5쪽, 33쪽) | Docker 검사와 ruff를 씀 | 10일차 전부터 쓰던 것이라 그대로 뒀습니다 |

- 동기화 도구의 테스트는 로봇의 테스트가 아니어서 `tests/` 바로 아래에 뒀습니다.
- `docker/`, `static/`은 교안의 구조에 없지만 그대로 뒀습니다.
- Scene v0의 `scripts/` 실험은 그때의 조건을 코드에 적어 둡니다. 설정 파일을 바꿔도 문서에 적은 결과를 다시 확인할 수 있게 하려는 것입니다. 단, 시작 자세는 `[posture_rad]`, 회전축과 반경은 `[safety]`, 상판은 `table.xml`에서 읽습니다. 이 값을 바꾸면 실험을 다시 하고 문서의 결과도 고칩니다.

## 아직 정하지 않은 것

- 안전 감시 모듈은 초기화할 때 상판 경계와 윗면 높이를 받아 손끝 좌표를 검사할 계획입니다. `io/sim.py`가 모델에서 이 값을 읽어 넘기는 방법은 명세에서 정합니다.
- `arm`은 경로를 계산할 때, `perception`은 보정할 때와 팔이 가린 곳을 계산할 때 팔의 치수와 모양을 씁니다. 둘 다 [모델에서 읽기로](architecture.md#시뮬레이션과-시간) 했습니다. `mujoco`를 `io/`에서만 쓰려면 `io/sim.py`가 이 값을 읽어 넘겨야 합니다. 세 모듈의 명세에서 정합니다.
- 카메라 보정은 에피소드와 따로 한 번 실행합니다. 팔을 16가지 자세로 움직이고 사진과 함께 관절각을 읽어야 하므로 감지 층 혼자서는 할 수 없습니다. 실행하는 명령, 팔을 움직이는 방법, 책상 마커의 좌표를 저장할 파일은 `perception.py`, `arm.py`, `sim.py`의 명세에서 함께 정합니다.
- 전체 작업용 ROS 2 노드를 둘 폴더는 [W07](wbs.md#무엇이-끝나면-다음-작업을-시작하나)에서 정합니다. 교안 9쪽은 실물 로봇 저장소가 여러 프로그램을 함께 띄우는 launch 파일을 `launch/`에, 모터와 센서의 드라이버를 `hardware/`에 둔다고 적습니다.
- 교안은 `results/`에 무엇을 둘지 적지 않았습니다. 지금은 [실물 카메라로 찍은 사진](camera.md#어떻게-확인하나), 재촬영 기록(`results/recheck/`), 두 에피소드의 사진·자세 표본과 재생 모델(`results/compare/`)을 둡니다. 실제 좌표를 담은 자세 표본은 사후 재생에만 씁니다. [공통 로거](spec/logger.md)는 실행 위치의 `logs/`에 기록합니다. 집기 전 정지는 사건만, 판정이 끝난 운반은 사건과 결과 한 행을 남깁니다.
