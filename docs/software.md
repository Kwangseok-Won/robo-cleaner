# D06 소프트웨어 구조 · 관측에서 판정까지

03 Design ⑦⑨ · D06 갱신 · 10일차 개정 · 개발 작성 · 팀 전원 검토 · 상태 작성 · v1.3 · 관련 R-01–R-07

[시스템 구조](architecture.md) · [전이표](behavior.md#상태-전이-테이블) · [테스트 목록](tests.md) · [코드 명세](spec/README.md) · [개발 기준](wbs.md#개발-기준)

**카메라 영상 → 인식 → 상태 머신 → 이동·그리퍼 → MuJoCo → 관절 상태 → 이동·그리퍼** 순으로 한 동작을 만듭니다.

이동 결과는 상태 머신으로 돌아옵니다. 판정기는 이 흐름 밖에서 블록의 실제 좌표를 받습니다.

아래 모듈과 함수는 색 분류용 Scene v0의 설계입니다. [단색 상자 한 개 옮기기](pick_place.md)에서는 [실험 코드](../scripts/pick_place.py)가 들린 높이와 안착 여부를 직접 확인합니다.

## 모듈과 함수

9일차 교안 8쪽부터 10쪽까지의 정리 노트를 보고 [아키텍처 다이어그램](architecture.md#다이어그램)의 화살표를 함수로 옮겼습니다.

- 원 번호는 [인터페이스 표](architecture.md#인터페이스-표)와 같습니다.
- 한 노드에서 여러 모듈을 쓸 수 있습니다.

무엇을 구현했는지는 [구조 대응표](structure.md)의 "지금" 열에 있습니다. 구현하지 않은 함수의 파일명과 인자는 설계안입니다. 파일마다 [명세](spec/README.md)를 한 장씩 씁니다.

![9일차 교안 10쪽](../static/day9-page10.png "9일차 교안 10쪽")

| 맡은 일 | 파일과 함수 | 입력 → 출력 | 근거 |
| --- | --- | --- | --- |
| 설정 읽기 | [config.py](../src/robo_cleaner/config.py)<br />`load_config(path)` | 설정 파일의 경로 → 표와 키의 이름으로 찾는 숫자. 단위는 표나 키 이름의 끝에 있습니다 | [구조 대응표](structure.md) |
| 로봇과 Scene 합치기 | [sim.py](../src/robo_cleaner/io/sim.py)<br />`load_spec(scene)`<br />`load_model(scene)` | Scene 파일의 경로 → 로봇을 붙인 `MjSpec`과 `MjModel` | [D07 Scene](scene.md#로봇과-scene을-합치기) |
| Scene 초기화와 시간 진행 | `sim.py`<br />`reset(seed, layout)`<br />`advance(stamp, command)` | 시드와 배치(테스트에 따라 카메라의 포즈, 조명, 수납장의 자리, 블록의 크기와 다른 사물도 담음) → 에피소드 시작 시각(s), 초기 관절 상태, ⑧ 초기 표본과 수납장 2개의 실제 위치(m)·회전(단위 쿼터니언)<br />⑤ 현재 시각(s)과 관절 목표각 6개(rad) → ⑥·⑦ 다음 시각과 관절 상태, ⑧ 물리 스텝별 블록 중심(m)과 회전(단위 쿼터니언) | [D07 Scene](scene.md) · [시각](architecture.md#시뮬레이션과-시간) |
| 촬영 | `sim.py`<br />`capture()` | ① 촬영 요청 → 처리 여부와 사유, 성공하면 같은 시각(s)의 컬러 영상과 카메라 정보 | [센서 설계](sensors.md) |
| 인식과 추적 | `perception.py`<br />카메라 보정(함수 이름은 명세에서 정함)<br />`detect(frame, joints, desk_markers)`<br />`track(previous, detections)` | 카메라를 단 뒤 한 번, 카드를 보여 준 ① 사진들, 그때의 ⑦ 관절각(rad)과 팔의 치수 → 책상 마커마다 네 꼭짓점의 월드 좌표(m)<br />① 영상·카메라 정보, 촬영한 시각의 ⑦ 관절각(rad)과 팔의 치수·모양, 책상 마커의 월드 좌표(m) → 카메라의 포즈(위치 m, 단위 쿼터니언), 물건의 색과 중심(m), 긴 변의 방향(rad), 신뢰도(0–1), 팔과 맞닿아 보이는지, 수납장의 색, 바닥 중심(m), 방향(rad)과 신뢰도(0–1). 물건의 크기(m)는 설정 파일에 색별로 적은 값. 마커가 두 장보다 적게 보이면(잠정) 실패<br />이전 목록과 새 관측 → ② 촬영 시각(s)과 추적 이름이 붙은 목록 또는 식별 실패 | [센서 설계](sensors.md) · [카메라 실험](vision.md) · [D08](risk.md) |
| 상태 머신 | `fsm.py`<br />`next_state(state, history, observation, elapsed)` | 현재 상태·시도 이력,<br />① 응답·② 목록·④ 결과·⑧ 정지 알림·⑧ 종료 응답(처리 여부와 사유) 중 도착한 관측,<br />경과 시간(s)과 응답 대기 시간 초과 여부<br />→ 다음 상태, 갱신한 이력, 촬영·작업·복귀·정지·종료 중 필요한 동작과 ⑨ 사건 | [동작 설계](behavior.md) |
| 경로 선택 | `arm.py`<br />`plan(goal, objects, joints)` | ③ 작업 목표와 주변 물건·수납장 목록 또는 복귀 지시, ⑦ 관절 상태 → 관절 경로(rad) 또는 거절 사유<br />작업 목표에는 추적 이름, 목표 위치(m), 턱 방향과 집게 각(rad), 놓을 때의 손끝 위치(m)와 턱 방향(rad)을 담습니다. | [기구 설계](mechanism.md) · [턱 방향](behavior.md#어느-변을-잡을까) |
| 이동과 집기 | `arm.py`<br />`control(path, joints, limits)` | 경로, ⑦ 관절 상태와 속도 한계(rad/s) → ⑤ 시각(s)과 목표각(rad), ④ 남은 거리(m)·도착 여부·집기 상태와 중단 사유 | [구동 검토](drive.md) · [센서 설계](sensors.md) |
| 안전 감시 | `safety.py`<br />`in_workspace(tip)`<br />`watchdog(idle)` | 목표 또는 현재 손끝의 월드 좌표(m) → 영역 안이면 `True`<br />마지막 진행 이후 벽시계 경과 시간(s) → 정지해야 하면 `True` | [D03 R-05](requirements.md) · [D08 S-01, S-03](risk.md) |
| 판정 입력 집계 | `episode_judge.py`<br />`observe(stamp, poses)`<br />`finish(request, targets)` | ⑧ 매 시각(s)의 블록 중심(m)과 회전(단위 쿼터니언), 처음 한 번은 수납장의 위치와 회전도 → 해당 에피소드의 표본과 낙하 이력 갱신<br />에피소드 번호·종료 시각·선택 이력·집기 상태·중단 사유와 목적지 → ⑧ 요청 처리 결과, ⑨ 판정과 측정값 또는 판정 불가 사유 | [판정과 기록](architecture.md#판정과-기록이-듣는-법) |
| Must 판정 | [judge.py](../src/robo_cleaner/logging/judge.py)<br />`judge_episode(targets, placed, dropped, elapsed_s)` | 정리 규칙과 실제 배치, 낙하한 블록 수와 경과 시간(s) → R-01부터 R-03까지 모두 만족하면 `True` | [D03 판정 함수](requirements.md#판정-함수) |
| 기록 | `logger.py`<br />`write_event(event)`<br />`write_result(result)` | ⑨ 에피소드 번호·시각(s)·사건 → JSON 한 줄<br />에피소드 번호와 결과 → `logs/results.csv`에 에피소드마다 한 행 | [D03 R-06](requirements.md#테스트) |

### 모듈 사이의 데이터 흐름

9일차 교안 8쪽의 예시처럼 칸에는 맡은 일과 파일을, 화살표에는 주고받는 값을 표시했습니다. 원 번호는 [D06 인터페이스 표](architecture.md#인터페이스-표)와 같습니다.

- ⑦ 관절 상태는 다음 경로를 고르고 팔을 움직이는 데 씁니다. 인식도 촬영한 시각의 관절각으로 접은 팔이 사진에서 가린 곳을 계산합니다. 이 화살표는 그림에 넣지 않았습니다.
- ⑧ 블록의 실제 위치와 회전은 판정기에만 보냅니다. 상태 머신은 종료 요청을 처리했는지 응답을 받고, ⑨ 판정 결과는 로그에 남습니다.

```mermaid
flowchart TD
    camera["촬영 · sim.py<br/>capture()"]
    vision["인식과 추적 · perception.py<br/>detect() · track()"]
    state["상태 머신 · fsm.py<br/>next_state()"]
    plan["경로 선택 · arm.py<br/>plan()"]
    move["이동과 집기 · arm.py<br/>control()"]
    sim["MuJoCo · sim.py<br/>reset() · advance()"]
    joints["관절 상태<br/>각도 · 각속도 · 토크"]
    safe["안전 감시 · safety.py<br/>in_workspace() · watchdog()"]
    samples["판정 입력 집계 · episode_judge.py<br/>observe() · finish()"]
    must["Must 판정 · judge.py<br/>judge_episode()"]
    log["기록 · logger.py<br/>write_event() · write_result()"]

    camera -->|"① 영상 · 카메라 정보"| vision
    vision -->|"② 물건 목록"| state
    state <-->|"① 촬영 요청 · 응답"| camera
    state -->|"③ 목표 · 주변 물건"| plan
    plan -->|"관절 경로"| move
    move -->|"④ 진행 · 집기 결과"| state
    move -->|"⑤ 관절 목표각"| sim
    sim -->|"⑥ 센서 값"| joints
    joints -->|"⑦"| plan
    joints -->|"⑦"| move
    safe -. "목표 검사" .-> plan
    safe -. "손끝 검사" .-> move
    safe -. "명령 단절" .-> sim
    sim -->|"⑧ 정지 알림"| state
    sim -. "⑧ 실제 위치 · 회전" .-> samples
    state <-->|"⑧ 종료 요청 · 응답"| samples
    samples <-->|"판정 입력 · 충족 여부"| must
    samples -. "⑨ 판정 · 측정값" .-> log
    events["각 모듈"] -. "⑨ 사건" .-> log

    classDef core fill:#ffffff,stroke:#197373,color:#104f50
    classDef engine fill:#183438,stroke:#183438,color:#ffffff
    classDef guard fill:#fff4cf,stroke:#b47812,color:#704200
    classDef result fill:#edf2ff,stroke:#5067a0,color:#253e75
    class camera,vision,state,plan,move,joints,events core
    class sim engine
    class safe guard
    class samples,must,log result
```

### Downloadable SVG

[![촬영한 영상으로 물건을 골라 팔을 움직이고 관절 상태를 다시 받는 흐름. 실제 블록 좌표는 판정 입력 집계로만 전달하며, 판정 결과는 사건 기록과 함께 로그에 남깁니다.](img/software_flow.svg)](img/software_flow.svg)

[SVG 원본 열기](img/software_flow.svg) · [SVG 다운로드](https://github.com/Kwangseok-Won/robo-cleaner/raw/refs/heads/main/docs/img/software_flow.svg?download=1)

## 한 에피소드에서 지킬 약속

- `simulator`만 [Scene](scene.md)의 시뮬레이션 데이터(`MjData`)를 가지고 `mj_step`을 부릅니다.
  - `reset`은 에피소드를 시작할 때만 부릅니다. 재촬영할 때는 빈손으로 대기 자세로 돌아갑니다.

- `advance`는 한 제어 주기(잠정 0.02초)를 물리 스텝(0.005초) 네 번으로 나눕니다.
  - 매 스텝의 ⑧ 표본은 판정기로만 보냅니다.
  - ⑦ 관절 상태에는 시각, 관절각(rad), 각속도(rad/s), 구동기 토크(N·m)가 있습니다.

- `arm`은 경로를 정할 때와 매 제어 주기에 작업 영역을 검사합니다.
  - 이동 도중 정지 요청을 받으면 경로 진행을 멈추고 집게 상태를 유지합니다.
  - `simulator`는 올바른 명령이 오지 않으면 벽시계로 재전송 시점과 중단 시점을 확인합니다.
  - `task`는 [전이표의 중단 조건](behavior.md#상태-전이-테이블)을 일반 전이보다 먼저 봅니다.

- 사진의 시각이 맞지 않거나 책상 마커가 모자라 카메라의 포즈를 구하지 못하면 목록을 보내지 않습니다.
  - 정상 사진에서 물건을 못 찾으면 빈 목록을 보냅니다.
  - 물건을 찾고도 식별하지 못하면 [②의 물건 목록](architecture.md#인터페이스-표)에서 그 물건의 추적 이름만 비웁니다.

- 집기 상태도 쥠, 빈손, 불명을 구분합니다.
  - 집기 판별 문턱과 속도 한계는 [남은 검토 항목](architecture.md#정하지-못한-것)입니다.

- `FINISH`에서 `next_state`는 ⑧의 `success=true`를 받으면 종료 처리를 마칩니다.
  - `success=false`나 응답 대기 시간 초과 시 이력에 재전송 여부를 확인합니다.
  - 같은 종료 요청을 한 번만 재전송하고, 다시 실패하면 ⑨에 처리 오류를 남기고 끝냅니다.
  - [종료 요청 처리](architecture.md#판정과-기록이-듣는-법) 중에는 새 이동이나 물리 스텝을 요구하지 않습니다.

- 모듈은 표에 정한 값만 주고받습니다.
  - 함수 설명(docstring)에 입출력, 단위와 근거를 씁니다. 좌표는 월드 좌표계 기준입니다.

## 누가 검토하나

- 팀에서 함수 이름과 입출력을 정하고, QA가 [단위·전이 테스트](tests.md)를 먼저 씁니다.
- 개발 담당은 함수 이름·인자와 단위가 표와 일치하는지 확인합니다.

9일차에는 빈 함수 틀까지 검토할 수 있습니다. 실제 구현과 테스트 결과는 [개발 계획](wbs.md)에 따라 따로 기록합니다.
