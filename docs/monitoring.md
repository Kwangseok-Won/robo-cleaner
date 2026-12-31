# 관제 화면에서 에피소드 따라가기

11일차 준비 · 개발 작성 · QA 검토 · 상태 작성 · v0.26 · 관련 D04–D06, R-06 / T-07

[외부 검토](review.md) · [소개 Scene](web_pages.md) · [안착 성공과 운반 실패 비교](#두-에피소드의-운반-비교하기) · [한 에피소드를 파일로](#한-에피소드를-파일-하나로-만들기) · [MuJoCo WASM](#브라우저에서-자세-대조하기) · [RViz 2 재생](#rviz-2에서-한-에피소드-재생하기) · [DevTools](#화면을-되감을-때) · [개발 도구와 배포](#개발-도구와-배포) · [도구 검토](#관제에-쓸-도구를-더-검토한-결과)

**왜 8번 대신 7번을 골랐고, 그 뒤에는 왜 집지 않았나?** [같은 에피소드의 사진 세 장](integration.md#한-에피소드에서-사진-세-장으로-재판단하기)을 차례로 엽니다. 8번 바닥의 격자가 먼저 사라지고, 그 뒤에 테두리 마커도 사라집니다. 최종 화면에는 이전 선택을 지우고 정지 사유를 표시합니다.

## 지금 볼 수 있는 기록과 앞으로 연결할 경로

| 시점 | 자료가 가는 곳 | 확인할 수 있는 범위 |
| --- | --- | --- |
| 현재 · 직접 실행 | [수납장 실험](../scripts/multi_bin.py) → 공통 로거와 에피소드별 사진(`--out`) | [안착과 집기 전 정지](review.md#남은-공간에-따라-안착과-정지-확인하기)의 판단 근거와 수행 단계를 확인합니다. [데모 영상](integration.md#시연-순서)은 별도 녹화입니다. |
| 현재 · 방금 돌린 에피소드 | [공통 실행기](integration.md#시드로-한-에피소드-실행하기) → 공통 로거와 `results/runs/` → [실행 로그](web_pages.md#실행-로그) | 사건과 멈춘 까닭을 읽고, 실행 중인 에피소드도 따라갑니다. 끝난 에피소드는 [사진과 3D 자세](web_pages.md#사진과-3d-자세-함께-보기)도 봅니다. 자세는 `--record`를 붙여 돌렸을 때만 남습니다. 수납장이 모두 차서 집기 전에 멈추면 움직인 것이 없으므로 `--record`를 붙여도 남지 않습니다. |
| 현재 · 웹에서 움직이기 | [웹 제어](web_pages.md#웹-제어) ↔ [로봇을 움직이는 프로그램](../scripts/web_control.py) ↔ MuJoCo | 에피소드를 시작하고, 잠깐 멈추고, 멈춥니다. 관절을 하나씩 조금 돌립니다. 이 PC의 브라우저에서만 엽니다. |
| 현재 · 재촬영과 재생 | [실험이 저장한 사진 3장](../scripts/bin_recheck.py)과 [공통 로거](../src/robo_cleaner/logging/logger.py)의 사건 6건 → [RViz 2 재생](#rviz-2에서-한-에피소드-재생하기) | 촬영별로 8번 선택, 7번 우회, 선택 취소와 정지 사유를 대조합니다. |
| 현재 · 안착과 운반 실패 | [동작 판정](../scripts/bin_motion.py) → 공통 로거 → `logs/results.csv` | [두 에피소드](#두-에피소드의-운반-비교하기)의 단계와 결과를 RViz 2와 브라우저에서 나란히 봅니다. 집기 전 정지는 결과 행을 만들지 않습니다. |
| 현재 · ROS 2 판정 | `/judge_episode` → `/episode_result` → `/logger` | [요청별 보고서](demo/ros2_judge.json)에서 응답 유실 뒤 같은 ID로 두 번 전달된 결과가 [CSV](demo/ros2_results.csv)에 한 행만 남는지 확인합니다. |
| 2-2단계 · 계획 | 실행 로그와 웹 제어 → 휴대폰 | 누가 움직여도 되는지 [정한 뒤](roadmap.md#2-2단계-웹에서-제어하기) 허용한 휴대폰에서만 엽니다. |
| W07–W08 · 계획 | ROS 2 작업 노드 → 공통 로거 또는 RViz 2 | 웹에서 사건·결과를 보고 RViz 2에서 영상과 좌표계를 대조합니다. [코어 평가](wbs.md#무엇이-끝나면-다음-작업을-시작하나)를 먼저 진행할 수 있습니다. |

아래 그림은 에피소드의 기록이 어느 화면으로 가는지 보여 줍니다. 실선은 지금 되는 것이고, 사건은 [승인한 로거 명세](spec/logger.md)에 따라 남깁니다. 점선은 계획입니다. [ROS 2 작업 노드](architecture.md#ros-2-설계)와 휴대폰만 그렸고, 저장한 기록을 찾아 줄 조회 서버의 계획은 [아래](#웹-관제를-시작할-때)에 있습니다. 한 에피소드의 사건 순번은 한 곳에서만 부여합니다.

<table>
<tr><th width="50%">에피소드 기록과 관제 (Mermaid)</th><th width="50%">다시 그린 그림 (SVG)</th></tr>
<tr><td valign="top">

```mermaid
flowchart TD
    K["웹 제어"] -->|명령| A["MuJoCo · SO-101"]
    A -->|자세| K
    A --> L["공통 로거"]
    A -->|사진 · 3D 자세| C["에피소드 기록<br/>사건 · 사진 · 3D 자세"]
    L -->|events.jsonl| C
    C -->|개발 서버| G["실행 로그<br/>사건 · 멈춘 까닭<br/>사진 · 3D 자세"]
    C -->|로컬 서버| E["두 에피소드 비교<br/>성공과 운반 실패<br/>3D 자세 · 시간 그래프"]
    C -->|MCAP| D["RViz 2<br/>저장한 실험 재생<br/>사진 · 손끝 궤적"]
    A -.-> B["ROS 2 작업 노드"]
    B -.-> L
    B -.->|영상과 좌표계| D
    K -.-> P["휴대폰"]
    G -.-> P
```

</td><td valign="top">

[![MuJoCo의 로봇이 남긴 사건, 사진과 3D 자세가 실행 로그, 두 에피소드 비교와 RViz 2로 가는 경로. 웹 제어는 로봇과 명령, 자세를 주고받음. 점선은 ROS 2 작업 노드와 휴대폰](img/monitoring_flow.svg)](img/monitoring_flow.svg)

[SVG 내려받기](img/monitoring_flow.svg)

</td></tr>
</table>

오른쪽의 **SVG 내려받기**를 누른 뒤 GitHub 파일 화면에서 **Download raw file**을 선택하면 원본 SVG를 저장할 수 있습니다.

실행 로그에서는 방금 돌린 에피소드를 바로 봅니다. 두 에피소드 비교와 RViz 2는 따로 실행해 저장한 실험을 재생합니다. 셋 다 로봇에 아무것도 보내지 않으므로, 화면이나 서버가 꺼져도 로봇은 제어와 기록을 계속합니다. 시뮬레이션의 로봇은 [웹 제어 화면](web_pages.md#웹-제어)에서 움직입니다. 로봇을 움직이는 프로그램은 화면이 닫혀도 따로 돌고, 움직이던 화면이 사라지면 로봇을 멈춥니다. 휴대폰 알림은 [나중으로 미뤘습니다](roadmap.md#2-3단계-휴대폰으로-알리기).

## 두 에피소드의 운반 비교하기

[실행 가이드](review.md#8번-안착과-운반-실패-비교하기)에 따라 [비교 실험](../scripts/compare_episodes.py)을 한 번 실행합니다. 6번에만 상자를 두고 탑 위 상자를 8번으로 옮깁니다. 실패를 재현할 때만 운반 중 집게를 일찍 엽니다. 두 번 모두 [같은 판정기](../scripts/bin_motion.py)가 물리 스텝마다 두 턱의 접촉을 검사합니다.

| 확인할 때 | 안착 성공 | 운반 실패 |
| --- | --- | --- |
| 출발 전 | 사진에서 7·8번을 확인하고 8번 선택 | 같은 배치에서 8번 선택 |
| 운반 중(`carry`) | 두 턱이 상자와 계속 접촉 | 양쪽 접촉이 유지되지 않아 `Lost grip at carry` 기록 |
| 종료 | 8번에 내려놓고 0.5초 동안 안정적으로 놓였는지 확인한 뒤 `success` | 운반 중 `failure`로 종료. 이후 동작과 안착 결과 없음 |

**기록 대조** · `results/compare/compare.json`의 두 에피소드를 각각 `episode_id`로 찾습니다. `logs/events.jsonl`에서 같은 ID의 사건을 `seq` 순서로 읽고 마지막 `FINISH`의 결과·사유를 `logs/results.csv`의 한 행과 대조합니다. [T-07](requirements.md#테스트)은 실행 전보다 두 행이 늘고 각 ID가 한 번씩만 나와야 통과합니다. 아래 재생은 로거에 새 결과를 쓰지 않습니다.

- **[MuJoCo WebAssembly](../web/compare/index.html)** · [로컬 서버](../scripts/serve_compare.py)가 비교 기록과 같은 폴더의 모델(`model.mjb`)을 제공합니다. [브라우저](../web/compare/scene.js)는 MuJoCo 4.1.0의 `mj_forward`로 각 표본의 `qpos` 27개에서 팔과 상자의 자세를 복원하고 Three.js로 그립니다. **실패 시점**에서 멈춘 뒤 시점을 돌려 두 턱과 상자를 비교합니다. 아래의 사건 목록에서 한 줄을 누르면 두 화면이 그 시각으로 이동합니다. 먼저 끝난 쪽은 마지막 자세를 유지합니다.
- **[시간 그래프](../web/compare/chart.js)** · 같은 기록에서 상자 높이와 상자에 닿은 턱 수를 처음부터 끝까지 [Observable Plot](https://observablehq.github.io/plot/)으로 그립니다. 두 에피소드는 5.35초까지 거의 같은 길을 가다가 실패만 끝납니다. 그래프를 누르거나 옆으로 끌면 두 3D 화면이 그 시각으로 이동하고, 마우스를 올리면 두 에피소드의 값이 함께 나옵니다. 놓은 뒤 7.4초쯤의 짧은 접촉은 물러나는 턱이 상자를 스친 것입니다.
- **[RViz 2](../docker/compare_bag.py)** · `bash scripts/docker.sh replay --compare`는 같은 JSON을 읽기 전용으로 열어 임시 MCAP을 만듭니다. 팔 관절과 상자의 위치를 마커로 나란히 표시합니다. 물리 스텝 10회마다 한 번씩 그리며 사건 시각은 모두 포함합니다. ID 앞 8자, 단계, 시뮬레이션 시각, 정지 사유를 웹과 대조합니다.

물건의 실제 위치는 판정과 사후 재생에만 사용합니다. 두 화면 모두 저장된 표본을 보여 줍니다. 결과를 다시 판정하거나 팔에 명령을 보내지 않습니다. 아래의 초기 자세 대조와 내장 재생 자료는 따로 실행한 실험입니다.

### 두 화면에서 확인한 값

[![5.350초에서 실패의 굵은 띠가 끝나고 성공의 선만 이어지는 상자 높이와 턱 접촉 수 그래프](img/compare_chart.png)](img/compare_chart.png)

| MuJoCo WASM · 5.350초 | RViz 2 · 종료 |
| :---: | :---: |
| [![운반 중 같은 시각에 집게 턱 접촉이 왼쪽 2개, 오른쪽 1개](img/compare_grip.png)](img/compare_grip.png) | [![8.300초 성공, 5.350초 운반 중 놓침과 두 손끝 궤적](img/compare_rviz.png)](img/compare_rviz.png) |

[웹 최종 화면](img/compare_wasm.png)의 에피소드 ID 앞 8자는 `20b1a087`과 `120e231c`입니다. [사건 원본](demo/bin8_events.jsonl) 15건과 12건, [결과 행](demo/bin8_results.csv) 두 개를 이 ID로 확인할 수 있습니다. [첫 검증](tests.md#i-04와-t-07-판정-및-기록-검증) 후 접촉 수까지 표시하려고 다시 실행한 기록입니다. 실패 시각의 턱 접촉 수는 원래 물리 스텝에서 측정했습니다. 정지 직전 한 턱은 여전히 닿아 있으므로 상자가 이미 떨어졌다고 해석하지 않습니다.

- [실행 가이드](review.md#8번-안착과-운반-실패-비교하기)에 따라 파일을 만들고 npm 패키지를 설치한 뒤 `npm test --prefix web/compare`로 [모든 표본을 대조](../web/compare/verify.mjs)합니다. 성공 1,661개와 실패 1,071개에서 상자 중심은 같았고 손끝 좌표의 축별 최대 차이는 2.22 × 10⁻¹⁶m였습니다. 모델의 SHA-256과 버전, 물리 스텝 간격도 확인합니다.
- 화면의 동작은 [브라우저 테스트](../web/compare/tests/) 27건으로 확인합니다. 사건 27건과 단계 12개를 모두 눌러 두 화면의 단계 이름, 시각과 턱 접촉 수를 기록과 대조합니다. 재생 속도와 멈춤, 시점 돌리기와 확대, 궤적 숨기기, 390px 너비도 봅니다. 그래프는 눈금으로 읽은 값을 모든 표본과 대조하고, 휴대폰을 흉내 내 손가락으로도 눌러 봅니다. 버전이나 모델이 다르거나 기록이 뒤섞였거나 표본이 1mm 어긋나면 화면을 감추고 까닭을 알려야 합니다. PR에서는 [같은 검사](../.github/workflows/web-compare.yml)가 기록을 새로 만들어 돌립니다. 그림은 두 화면이 제때 달라지고 멈추는지, 상자만 옮기거나 돌린 기록에서 함께 달라지는지 봅니다. 팔과 상자의 모양이 맞는지는 [실제 화면](img/compare_grip.png)과 눈으로 대조합니다.
- [WSL 검사](../docker/README.md#wsl에서-8번-안착과-운반-실패-비교하기)에서는 두 에피소드의 사건 시각과 50ms 간격의 시각을 합쳐 179개 화면을 대조했습니다. 첫 사건을 놓치지 않도록 재생기를 일시 정지 상태로 열고 구독 연결을 확인한 뒤 시작합니다.

## 한 에피소드를 파일 하나로 만들기

[![내려오던 턱이 상자의 윗면에 걸린 채 멈춘 마지막 자세. 팔 위에 close: Not a vertical lift, 화면 아래에 시간 막대가 있다](img/episode_page.png)](img/episode_page.png)

**방금 돌린 에피소드의 자세를 처음부터 끝까지 돌려 봅니다.** 3D 화면과 시간 막대가 든 HTML 파일 하나가 생깁니다. 서버도 인터넷도 필요 없어서 두 번 눌러 열거나 다른 사람에게 보낼 수 있습니다.

```bash
uv run --locked robo-cleaner --seed 200 --condition layout --record
uv run scripts/draw_episode.py
```

1. 첫 줄은 에피소드를 실행하면서 [모델과 자세를 저장합니다](integration.md#시드로-한-에피소드-실행하기). `--record`를 빼거나 집기 전에 멈추면 자세가 남지 않습니다.
2. 둘째 줄은 자세를 저장한 에피소드 가운데 가장 최근의 것을 `results/runs/<ID>/episode.html`로 만듭니다. 더 나중에 돌린 에피소드에 자세가 없으면 그렇다고 알립니다. 다른 에피소드는 뒤에 그 폴더를 적습니다. 처음 한 번은 필요한 패키지를 받습니다.
3. 파일을 열고 시간 막대를 끌거나 왼쪽 칸에 시각을 적습니다. 끌면 돌아가고 휠로 확대합니다. 팔 위에 단계가 나오고, 실패한 에피소드의 마지막 자세에는 까닭이 함께 나옵니다.

위의 그림은 팔 관절의 영점이 표준편차 1.5°로 틀린 시드 201입니다(`--error zero 1.5`). 내려오던 턱 하나가 상자의 윗면에 걸려 상자를 옆으로 6mm, 아래로 4mm 밀었습니다. 집기를 시작할 때 상자가 처음 자리에서 5mm 넘게 밀려 있어 멈췄습니다. 실행 로그에는 까닭과 시각만 있고, 턱이 어디에 걸렸는지는 여기서 보입니다.

| 보려는 것 | 쓸 것 |
| --- | --- |
| 한 에피소드가 언제, 왜 멈췄는지, 그때 어떤 자세였는지 | [실행 로그](web_pages.md#사진과-3d-자세-함께-보기) |
| 그 자세를 다른 사람에게 보내기. 받는 사람은 아무것도 설치하지 않습니다 | 이 파일 |
| 성공과 실패를 같은 시각에 나란히 보기 | [두 에피소드의 비교](#두-에피소드의-운반-비교하기) |
| ROS 2의 영상, 좌표계와 함께 보기 | [RViz 2](#rviz-2에서-한-에피소드-재생하기) |

- 자세는 20ms마다 하나와 마지막 하나를 넣습니다. 파일은 5MB쯤입니다. 저장한 것은 5ms마다이므로 그 사이의 순간은 [기록](integration.md#시드로-한-에피소드-실행하기)에서 봅니다.
- 뒤에 `--contacts`를 붙이면 물체가 서로 닿은 곳이 함께 나옵니다.
- 3D 화면은 [viser](https://viser.studio/main/) 1.1.1과 [mjviser](https://pypi.org/project/mjviser/) 0.0.17이 그립니다. mjviser는 상자의 면에 붙은 그림을 그리지 않아 마커를 따로 얹었습니다.
- 이 스크립트만 `--locked` 없이 돌립니다. viser에는 `websockets` 17 미만이 필요해서 [잠금 파일](../uv.lock)의 17.4와 함께 설치되지 않습니다. uv가 스크립트의 첫머리에 적힌 버전으로 환경을 따로 만듭니다. mjviser는 Python 3.14까지만 지원한다고 적혀 있지만 3.15에서도 돌아가는 것을 테스트로 확인합니다.
- 저장한 그대로가 아니면 파일을 만들지 않고 까닭을 알립니다. 자세가 하나라도 빠지면 실패한 까닭이 다른 순간의 자세에 붙기 때문입니다. `--record`는 모델, 자세와 결과 요약의 SHA-256을 에피소드 ID와 함께 `recording.json`에 남깁니다. 파일이 바뀌었거나 다른 에피소드의 것이 섞이면 여기서 걸립니다. 폴더의 이름과 요약의 ID도 그 ID와 같아야 합니다. 이 파일이 없는 12월 30일까지의 기록은 같은 시드로 다시 저장합니다.
- 만들 자리에 파일이 이미 있으면 그대로 두고 알립니다. 이 스크립트가 전에 만든 페이지도 바꾸지 않으므로, 다시 그릴 때는 `--out`에 새 이름을 적습니다. 그리는 동안 다른 프로그램이 그 자리에 저장한 파일도 남습니다.
- [테스트 29건](../tests/integration/test_draw_episode.py)이 실패한 에피소드를 실제로 돌려 만든 파일을 브라우저로 엽니다. 처음과 마지막 자세에서 마커 여섯 개와 집게 턱이 기록에서 계산한 자리에 있는지, 단계와 까닭이 나오는지, 밖의 주소나 서버에 붙으려 하지 않는지 봅니다.
- 그래픽 카드가 없는 컴퓨터에서는 `Software WebGL rendering detected`라고 알리고 천천히 그립니다. 그래픽 카드가 있는 컴퓨터와 실제 휴대폰에서는 열어 보지 않았습니다.

## 브라우저에서 자세 대조하기

**운반은 5.205초부터 6.400초까지 240개 표본입니다.** [단계별 표](demo/bin_stages.csv)에서 `carry` 직후의 `lower`와 `release`를 구분할 수 있습니다. 각 행에 그 단계의 첫 표본과 마지막 표본 시각, 표본 수, 마지막 손끝과 상자 중심의 월드 좌표(m)를 적었습니다. [기존 데모](integration.md#시연-순서)와 같은 조건을 별도로 실행했습니다.

12월 28일 Python과 [공식 MuJoCo WASM](https://github.com/google-deepmind/mujoco/tree/4.1.0/wasm)을 4.1.0으로 맞췄습니다. Windows의 Edge 159에서 단일 스레드 `@mujoco/mujoco`로 확인했습니다. [빌드 설명](https://deepwiki.com/google-deepmind/mujoco/8.2-webassembly-build)과 [공식 사용법](https://github.com/google-deepmind/mujoco/blob/4.1.0/wasm/README.md)을 참고했습니다.

| 배치 | 관절 수 / 전체 자세 길이(`nq`) | 대조한 표본 | 손끝 좌표의 최대 성분 차이 | 상자 중심의 최대 성분 차이 |
| --- | --- | --- | ---: | ---: |
| 6번 사용, 8번에 안착 | 9 / 27 | 초기 자세와 5ms마다 1,660개 | 2.22 × 10⁻¹⁶m | 0m |
| 6·7·8번 모두 사용 | 11 / 41 | 집기 전 초기 자세 1개 | 5.55 × 10⁻¹⁷m | 0m |

1. [수납장 모델 생성](../scripts/multi_bin.py)의 `build`에서 팔, 탑, 수납장, 점유 상자를 합칩니다. [동작 확인](../scripts/bin_motion.py)의 `trial`에서 물리 스텝마다 `mj_forward` 직후 전체 `qpos`와 시각, 단계, `gripperframe`과 `box`의 위치를 별도 계측했습니다. 세 곳에 이미 상자가 있어 빈자리가 없을 때는 `start`의 초기 자세만 대조했습니다.
2. [메모리에서 생성한 표식](../scripts/find_blocks.py)을 그대로 `MjSpec.to_xml()`에 넘기면 `no support for buffer textures`가 발생했습니다. 표식 8개를 PNG 바이트로 변환해 STL 18개와 함께 가상 파일 시스템에 넣었습니다. Python에서 MJCF를 다시 읽어 텍스처와 관절 순서를 확인한 뒤 같은 자산으로 브라우저에서 모델을 열었습니다.
3. 관절 이름·순서와 자세 길이를 확인하고 매 표본의 시각과 `qpos`를 넣어 [`mj_forward`](https://mujoco.readthedocs.io/en/stable/APIreference/APIfunctions.html#mj-forward)로 위치를 구했습니다. 표는 MJCF 기준입니다. 같은 버전의 MJB로도 두 배치를 각각 읽었습니다. 이 초기 실험에서는 저장한 자세로 위치만 계산했습니다. [두 에피소드의 3D 화면](#두-에피소드의-운반-비교하기)은 이후에 따로 만들었습니다.

**웹 관제로 확장할 때**는 에피소드 ID에 모델 식별자, MuJoCo 버전, 관절 순서, 물리 스텝과 전체 자세 파일을 연결합니다. 팔 여섯 축만으로는 자유 관절이 있는 상자의 움직임을 복원할 수 없습니다. 모델이나 표본이 다르면 3D 표시를 비우고 사진과 사유를 유지합니다. 현행 `episode.json`과 위 단계별 표에는 전체 자세가 없습니다. 실제 좌표는 검증·사후 조회에만 사용하며 제어 입력에서 제외합니다.

## RViz 2에서 한 에피소드 재생하기

WSL의 Ubuntu에서 저장소 루트로 이동합니다. [프로젝트 이미지](../docker/README.md#wsl에서-한-에피소드-재생하기)를 빌드하면 ROS 2 Lyrical과 RViz 2, 재생할 두 기록이 들어 있습니다. 화면을 보려면 WSLg가 필요합니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh replay --recheck
```

[재촬영 기록](../docker/demo/recheck.mcap)의 에피소드 ID는 `b3ac99eb-3ddf-4175-aa69-3e6767322323`입니다. 왼쪽은 판단에 사용한 위 카메라 사진, 오른쪽은 해당 순번의 선택과 정지 사유입니다. 정지하면 창을 닫습니다.

| ① `SELECT` · 8번 | ② `REROUTE` · 7번 | ③ `STOP` · 집기 전 |
| --- | --- | --- |
| [![7·8번 바닥 격자가 모두 보이고 8번을 선택한 RViz 2 화면](img/recheck_select.png)](img/recheck_select.png) | [![8번의 바닥만 흰색으로 바뀌고 7번으로 우회한 RViz 2 화면](img/recheck_reroute.png)](img/recheck_reroute.png) | [![8번 테두리 마커까지 사라져 목적지를 지운 RViz 2 화면](img/recheck_stop.png)](img/recheck_stop.png) |

세 번 모두 시뮬레이션 시각은 **0초**입니다. 팔과 상자가 그대로인 상태에서 다시 촬영했습니다. 사진과 표시를 읽을 수 있게 재생용 시각을 0·2·4초로 나눴습니다. 화면의 시간차를 동작 시간에 더하지 않습니다.

`/episode/stage`에는 [공통 로거의 전이](spec/logger.md#사건-한-줄을-읽는-법) 여섯 건이 들어갑니다. 같은 에피소드 ID로 촬영 순번(`capture_seq`)과 사건 순번(`seq`)을 대조합니다. 예를 들어 두 번째 사진의 `E03-04`는 세 번째와 네 번째 사건을 가리킵니다.

| 촬영 | 사건 | 전이 | 화면에서 확인할 것 |
| --- | --- | --- | --- |
| 1 | 1·2 | `SCAN → SELECT → SCAN` | 7·8번이 비어 있어 가까운 8번을 고릅니다. |
| 2 | 3·4 | `SCAN → SELECT → SCAN` | 8번의 격자가 보이지 않아 7번으로 바꿉니다. |
| 3 | 5·6 | `SCAN → STOP → FINISH` | 8번의 테두리 마커도 사라져 `bin_id`를 비우고 `Missing marker IDs: [8]`을 남깁니다. |

`/episode/result` 한 건은 재생한 실험의 종료 상태(`STOP`)입니다. 집기 시도는 0회이고 안착 결과는 `null`입니다. 이 메시지로 [T-07](requirements.md#테스트)의 결과 저장을 판정하지 않습니다.

화면 없이 두 기록을 각각 검사하려면 다음을 실행합니다.

```bash
bash scripts/docker.sh replay --recheck --headless
bash scripts/docker.sh replay --headless
```

- **재촬영과 정지**는 `PASS RViz 2 replay (pre-grasp STOP)`이 기대값입니다. [검사기](../docker/play_episode.py)는 전이 6건과 종료 메시지 1건의 에피소드 ID·순서를 확인합니다. 사진 세 장을 각각 기록의 RGB 해시와 대조하고 시각화 마커가 `BIN-8` → `BIN-7` → `TARGET-CLEARED`로 바뀌는지 확인합니다. 마지막에는 수납장 선택이 없어야 합니다. 재생 검사의 통과와 수납 성공을 구분합니다.
- **8번 안착**은 `PASS RViz 2 replay (placement)`가 기대값입니다. [별도 에피소드](../docker/demo/bin8.mcap)의 8.30초를 영상 167장과 사건 17건으로 확인합니다. 화면에서 처음부터 보려면 `bash scripts/docker.sh replay`를 실행합니다.

**직접 촬영한 에피소드를 보려면** 저장소 루트에서 [재촬영 실험](review.md#집기-전에-세-번-촬영하기)을 실행한 뒤 WSL에서 `--latest`를 붙입니다. 실험의 종료 코드 1은 예상한 집기 전 정지를 뜻합니다.

```bash
bash scripts/docker.sh uv run --locked python scripts/bin_recheck.py
bash scripts/docker.sh replay --recheck --latest
```

[재생 파일 생성기](../docker/recheck_bag.py)는 `results/recheck/latest.json`의 ID로 `logs/events.jsonl`의 사건과 해당 에피소드의 사진을 찾습니다. 가상 화면에서 검사할 때는 `--headless`를 추가합니다. `--latest`를 생략하면 이미지에 담긴 기본 에피소드를 봅니다. 재생 중에는 실물 로봇이나 시뮬레이터에 동작 명령을 보내지 않습니다.

### MoveIt 안내와 지금의 재생 비교

[MoveIt 안내](https://moveit.picknik.ai/main/doc/tutorials/visualizing_in_rviz/visualizing_in_rviz.html)는 계획한 경로를 RViz에 띄우고 단계마다 사람의 확인을 기다립니다. 이 저장소의 재생은 이미 끝난 에피소드를 다시 보여 줍니다. 안내에 나온 네 기능을 [비교 재생](../docker/compare_bag.py)과 [재촬영 재생](../docker/recheck_bag.py)의 코드에서 찾아봤습니다.

| MoveIt 안내의 기능 | 지금의 재생 |
| --- | --- |
| `publishText` · 로봇 위에 글자를 띄움 | 있습니다. 단계, 시각, 판정과 실패 사유를 띄웁니다 |
| `publishTrajectoryLine` · 계획한 손끝 경로를 선으로 이음 | 있습니다. 계획이 아니라 실제로 지나간 자리를 잇습니다 |
| `deleteAllMarkers`, `trigger` · 지운 뒤 모아서 한 번에 보냄 | 있습니다. 한 시각의 표시를 `MarkerArray` 하나로 보냅니다 |
| `prompt` · RViz의 **Next** 단추를 누를 때까지 멈춤 | 단추는 없습니다. 터미널에서 스페이스바로 멈추고 이어 봅니다 |

[MoveIt Visual Tools를 넣지 않은 까닭](#관제에-쓸-도구를-더-검토한-결과)은 아래 표에 적었습니다.

## RViz 2에서 첫 사진 확인하기

사진과 카메라 변환만 따로 대조하던 초기 실험입니다. [단일 시점 MCAP](demo/bin_top.mcap)과 [RViz 2 설정](demo/bin_top.rviz)을 함께 받습니다. 6번만 사용하던 에피소드 `4dbe6c64-8bae-4ede-bef0-cf934f40a1a6`의 첫 사진 한 장으로 만들었습니다. ROS 2 노드에서 녹화한 전체 동작은 아직 없습니다.

![왼쪽은 상부 카메라의 첫 사진과 이미지 토픽, 오른쪽은 world에서 camera_top까지의 변환](img/bin_rviz2.png)

현재 프로젝트 이미지의 화면 없는 검사는 [한 에피소드 재생](#rviz-2에서-한-에피소드-재생하기)을 사용합니다. 아래 두 명령 묶음은 초기 단일 시점 자료를 직접 확인할 때만 씁니다.

**화면에서 확인하려면** ROS 2 Lyrical의 [RViz 2](https://github.com/ros2/rviz/blob/lyrical/rviz_default_plugins/plugins_description.xml)와 rosbag2 MCAP 플러그인이 필요합니다. 같은 데스크톱 환경에서 터미널 두 개를 열고 각각 `source /opt/ros/lyrical/setup.bash`를 실행합니다. 제어 노드와 분리한 빈 도메인을 사용합니다. 아래 42는 예시입니다. 저장소 루트에서 먼저 RViz 2를 띄웁니다.

```bash
export ROS_DOMAIN_ID=42
rviz2 -d docs/demo/bin_top.rviz --ros-args -p use_sim_time:=true
```

다른 터미널에서 [기록을 확인하고 재생](https://github.com/ros2/rosbag2/blob/lyrical/README.md)합니다.

```bash
export ROS_DOMAIN_ID=42
ros2 bag info docs/demo/bin_top.mcap
ros2 bag play docs/demo/bin_top.mcap --delay 2 --wait-for-all-acked 1000
```

- **기대 화면**은 `Fixed Frame = world`, `Top camera`의 640×480 영상과 `Camera pose`의 `world → camera_top`입니다. 사진에는 6번의 상자와 7·8번의 빈 바닥이 보입니다. 한 시점뿐이므로 놓쳤으면 [재생 명령](https://github.com/ros2/rosbag2/blob/lyrical/ros2bag/ros2bag/verb/play.py)을 한 번 더 실행합니다. `/clock`이 들어 있어 `--clock`은 추가하지 않습니다.
- **파일 검증**에서 `/camera/top/image_raw`, `/camera/top/camera_info`, `/tf`, `/clock`이 각각 1건이었습니다. rosbags와 mcap-ros2-support로 다시 읽었습니다. RGB 921,600바이트가 원본과 같고 [책상 마커로 추정한 변환](../scripts/pick_place.py)의 최대 재투영 오차는 0.386px입니다. 메시지 시각은 시뮬레이션 0초이고 MCAP 기록 시각은 촬영 UTC입니다.
- **수신 검증**은 WSL의 `python-book-ros:lyrical`과 `robo-cleaner:lyrical`에서 각각 세 번 진행했습니다. `Reliable` 구독자가 매번 네 토픽을 받았고 이미지의 RGB 바이트, 시각과 좌표계가 일치했습니다. 별도의 첫 `Best Effort` 구독에서는 재생이 정상 종료됐지만 사진을 놓쳤습니다. 이 결과만으로 원인을 확정할 수 없습니다.
- **화면 검증**은 교재 이미지의 일회용 컨테이너에 RViz 2 15.3.2와 Xvfb를 추가해 진행했습니다. 재생기와 RViz 2를 그 안에서 함께 실행했습니다. `use_sim_time=true`, 이미지 구독은 `Reliable`·`Volatile`·깊이 5였습니다. 위 캡처는 사진과 TF가 보이도록 창 크기와 시점을 조정한 모습입니다.
- **웹과 맞출 기준**은 에피소드 ID와 시뮬레이션 시각입니다. 같은 시각의 사건은 순번으로 구분합니다. 앞으로 에피소드별 기록에 bag 경로와 시작 시각을 남기고 입력 사진과 해당 시각의 TF를 대조합니다. 이 샘플에는 명령, 판정 전용 `truth/*`, 관절, 종료 판정이 없습니다.

## 화면에서 확인할 다섯 가지 경우

| 조건 | 보일 내용 | 잘못된 표시 |
| --- | --- | --- |
| [8번 안착](img/bin_demo_pass.png) | 7·8번 중 8번 선택, 8.30초, 같은 ID의 입력과 안착 사진 | 다른 에피소드의 사진이나 벽시계 경과 시간을 사용 |
| [세 번 재촬영](#rviz-2에서-한-에피소드-재생하기) | 같은 ID의 촬영 순번 1·2·3, 8번 → 7번 → 목적지 없음, 8번 마커 누락 | 시각이 같은 관측을 하나로 합치거나 이전 7번 선택을 유지 |
| [세 곳에 이미 상자가 있어 정지](img/bin_demo_stop.png) | `STOP`, 확인된 빈 수납장 없음, 안착 사진 없음 | 직전의 8번과 안착 사진을 유지 |
| [저조도](img/bin_demo_dim.png) | 별도 조명 실험의 입력 사진과 `No empty bin` | 정지 메시지만 보고 실제로 모두 찼다고 단정 |
| [두 번째 사진 저장 실패](../tests/integration/test_bin_episodes.py) | 기록을 쓸 수 있으면 `ERROR`와 사유. 기록 자체가 없으면 마지막 저장 완료 시각 | 과거 `PASS`를 방금 끝난 실행의 결과로 표시 |

### 조회와 화면 상태를 나누는 기준

1. **기록의 출처**는 [에피소드별 파일](multi_bin.md#에피소드별-기록)입니다. `latest.json`은 마지막 저장 완료본을 찾을 때만 씁니다. ID를 선택한 뒤에는 해당 폴더의 `episode.json`을 읽고, 그 안의 경로로 사진을 찾습니다. `photos.settled`가 비어 있으면 사진 칸을 비웁니다. `bin_views.py`는 사진과 콘솔 출력을 남기므로 수납 동작의 에피소드와 구분합니다. `logs/events.jsonl`에서 같은 ID의 사건을 찾습니다. 재촬영은 각 사진을 참조하는 두 전이가 있고, 운반 비교는 `logs/results.csv`에 판정이 한 행씩 있습니다.
2. **서버에서 읽은 값**은 [TanStack Query](https://tanstack.com/query/latest)가 관리합니다. 목록과 상세의 [조회 키](https://tanstack.com/query/latest/docs/framework/react/guides/query-keys)를 `["episodes", filters]`와 `["episode", id]`처럼 나눕니다. ID가 바뀌면 이전 사진을 즉시 지웁니다. [이전 응답을 임시로 보여 주는 기능](https://tanstack.com/query/latest/docs/framework/react/guides/paginated-queries)은 상세 사진에 쓰지 않습니다. 늦게 도착한 응답의 ID도 확인합니다.
3. **화면에서 고른 값**은 선택한 ID, 필터, 재생 위치입니다. 한 화면 안에서는 React 상태로 시작하고 여러 화면이 공유할 때 [Zustand와 Redux Toolkit](integration.md#zustand와-redux-toolkit)을 비교합니다. 조회 응답 전체를 두 곳에 저장하지 않습니다.
4. **시간 축**은 시뮬레이션 초를 씁니다. 같은 시각의 사진은 `observations[].seq`로 구분하고, 공통 기록에서는 촬영 순번 `capture_seq`와 사건 순번 `seq`를 함께 표시합니다. 촬영 UTC와 마지막 수신 시각은 각각 별도로 표시합니다. [굴리기 기록](integration.md#어느-단계에서-멈췄는지-남기기)의 `time_s`와 `roll_deg`로 먼저 그래프를 검증합니다. 수납장의 사진 두 장으로 중간 경로를 추정하거나 아직 기록하지 않은 토크를 그리지 않습니다.

### 화면을 되감을 때

[Redux DevTools](https://github.com/reduxjs/redux-devtools)로 에피소드 선택과 시간 이동을 확인하는 검토안입니다. 사진·그래프·3D가 선택을 공유하면 [Zustand 미들웨어](https://zustand.docs.pmnd.rs/reference/middlewares/devtools)에 저장소 이름과 액션 이름을 지정합니다. 복잡한 재생 규칙을 리듀서로 검사할 때는 [Redux Toolkit과 DevTools](https://redux.js.org/style-guide/#use-the-redux-devtools-extension-for-debugging)를 검토합니다. [선택 기준](integration.md#zustand와-redux-toolkit)은 같습니다.

1. `viewer/episodeSelected`로 안착 ID를 고르고 `viewer/seek`로 6.100초를 선택합니다. 단계가 `carry`이고 영상·그래프가 같은 ID를 가리켜야 합니다.
2. 세 곳 모두 사용 중이라 멈춘 에피소드의 ID로 바꿉니다. 안착 사진과 이전 3D 자세를 즉시 비웁니다. 앞선 요청이 늦게 도착해도 덮어쓰지 않아야 합니다.
3. DevTools에서 이전 선택으로 돌아가면 ID·필터·재생 위치만 복원합니다. 자료는 해당 ID로 다시 읽습니다. WASM 메모리, 파일 원본, ROS 핸들은 저장소에 넣지 않습니다. 되감기로 로봇 명령, 판정 요청, 파일 쓰기가 발생하면 실패입니다.

### 연결이 늦거나 끊긴 경우

**첫 화면은 저장한 결과로 채웁니다.** 이후 실시간 알림을 추가하면 구독이 준비된 직후와 재연결 직후에 다시 조회합니다. 첫 조회와 구독 시작 사이에 끝난 에피소드도 이때 확인합니다. 공통 로거의 사건은 에피소드 ID와 사건 순번으로 중복을 거르고 빠진 기록을 다시 읽습니다. 복구할 수 없는 구간은 미확인으로 남깁니다. 조회 재시도가 로봇 명령으로 이어지지 않게 합니다.

[ZeroMQ PUB/SUB](https://zguide.zeromq.org/docs/chapter5/)는 여러 프로세스가 최신 카메라 영상을 필요로 할 때 비교할 후보입니다. 기본 구독은 이전에 발행한 기록을 복구해 주지 않습니다. 저장을 마친 사건·결과는 조회 경로에 보존합니다.

12월 28일, Windows에서 [데모의 두 실행](integration.md#직접-확인하기)이 남긴 JSON을 순서대로 다시 보냈습니다. PyZMQ 27.3.0과 libzmq 4.3.5를 별도 환경에서 사용했습니다. 한 프로세스 안에서 매번 새 발행자와 구독자를 만들었습니다. 구독을 시작한 뒤에는 준비 메시지를 수신하고 나서 남은 기록을 보냈습니다. 종료 메시지까지 받은 기록을 원본과 대조했습니다.

| 구독 시작 시점 | 받은 에피소드와 순서 | 같은 결과가 나온 횟수 |
| --- | --- | ---: |
| 첫 기록을 보내기 전 | 안착 → 정지 | 100/100 |
| 안착을 보내고 정지를 보내기 전 | 정지 | 100/100 |
| 정지까지 보낸 후 | 없음 | 100/100 |

같은 기록을 재전송한 실험입니다. 로봇을 300회 움직인 결과로 세지 않습니다. 네트워크 지연·처리량과 ROS 2 대비 속도는 측정하지 않았습니다.

[현재 Docker 환경](../docker/README.md#3-코드-작업과-그림-저장)은 외부 네트워크와 포트 연결이 꺼져 있습니다. [Python 3.14의 ROS 2와 3.15의 MuJoCo](env.md#ros-2)도 분리돼 있습니다. 첫 파일 조회는 호스트에 저장한 자료로 검토하고, 실제 휴대폰 접속과 ROS 2 연동은 별도로 검증합니다.

## 웹 관제를 시작할 때

[로드맵에서 정한 구성](roadmap.md#첫-화면을-만들-때)을 기준으로 합니다. 현재는 [실행 로그](web_pages.md#실행-로그)를 개발 서버로, [두 에피소드 비교](#두-에피소드의-운반-비교하기)를 로컬 파일 서버로 봅니다. 에피소드 목록과 상세 기록을 조회하는 별도의 서버와 API는 계획 단계입니다.

| 역할 | 사용할 도구와 범위 | 선택하거나 검증할 일 |
| --- | --- | --- |
| 조회 서버 | [FastAPI](https://fastapi.tiangolo.com/#without-fastapi-cloud-cli)로 저장된 목록·상세·사진을 조회합니다. | 화면에서 파일 경로를 직접 받지 않고 ID와 사진 종류를 확인합니다. 클라우드 CLI를 제외한 설치 옵션은 `fastapi[standard-no-fastapi-cloud-cli]`입니다. |
| 데이터베이스 변경 | Python에서 DB를 쓰기 시작할 때 [Alembic](https://alembic.sqlalchemy.org/en/latest/)으로 이력을 관리합니다. | 파일 조회 단계에서는 DB가 필요 없습니다. [Drizzle과 Zod](https://orm.drizzle.team/docs/zod)는 TypeScript가 DB 스키마를 소유할 때 다시 봅니다. |
| PC·모바일 화면 | [Next.js](#nextjs로-시작할-때)와 React, [shadcn/ui](https://ui.shadcn.com/), pnpm을 사용합니다. | 좁은 화면에서도 ID·정지 사유·사진을 함께 봅니다. 사용법은 팀이 검토한 [MDX](https://mdxjs.com/) 원고로 제공합니다. |
| 표 | [TanStack Table](https://tanstack.com/table/latest/docs/overview)과 [AG Grid Community](https://www.ag-grid.com/react-data-grid/community-vs-enterprise/) 중 하나를 고릅니다. | 같은 기록으로 시간순 정렬, 정지 사유 필터, 키보드로 행 선택, 모바일 상세 보기를 비교합니다. [shadcn/ui 표 예제](https://ui.shadcn.com/docs/components/data-table)는 TanStack Table을 씁니다. |
| 시계열 | [TanStack Charts](https://tanstack.com/charts/latest/docs/overview)와 비교 화면에서 쓰는 [Observable Plot](#관제에-쓸-도구를-더-검토한-결과) 가운데 하나를 고릅니다. TanStack Charts의 React 진입점은 `@tanstack/charts/react`입니다. | `roll.csv`에서 처음 75°를 넘긴 표본(4.135초, 75.530°)을 찾고 누락 구간을 선으로 잇지 않는지 봅니다. [shadcn/ui Chart](https://ui.shadcn.com/docs/components/chart)는 Recharts 기반이므로 같은 그래프에 두 라이브러리를 붙이지 않습니다. |
| 사진 설명 | [Floating UI](https://floating-ui.com/docs/react)의 `@floating-ui/react-dom`으로 표시 위치를 계산합니다. [소개 Scene의 설명](web_pages.md#설명을-띄우는-방법)에서 먼저 써 보았습니다. | 화면 가장자리와 확대 상태에서도 선택한 마커와 설명이 맞는지 확인합니다. 중요한 사유는 터치나 키보드로도 읽을 수 있게 둡니다. |

구현 전에는 설치한 버전의 [FastAPI](https://fastapi.tiangolo.com/ai-development/), [Next.js](#nextjs로-시작할-때), [TanStack Table](https://tanstack.com/table/latest/docs/agent-skills) 지침을 확인합니다. [AG Grid](https://www.ag-grid.com/react-data-grid/skills/)를 고른 경우 구현은 `ag-dev`, 업그레이드 검토는 `ag-update`를 참고합니다. [Charts의 AI Authoring](https://tanstack.com/charts/latest/docs/guides/ai-authoring)은 자료형·축·표현과 결과를 확인할 때 씁니다. 저장소 [작업 지침](../AGENTS.md)은 유지합니다.

## 개발 도구와 배포

### 현재 저장소에서 쓰는 것

| 대상 | 적용 상태와 근거 |
| --- | --- |
| Python | [pytest](https://docs.pytest.org/en/stable/explanation/goodpractices.html#choosing-a-test-layout)와 Ruff를 [잠긴 환경](../pyproject.toml)에서 실행합니다. [pre-commit 설정](../.pre-commit-config.yaml)은 자동 수정 없이 Ruff와 파일 검사를 실행합니다. 내 PC에 훅으로 설치하는 것은 선택 사항이고, [PR에서는 늘](../.github/workflows/files.yml) 돌립니다. |
| 웹 화면 | [비교 화면](#두-에피소드의-운반-비교하기)을 [Playwright](https://playwright.dev/docs/intro) 1.66.1로 확인합니다. 반복하는 검사는 `npm run test:browser`, 에이전트가 화면을 직접 볼 때는 같은 패키지에 든 [CLI나 MCP](#에이전트로-화면-열어-보기)를 씁니다. |
| 웹 화면의 코드 | [Oxlint](https://oxc.rs/docs/guide/usage/linter.html) 1.98.0이 코드를 실행하지 않고 읽어서 쓰지 않는 가져오기와 흔한 실수를 찾습니다. [웹 화면](../.github/workflows/web-pages.yml)과 [비교 화면](../.github/workflows/web-compare.yml)의 PR 검사가 `npm run lint`를 실행합니다. [설정](../web/.oxlintrc.json)은 두 폴더가 함께 쓰고, 찾기만 하고 고치지는 않습니다. |
| 웹 화면의 개발 서버 | [Vite](https://vite.dev/config/server-options.html) 8.4.6으로 `npm run dev`를 켭니다. 브라우저에서 난 오류와 경고를 터미널에도 적습니다. 원래는 에이전트가 켰을 때만 적는데, 사람이 켜도 적도록 [설정](../web/pages/vite.config.js)에서 `forwardConsole`을 켰습니다. 같은 폴더에서 하나 더 켜려고 하면 먼저 켠 서버의 주소와 번호(PID)를 알리고 멈춥니다. |
| Node.js 버전 | 자동 검사 네 개가 [.node-version](../.node-version) 한 줄을 함께 읽습니다. [fnm, nodenv, n과 mise도 읽는](https://github.com/shadowspawn/node-version-usage) 파일이고 nvm은 읽지 않습니다. 화면을 열기만 할 때 필요한 [최소 버전](env.md)은 더 낮습니다. |
| 커밋과 변경 이력 | [commitlint](../tools/changes/README.md#커밋-메시지-검사하기)로 PR의 새 커밋을 검사합니다. [Commitizen](https://github.com/commitizen/cz-cli)과 [conventional-changelog](https://github.com/conventional-changelog/conventional-changelog)를 [선택 도구](../tools/changes/README.md)로 사용합니다. 이 폴더의 [CI](../.github/workflows/changes.yml)는 npm을 유지합니다. |
| Docker 배포 | [Trivy](https://www.trivy.dev/)로 HIGH·CRITICAL 보고서와 [CycloneDX](https://cyclonedx.org/) 구성 명세서(SBOM)를 [따로 생성](../docker/release_scan.sh)합니다. 발견 건수는 공개하며 그 수로 배포를 차단하지 않습니다. |
| 출처와 SBOM 증명 | [배포 워크플로](../.github/workflows/docker-release.yml)에서 [actions/attest](https://github.com/actions/attest)를 두 번 사용합니다. 압축 파일·보고서의 출처와 압축 파일에 연결한 SBOM을 [각각 검증](../docker/README.md#배포-이미지-검증--v3부터)합니다. `@actions/attest`는 Action 내부에서 사용합니다. |
| [CodeQL](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/configure-code-scanning/configure-code-scanning) | PR마다 Python, JavaScript와 GitHub Actions의 보안 문제를 찾습니다. 12월 31일에 저장소 설정에서 켰습니다. 공개 저장소에서는 무료입니다. 찾은 것은 저장소의 Security 탭에서 봅니다. |

[공급망 증명에 쓰는 in-toto](https://in-toto.io/), [빌드 출처를 설명하는 SLSA](https://slsa.dev/), [서명·검증에 쓰는 Sigstore](https://www.sigstore.dev/)를 구분합니다. 현재 증명만으로 프로젝트 전체의 SLSA 등급을 선언하지 않습니다.

### 에이전트로 화면 열어 보기

에이전트가 브라우저를 다루는 방법은 두 가지입니다. [Playwright CLI](https://playwright.dev/docs/getting-started-cli)는 터미널 명령이고, [Playwright MCP](https://playwright.dev/docs/getting-started-mcp)는 에이전트 앱에 붙이는 도구입니다. 둘 다 테스트에 쓰는 패키지에 들어 있어 따로 설치하지 않습니다. **터미널을 쓸 수 있는 에이전트는 CLI를 씁니다.** [기록을 만들고 서버를 켠 뒤](review.md#8번-안착과-운반-실패-비교하기) 다른 터미널에서 실행합니다.

```bash
cd web/compare
npx playwright cli open http://127.0.0.1:8765
npx playwright cli click "getByRole('button', { name: '실패 시점' })"
npx playwright cli find "집게 턱 접촉"
npx playwright cli console
npx playwright cli screenshot --filename=.playwright-cli/failure.png
npx playwright cli close
```

- 화면을 사진 대신 이름과 번호가 붙은 글로 돌려줍니다. `find`는 그 가운데 찾는 줄만 보여 줍니다. 3D 그림처럼 글로 알 수 없는 것만 사진으로 봅니다.
- 누르거나 입력할 때마다 같은 일을 하는 Playwright 코드가 나옵니다. 반복해서 볼 일은 이 코드에 기대한 결과를 더해 [테스트](../web/compare/tests/)로 옮깁니다.
- 실패한 테스트는 `npm run test:browser -- --debug=cli`로 멈춰 둡니다. 화면에 나온 이름으로 `npx playwright cli attach <이름>`을 실행하고, `npx playwright cli -s=<이름> pause-at tests/<파일>:<줄>`로 오류가 가리키는 줄까지 가서 화면을 봅니다.
- CLI와 MCP는 PC에 설치된 Chrome을 엽니다. Edge는 `--browser=msedge`, 테스트용으로 내려받은 Chromium은 `--browser=chromium`을 붙입니다. 브라우저를 내려받을 수 없는 환경에서는 이미 있는 Chromium의 경로를 `PLAYWRIGHT_MCP_EXECUTABLE_PATH`에 넣습니다. 테스트도 같은 값을 읽습니다. root로 실행하는 컨테이너에서는 CLI와 MCP에 `PLAYWRIGHT_MCP_SANDBOX=false`도 필요합니다.
- 명령 목록은 `npx playwright cli --help`로 봅니다. 에이전트용 지침은 `web/compare/node_modules/playwright-core/lib/tools/skills/playwright-cli/SKILL.md`에 있습니다. 일반 터미널의 도움말에는 이 경로가 나오지 않습니다. 지침은 패키지와 함께 바뀌므로 저장소에 복사하지 않습니다. PR과 커밋은 [작업 지침](../AGENTS.md)을 따릅니다.

**터미널 명령을 실행할 수 없는 앱에서는 MCP를 씁니다.** [설정 파일](../web/compare/mcp.json)은 위와 같은 패키지를 실행합니다. 이 파일의 `command`와 `args`를 그 앱의 설정에 옮기고 `web/compare/…`를 절대 경로로 바꿉니다. Claude Code에서 먼저 시험해 보려면 저장소 루트에서 아래처럼 엽니다. 그 세션에만 붙습니다.

```bash
claude --mcp-config web/compare/mcp.json
```

| 에이전트가 읽은 글자 수 | CLI | MCP |
| --- | ---: | ---: |
| 사용법 | 7,688 (도움말) | 21,838 (도구 25개의 설명) |
| 화면 전체 | 3,444 | 3,443 |
| **실패 시점** 누르기 | 378 | 380 |

12월 29일 같은 비교 화면에서 1.66.1로 쟀습니다. 일부 에이전트 앱에서 실행한 도움말은 지침의 경로가 더해져 7,772자입니다. 한 단계에서 읽는 양은 같고, 사용법은 MCP가 세 배쯤 깁니다. 그래서 저장소를 열 때마다 자동으로 붙는 `.mcp.json`은 두지 않습니다.

- 공식 안내의 `@playwright/mcp@latest`는 테스트와 다른 버전을 받으므로 쓰지 않습니다.
- 비교 화면이 아닌 주소는 막아 두었습니다. 실수를 막는 용도이며 공식 문서도 보안 경계가 아니라고 설명합니다. 기본 도구에는 PC에서 코드를 실행하는 `browser_run_code_unsafe`도 있습니다. 도구를 쓸 때마다 확인을 받게 두고, 평소 로그인해서 쓰는 브라우저에는 연결하지 않습니다.

### 도입 조건을 정해 둘 것

| 계기 | 검토할 도구와 확인할 점 |
| --- | --- |
| 웹 프로젝트 생성 | [pnpm test](https://pnpm.io/cli/test)로 웹 테스트를 실행합니다. 날짜와 단위를 바꾸는 함수는 [Vitest](https://vitest.dev/guide/), 화면의 흐름은 비교 화면처럼 Playwright로 확인합니다. 에이전트가 쓴 테스트는 [같은 표](tests.md#ai에게-맡기고-검토하기)로 검토합니다. [Prettier](https://prettier.io/docs/configuration.html#editorconfig)는 [기존 LF 설정](../.editorconfig)을 유지합니다. [Tailwind 클래스 정렬](https://tailwindcss.com/blog/automatic-class-sorting-with-prettier)을 쓰면 [정렬 플러그인을 마지막에](https://github.com/tailwindlabs/prettier-plugin-tailwindcss#compatibility-with-other-prettier-plugins) 둡니다. |
| 웹 의존성 갱신 | [Browserslist DB 갱신](https://github.com/browserslist/update-db#why-you-need-to-call-it-regularly)은 지원 브라우저 자료, [npm-check-updates](https://github.com/raineorshine/npm-check-updates#config-file)는 패키지 버전을 다룹니다. 두 변경을 구분해 잠금 파일과 테스트를 검토합니다. |
| 의존성 갱신을 자동으로 알릴 때 | [Renovate](https://docs.renovatebot.com/) 45.60을 파일을 바꾸지 않는 모드(`--platform=local`)로 돌려 봤습니다. 이 저장소의 의존성 108개를 찾았고 MuJoCo 4.2, NumPy 2.6과 Three.js 0.188처럼 새 버전이 나온 것을 가려냈습니다. 켜려면 GitHub Actions가 PR을 만들 수 있게 저장소 설정을 바꾸거나 앱을 설치해야 하므로 저장소 주인이 정합니다. MuJoCo, NumPy와 OpenCV는 [평가 결과](eval.md)가 버전에 따라 달라질 수 있어 자동 갱신에서 뺍니다. 직접 띄우는 [Community 서버](https://github.com/renovatebot/renovate#mend-renovate-community-self-hosted)는 늘 켜 둘 컴퓨터가 필요해서 이 크기의 저장소에는 맞지 않습니다. |
| 테스트가 지나간 줄을 볼 때 | 서비스 없이 `uv run --locked --with pytest-cov==7.1.0 pytest -q tests/unit --cov=robo_cleaner --cov-branch --cov-report=term-missing`으로 봅니다. 12월 30일에 로거, 설정과 모델 읽기는 100%이고 실행기는 0%입니다. 실행기는 [통합 테스트](tests.md)에서만 돌기 때문입니다. [Codecov](https://docs.codecov.com/docs/frequently-asked-questions-1#how-much-does-codecov-self-hosted-cost)를 직접 띄우는 것은 무료이지만 PostgreSQL, Redis와 파일 저장소가 필요합니다. 지나갔다고 잡아내는 것은 아니므로 [일부러 망가뜨려 보기](tests.md#일부러-망가뜨려-보기)를 먼저 합니다. 실행하면 생기는 `.coverage`는 커밋하지 않습니다. |
| 코드를 더 넓게 검사할 때 | 서버로 띄우는 SonarQube는 [돌려 보고 쓰지 않기로](#sonarqube를-지금-쓰지-않는-까닭) 했습니다. 보안 검사는 [CodeQL](#현재-저장소에서-쓰는-것)이 PR마다 합니다. |
| 웹 패키지가 여러 개로 늘 때 | [pnpm Workspaces](https://pnpm.io/workspaces) 적용 범위를 정하고 반복 빌드 비용이 크면 [Turborepo](https://turborepo.dev/docs/reference/telemetry#disable)를 검토합니다. 사용 통계를 끄는 방법은 [Next.js](https://nextjs.org/telemetry#how-do-i-opt-out)의 `NEXT_TELEMETRY_DISABLED=1`과 `turbo telemetry disable`입니다. 로봇의 사건 기록과 별개입니다. |
| OpenAPI 문서를 공유할 때 | [Spectral](https://stoplight.io/open-source/spectral)은 문서 규칙(6.17.1을 돌려 보니 규칙을 직접 적으면 JSON과 YAML도 검사하지만, 사건 기록 같은 JSON Lines는 배열로 바꿔야 읽습니다), [oasdiff](https://github.com/oasdiff/oasdiff)는 변경 전후의 호환성, [Schemathesis](https://pypi.org/project/schemathesis/)는 테스트 서버의 실제 응답을 확인합니다. 사진이 없을 때의 `null` 처리가 첫 비교 사례입니다. |
| 커밋 전 파일 검사 | [lint-staged](https://github.com/lint-staged/lint-staged#installation-and-setup)는 스테이징한 파일 검사용입니다. [Husky](https://github.com/typicode/husky)와 pre-commit을 같은 복제본에 중복 설치하지 않습니다. [pre-commit.ci](https://pre-commit.ci/#pricing)와 [MegaLinter](https://megalinter.io/latest/)는 기존 CI가 놓치는 검사부터 정합니다. 문서만 바꾸는 PR의 파일은 아무도 보지 않아서, [moveit_visual_tools의 설정](https://github.com/moveit/moveit_visual_tools/tree/ros2#linting-pre-commit)에서 고치지 않고 찾기만 하는 검사를 골라 넣었습니다. |
| 의존성 검사 확대 | [OSV-Scanner](https://google.github.io/osv-scanner/)는 소스 의존성의 알려진 취약점, [Socket CLI](https://docs.socket.dev/docs/socket-cli)는 새 패키지의 위험 신호를 검토할 후보입니다. 대부분의 명령에 계정의 토큰이 필요하고 의존성 파일의 내용을 Socket에 올리므로, 쓸지는 저장소 주인이 정합니다. 설치할 때만 막는 [Socket Firewall](https://docs.socket.dev/docs/socket-firewall-free)은 계정이 필요 없지만 사용 기록을 늘 보냅니다. 둘 다 돌려 보지 않았습니다. 현재 이미지 검사와 겹치는 결과를 구분합니다. |
| 배포 대상 변경 | 받는 쪽에서 요구하면 [SPDX](https://spdx.dev/) 형식을, 컨테이너 레지스트리에 직접 게시하면 [Cosign](https://docs.sigstore.dev/cosign/signing/signing_with_containers/) 서명을 검토합니다. |
| 버전 자동화 | 어느 숫자를 올릴지는 [정해 뒀습니다](release.md#다음-버전의-숫자). [semantic-release](https://semantic-release.gitbook.io/semantic-release)와 [bump-everywhere](https://github.com/undergroundwires/bump-everywhere#gitops)는 보류합니다. 문서 개정 번호, Python 패키지 버전, 정수형 `docker-lyrical-vN` 태그의 변경 시점이 서로 다릅니다. |

#### SonarQube를 지금 쓰지 않는 까닭

[SonarQube Community Build](https://docs.sonarsource.com/sonarqube-community-build/server-installation/introduction)는 코드를 읽고 결함, 보안 문제와 고치기 어려운 곳을 찾아 주는 서버입니다. 12월 31일에 26.12판을 Docker로 띄워 이 저장소의 코드 16,431줄과 테스트를 검사했습니다. 사용 통계를 끄고 작업하던 컴퓨터 안에서만 돌려 코드를 밖으로 보내지 않았습니다.

- **본 것 가운데 고칠 결함은 없었습니다.** 기본 규칙은 12건(Python 0, JavaScript 11, Dockerfile 1)을 찾았고, 하나씩 코드와 대조했습니다. 한글 낱말을 정렬하는 곳을 숫자 정렬의 실수로 보거나, 일부러 `type`을 적지 않은 찾기 단추를 잘못이라고 한 것들입니다. 규칙이 가장 많은 설정에서는 484건이 나왔고, 규칙마다 골라 대조했습니다. 216건은 테스트의 `assert`를 하나씩 나누라는 것이었습니다. 쓸 만한 것은 쓰지 않는 함수 인자 하나였습니다.
- **그대로 따르면 안 되는 것도 있었습니다.** 계산이 틀려 숫자가 아닌 값(NaN)이 나와도 멈추도록 `if not error <= limit`이라고 쓴 곳이 있습니다. 그 가운데 9곳을 `error > limit`으로 바꾸라고 했는데, 바꾸면 NaN이 그대로 통과합니다.
- **서버를 켜 두어야 합니다.** 뜨는 데 1분 30초, 검사에 50–70초가 걸렸고 메모리를 3.2GB 썼습니다. 디스크의 10%가 비어 있지 않으면 뜨지 않습니다. 이번에는 그만큼 비어 있지 않아 데이터를 메모리에 두고 돌렸습니다. 함께 든 데이터베이스는 시험용이라 계속 쓰려면 PostgreSQL 같은 것을 따로 둡니다.
- **PR은 검사하지 못합니다.** 무료판은 `main` 하나만 보고, PR과 다른 브랜치는 [Developer Edition부터](https://www.sonarsource.com/blog/sonarqube-compare-editions/)입니다. 우리는 PR에서 고치므로 가장 필요한 때에 쓸 수 없습니다.
- 기본 설정은 익명 사용 통계를 Sonar에 보냅니다. `SONAR_TELEMETRY_ENABLE=false`로 끕니다. 지원한다고 적힌 Python은 [3.14까지](https://docs.sonarsource.com/sonarqube-community-build/analyzing-source-code/languages/python)이지만 이 저장소의 3.15 코드도 오류 없이 읽었습니다.

**편집기에서는 이미 쓸 수 있습니다.** [SonarQube for IDE](https://docs.sonarsource.com/sonarqube-for-vs-code/)는 서버 없이 고치는 파일을 검사하고 무료입니다. [권장 확장](../.vscode/extensions.json)에 들어 있습니다.

### 화면 도구 다섯 가지를 검토한 결과

12월 29일에 공식 문서와 npm의 최신 버전으로 확인했습니다. 비교 화면은 Three.js와 MuJoCo WebAssembly로 그리고 있어 거기에 더할 것은 없었습니다. 같은 날 react-three-rapier로 [소개 Scene](web_pages.md#소개-scene)을, D3와 CodeMirror로 [평가 화면](web_pages.md#평가-화면)을, 12월 30일에는 xterm.js로 [실행 로그](web_pages.md#실행-로그)를 따로 만들었습니다. 남은 Babylon.js는 아래 계기가 생기면 적힌 것부터 확인합니다.

| 도구 | 맡길 수 있는 일 | 지금의 판단 | 다시 볼 계기와 먼저 확인할 것 |
| --- | --- | --- | --- |
| [xterm.js](https://xtermjs.org/) 6.0 | 실행 중인 명령의 출력을 색까지 그대로 보여 주는 터미널 화면 | **[실행 로그](web_pages.md#실행-로그)에 넣었습니다.** `disableStdin`으로 읽기만 하고, 개발 서버가 새로 적힌 줄을 한 방향으로 보냅니다. 셸은 연결하지 않았습니다. | 명령의 입력까지 받을 때입니다. 그 PC에서 명령을 실행하게 하는 셈이므로 로그인과 `wss`, 허용할 명령부터 정합니다. |
| [react-three-rapier](https://github.com/pmndrs/react-three-rapier) 2.2 | React Three Fiber로 만든 Scene에 물리를 더하기 | **[소개 Scene](web_pages.md#소개-scene)에 넣었습니다.** 방문자가 떨어뜨린 상자를 여기서 계산합니다. 같은 순간에서 떨어뜨린 상자도 [엔진에 따라 다른 곳에 멈추므로](#물리-엔진을-바꾸면-결과가-달라지는지) 비교 화면은 MuJoCo가 기록한 자세만 재생합니다. | 기록을 보여 주는 화면에는 쓰지 않습니다. 브라우저에서 다시 계산할 일이 생기면 이미 쓰는 MuJoCo WebAssembly의 `mj_step`부터 봅니다. |
| [Babylon.js](https://www.babylonjs.com/) 9 | 3D 화면, 헤드셋(WebXR), Scene 검사 도구 | 같은 일을 하는 Three.js를 이미 씁니다. 3D 엔진은 하나만 둡니다. | 헤드셋으로 볼 때입니다. 기본 좌표계가 왼손이므로 `useRightHandedSystem`을 먼저 켜고, 비교 화면의 표본으로 손끝과 상자의 위치를 대조합니다. |
| [CodeMirror](https://codemirror.net/) 6 | 브라우저에서 설정이나 기록을 읽고 고치는 편집기 | **[평가 화면](web_pages.md#평가-화면)에 넣었습니다.** 30회 평가마다 그때의 [설정 파일](../config/robo_cleaner.toml)을 읽기만 합니다. TOML 문법은 예전 방식의 묶음(`@codemirror/legacy-modes`)에 있습니다. 설정은 저장소의 파일로 고치고 PR로 검토합니다. | 화면에서 설정을 고치게 할 때입니다. 저장하기 전에 서버에서 판정 기준을 다시 검사합니다. |
| [D3](https://d3js.org/) 7.9 | 축척, 선과 선택 영역을 조합해 그래프를 직접 만들기 | **[평가 화면](web_pages.md#평가-화면)에 넣었습니다.** 배치를 눌러 고르는 그림은 정해진 그래프로 만들 수 없습니다. 문서의 그림은 Python이 SVG로 만들고, 비교 화면의 시계열은 [Observable Plot](#관제에-쓸-도구를-더-검토한-결과)으로 그립니다. | 숫자를 자리로 바꾸는 일과 가까운 점 찾기만 맡깁니다. 요소를 만들고 지우는 일은 React가 합니다. |

다섯 가지 모두 넣을 때는 정확한 버전을 잠금 파일에 적고, 화면의 흐름을 [Playwright](#에이전트로-화면-열어-보기)로 확인한 뒤 합칩니다.

### 관제에 쓸 도구를 더 검토한 결과

12월 29일에 공식 문서와 배포된 패키지로 확인했습니다. 비교 화면에는 Observable Plot을, 12월 30일에 만든 PC 전용 [설정 비교](web_pages.md#설정-비교)에는 Monaco Editor를 넣었습니다. 나머지는 넣지 않았습니다. 비교 화면은 한 시각의 접촉 수만 글자로 보여 줘서, 두 에피소드가 언제 갈렸는지 보려면 시각을 옮겨 가며 찾아야 했습니다.

| 도구 | 맡길 수 있는 일 | 지금의 판단 | 다시 볼 계기와 먼저 확인할 것 |
| --- | --- | --- | --- |
| [Observable Plot](https://observablehq.github.io/plot/getting-started) 0.6 | 표본을 몇 줄로 시간축 그래프에 그리기 | **[비교 화면](#두-에피소드의-운반-비교하기)에 넣었습니다.** React 없이 Plot과 D3 파일 두 개로 그려지고, 인터넷이 없어도 됩니다. | React로 관제 화면을 만들 때 [TanStack Charts](#웹-관제를-시작할-때)와 같은 기록으로 비교해 하나만 남깁니다. Plot의 설명 상자(`Plot.tip`)는 휴대폰에서 앞서 누른 시각이 남아 직접 그렸으므로, 이 점도 비교합니다. |
| [CVAT](https://docs.cvat.ai/) 2.87 | 사진에 상자, 점과 영역의 정답을 표시하기 | 시뮬레이션은 정답을 이미 알고, 마커는 번호를 스스로 알려 줍니다. | 실물 사진으로 [마커 없는 검출기](roadmap.md#4단계-육면체가-아닌-물건)를 평가하거나 학습할 때입니다. 집이나 작업실이 찍힌 사진은 밖에 올리지 않도록 Docker로 직접 띄웁니다. 브라우저는 Chrome만 지원합니다. |
| [CloudCompare](https://www.cloudcompare.org/) 2.14 | 스캔한 Point Cloud와 CAD 모델의 차이를 재기 | 카메라 한 대로는 Point Cloud가 생기지 않습니다. 물건의 자리는 [마커로 구합니다](vision.md). | 출력한 집게나 수납장을 스캔해 [모델](../models/README.md)과 맞출 때입니다. 사진에서 Point Cloud를 만들지는 않으므로 그 일을 할 도구부터 정합니다. 문서에 거리의 단위가 없으므로 저장소의 STL(m)과 스캔의 단위를 먼저 맞춥니다. |
| [perception_open3d](https://github.com/ros-perception/perception_open3d) 0.1 | ROS 2의 Point Cloud, 영상과 카메라 정보를 Open3D의 형식으로 바꾸고 되돌리기(C++) | 고정한 카메라 한 대에는 깊이가 없어서 바꿀 Point Cloud도 없습니다. | 깊이를 재는 센서를 로봇에 달 때입니다([5단계](roadmap.md#5단계-바퀴와-충전)). [ROS 색인](https://index.ros.org/r/perception_open3d/#lyrical)에는 Lyrical용이 있다고 나오지만 apt 저장소에는 Open3D 라이브러리(`ros-lyrical-open3d-vendor`, 설치하면 약 850MB)만 있습니다. 변환 패키지는 소스로 빌드해야 합니다. [Open3D의 Python 패키지](https://pypi.org/project/open3d/)는 3.14까지여서 이 저장소의 3.15에는 설치되지 않습니다. PCL로 충분하면 `ros-lyrical-pcl-ros`를 apt로 받습니다. |
| [Monaco Editor](https://microsoft.github.io/monaco-editor/) 0.58 | VS Code의 편집기로 고치고 두 판을 나란히 비교하기 | **[설정 비교](web_pages.md#설정-비교)에 넣었습니다.** 30회 평가를 돌린 [설정 파일](../config/robo_cleaner.toml) 두 개를 나란히 놓고 읽기만 합니다. 휴대폰 브라우저를 지원하지 않아 PC에서만 엽니다. TOML 문법은 없어서 필요한 만큼 적었습니다. | JSON을 스키마로 검사하며 고칠 때입니다. 한 파일을 읽는 일은 휴대폰에서도 되는 [CodeMirror](#화면-도구-다섯-가지를-검토한-결과)가 맡습니다. 관제 화면은 좁은 화면에서도 봐야 하므로 Monaco Editor를 쓰지 않습니다. |
| [MoveIt Visual Tools](https://github.com/moveit/moveit_visual_tools/tree/ros2) 4.2 | RViz에 글자와 계획한 경로를 띄우고, **Next** 단추를 누를 때까지 프로그램을 멈추기 | 필요한 표시는 [지금의 재생에 이미 있습니다](#moveit-안내와-지금의-재생-비교). 안내와 README는 C++만 다루고, MoveIt의 로봇 모델(URDF와 SRDF)과 계획 그룹이 있어야 합니다. 이 저장소의 SO-101은 MJCF이고 경로를 직접 계산합니다. | 실물 팔의 경로를 MoveIt 2로 계획할 때입니다. README에는 소스 빌드만 있지만 Lyrical의 apt 저장소에 `ros-lyrical-moveit-visual-tools`가 있습니다. **Next** 단추만 필요하면 MoveIt 없이 `ros-lyrical-rviz-visual-tools`로 됩니다. |
| [CesiumJS](https://cesium.com/use-cases/digital-twins/) 1.148 | 지구본 위에 지형, 건물과 현장을 놓기 | 지금의 작업 공간은 책상 하나이고 지도 좌표가 없습니다. 3D 화면은 Three.js로 그립니다. | 여러 건물의 로봇을 지도에서 고를 때입니다. 기본으로 주는 지형과 건물을 쓰려면 Cesium ion 계정의 토큰이 필요합니다. |
| [MSW](https://mswjs.io/guides/integrations/vitest) 3.0과 Vitest 5.1 | 브라우저가 보낸 요청을 가로채 꾸민 응답을 주기. SSE와 WebSocket도 됩니다 | 화면이 받는 것은 저장한 파일과 개발 서버가 보내는 사건뿐입니다. 파일은 Playwright의 `page.route()`로 바꾸고, 사건은 개발 서버를 실제로 띄워 [끊겼다 이어지는 것까지](web_pages.md#실행하는-동안-보기) 확인합니다. | 화면의 부품 하나만 Vitest로 검사하거나, 관제 서버의 사건이 늦고 뒤섞이는 순서를 꾸며야 할 때입니다. 안내한 방법은 Vitest Browser Mode 전용입니다. |
| [Playwright Python](https://playwright.dev/python/docs/intro) 1.66 | pytest에서 브라우저를 열기 | **[실제 실행과 실행 로그의 대조](web_pages.md#실행-로그에서-확인한-것)에 씁니다.** 로봇을 돌리고 남은 사건을 읽는 일이 Python이라서 테스트 하나로 끝까지 볼 수 있습니다. 화면만 보는 테스트는 JavaScript로 계속 씁니다. | 화면과 로봇을 함께 돌려야 볼 수 있는 것이 더 생길 때입니다. 두 언어의 Playwright를 같은 버전으로 두어야 같은 브라우저를 씁니다. |
| [viser](https://viser.studio/main/) 1.1과 [mjviser](https://pypi.org/project/mjviser/) 0.0 | Python만으로 브라우저에 3D 화면과 단추를 띄우기 | **[한 에피소드를 파일 하나로 만드는 데](#한-에피소드를-파일-하나로-만들기) 넣었습니다.** 실행 중인 에피소드를 보여 주는 것도 해 봤습니다. PC와 휴대폰 크기의 두 화면이 같은 자세를 봤고, 기다리지 않고 돌린 에피소드가 2.6–3.0초에서 3.3–4.8초로 길어졌습니다. | 웹에서 로봇을 움직일 때입니다([2-2단계](roadmap.md#2-2단계-웹에서-제어하기)). 따로 정하지 않으면 같은 네트워크의 누구나 접속할 수 있고 로그인이 없습니다. 접속한 페이지가 어느 사이트의 것인지도 확인하지 않습니다. 한 화면에서 고른 설정은 다른 화면에서도 바뀝니다. |
| [MuJoCo Studio](https://pypi.org/project/mujoco-studio/) 4.1의 웹 화면 | 실행 중인 시뮬레이션을 브라우저에서 보고 만지기. MuJoCo 4.1.0과 함께 이미 설치됩니다 | 넣지 않았습니다. viser를 살피다가 알게 되어 소스만 읽었습니다. 단추와 글자를 그림으로 보내므로 화면 낭독기와 브라우저 테스트가 읽지 못합니다. | 웹에서 로봇을 움직일 때입니다. `private`을 켜면 같은 컴퓨터에서만 접속합니다. 한 화면만 조종하고 나머지는 보기만 하므로 [누구나 멈출 수 있어야 한다는 조건](roadmap.md#2-2단계-웹에서-제어하기)에 맞지 않습니다. 접속한 페이지가 어느 사이트의 것인지도 확인하지 않습니다. |
| [drei](https://drei.docs.pmnd.rs/getting-started/introduction) 10.7 | React Three Fiber에서 시점 조작, 글자와 그림자를 미리 만든 부품으로 쓰기 | 넣지 않았습니다. 작은 화면을 두 가지로 만들어 보니 시점 조작이 열 줄에서 한 줄로 줄고, 설치하는 패키지는 42개 늘었습니다. [소개 Scene](web_pages.md#소개-scene)에 필요한 것은 이미 다 있습니다. | 그림자, 배경과 여러 시점처럼 직접 만들기 어려운 것이 필요할 때입니다. 압축한 모델과 배경 그림은 인터넷에서 받으므로 파일을 저장소에 두게 고칩니다. |
| [noVNC](https://github.com/novnc/noVNC) 1.7 | 프로그램의 창을 브라우저에서 보고 만지기 | 넣지 않았습니다. RViz 2의 창을 웹에서 보는 후보입니다. | RViz 2를 웹에서 볼 때입니다([2-2단계](roadmap.md#2-2단계-웹에서-제어하기)). VNC 서버와 [websockify](https://github.com/novnc/websockify)가 함께 필요합니다. websockify는 포트만 적으면 이 PC의 모든 주소에서 듣습니다. 다른 기기가 붙지 못하게 `127.0.0.1:6080`처럼 적습니다. 창을 통째로 조종하게 되므로 보기만 할 때는 `view_only`를 켭니다. |
| [libvirt](https://libvirt.org/)와 [SPICE](https://www.spice-space.org/) | 가상 머신을 만들고 그 화면을 멀리서 보기 | 쓸 곳이 없습니다. 이 프로젝트는 [컨테이너](../docker/README.md)로 돌리고 가상 머신은 쓰지 않습니다. | 데스크톱이 든 가상 머신을 나눠 줄 때입니다. |
| [Zenoh](https://github.com/eclipse-zenoh/zenoh#language-support) 1.10 | 여러 컴퓨터의 프로그램끼리 자료를 주고받기. ROS 2의 통신(DDS)을 대신할 수도 있습니다 | 넣지 않았습니다. [2-2단계](roadmap.md#2-2단계-웹에서-제어하기)의 첫 화면은 브라우저와 MuJoCo가 한 PC에 있고, 브라우저는 Zenoh에 바로 붙지 못합니다. [까닭을 아래에 적었습니다](#zenoh를-지금-쓰지-않는-까닭). | ROS 2 작업 노드를 두 컴퓨터로 나누고 그 사이가 Wi-Fi일 때입니다. [ROS 색인](https://index.ros.org/p/rmw_zenoh_cpp/)에 Lyrical용 `rmw_zenoh_cpp` 0.10이 있습니다. 같은 Wi-Fi에서 DDS와 함께 재고 고릅니다. |
| [OpenSearch의 에이전트 스킬](https://github.com/opensearch-project/opensearch-agent-skills)과 [MCP 서버](https://docs.opensearch.org/latest/ai-agent-integrations/mcp-server/index/) 0.12 | 검색 서버에 모은 로그를 에이전트가 찾고 묶기. 자주 나오는 오류, 평소와 다른 값과 느린 구간 | 넣지 않았습니다. 지금의 로그는 파일 하나이고, 서버 없이 [명령 한 줄](#opensearch를-지금-쓰지-않는-까닭)로 까닭과 단계별로 셉니다. | 여러 PC나 로봇의 로그를 한곳에 모으거나, ROS 2 노드마다 나뉜 로그를 시각으로 이어 볼 때입니다. |
| [Stately의 스킬](https://stately.ai/docs/skills)과 [MCP 서버](https://stately.ai/docs/packages/mcp#free-and-pro) | 코드에 숨은 상태 머신을 찾아 그리고, 빠져나갈 길이 없는 상태를 찾기 | 넣지 않았습니다. 로봇의 상태 머신은 [표](behavior.md)와 Python으로 적혀 있는데, 안내는 JavaScript의 XState만 다룹니다. 원격 서버는 로그인이 필요하고, 그린 흐름을 Stately의 계정에 저장합니다. 저장한 흐름을 고치거나 비공개로 두는 것은 유료입니다. | [웹 제어](web_pages.md#웹-제어)의 상태가 늘어 XState로 옮길 때입니다. 프로젝트 안에 파일로 저장하는 로컬 서버부터 봅니다. |
| [Oxfmt](https://oxc.rs/docs/guide/usage/formatter.html) 0.85 | JavaScript의 줄바꿈과 띄어쓰기를 맞추기 | 넣지 않았습니다. 돌려 보니 웹 코드 62개 파일 가운데 58개를 고쳐 5,500줄이 늘었습니다. 뜻은 그대로인데 이력과 리뷰에서 볼 것만 많아집니다. | 여러 사람이 웹 코드를 고치기 시작할 때입니다. 서식만 바꾸는 PR을 먼저 따로 냅니다. |
| [Knip](https://github.com/webpro-nl/knip#coding-agents) 6.59와 [MCP 서버](https://knip.dev/blog/for-editors-and-agents#mcp-server) | 아무도 쓰지 않는 파일, 내보내기와 의존성 찾기 | 넣지 않았습니다. 한 번 돌려 보니 웹 화면에는 지울 것이 없었습니다. 비교 화면에서는 서버가 다른 폴더의 파일을 이어 주는 것을 몰라서 멀쩡한 것까지 알렸습니다. | 화면이나 의존성을 여럿 지운 뒤에 `npx`로 한 번 돌립니다. MCP 서버는 설정을 도와주는 것이라 그때도 없어도 됩니다. |
| [Triton Inference Server](https://github.com/triton-inference-server) 2.76 | 학습한 모델을 서버로 띄워 여러 프로그램에 답하기 | 넣지 않았습니다. [보정 신경망](../models/correction/README.md)은 숫자 7,813개이고 로봇의 프로그램 안에서 0.01ms도 안 되어 답합니다. 서버로 옮기면 느려지고, 연결이 끊겼을 때 멈추는 방법도 따로 만들어야 합니다. | 큰 검출기 하나를 여러 로봇이 나눠 쓸 때입니다. 그래픽 카드가 없어도 돌지만, 앞으로의 지원은 [개발사의 안내](https://github.com/triton-inference-server)부터 확인합니다. |
| [FastAPI의 OpenAPI 문서](https://fastapi.tiangolo.com/tutorial/first-steps/#openapi) 0.170 | 서버가 받는 명령과 답을 코드에서 뽑아, 다른 프로그램이 읽을 문서로 만들기 | [웹 제어](web_pages.md#웹-제어)에는 넣지 않았습니다. 같은 제어를 FastAPI로 옮겨 보니 Python 3.15에서 돌고, 멈추기를 누르면 0.5초 안에 멈췄습니다. 그러나 기본 설정에서는 서버를 끌 때 팔이 3초쯤 더 움직였습니다. 어느 페이지에서 온 명령인지, 누가 움직이는 중인지, 멈추기 전에 보낸 명령인지 보는 코드는 그대로 직접 써야 했습니다. 패키지는 14개 늘고, 명령을 읽을 프로그램은 우리 화면 하나뿐입니다. [자세한 결과](#웹-제어를-fastapi로-옮겨-본-결과) | ROS 2 작업 노드처럼 다른 프로그램이 명령을 보낼 때입니다. 서버는 그대로 두고 명령의 문서부터 적습니다. 저장한 기록의 [조회 서버](#웹-관제를-시작할-때)는 계획대로 FastAPI로 만듭니다. |
| [Next.js](https://nextjs.org/docs)와 [에이전트용 스킬](https://www.skills.sh/vercel/next.js), [MCP 서버](https://nextjs.org/docs/app/guides/mcp) | 서버가 함께 있는 React 화면을 만들고, 에이전트가 그 버전의 문서와 개발 서버의 오류를 읽기 | 아직 넣지 않았습니다. 저장한 기록을 보는 [지금의 화면](web_pages.md)은 서버 없이 열리는 파일입니다. 실행 중인 에피소드를 이어 보는 일은 Vite의 개발 서버가, 웹 제어는 [로봇을 움직이는 프로그램](../scripts/web_control.py)이 맡고 있어 지금은 이것으로 충분합니다. 새로 나온 기능 가운데 브라우저의 오류를 터미널에 적기와 개발 서버를 하나만 켜기는 [지금 쓰는 Vite에도 있습니다](#현재-저장소에서-쓰는-것). | 저장한 기록을 서버에서 [조회하는 화면](#웹-관제를-시작할-때)을 만들 때입니다. [그때 할 일](#nextjs로-시작할-때)을 적어 뒀습니다. |
| [ONNX의 에이전트 지침](https://github.com/onnx/onnx/blob/main/CLAUDE.md) | 모든 에이전트가 읽는 지침 하나와, 필요할 때만 읽는 절차([.agents/skills](https://github.com/onnx/onnx/tree/main/.agents/skills))를 나누기 | 아직 나누지 않았습니다. 우리 [작업 지침](../AGENTS.md)은 29,949바이트이고, 지침을 [합쳐서 32KiB까지만](https://learn.chatgpt.com/docs/agent-configuration/agents-md) 읽는 에이전트가 있습니다. 그 가운데 31%가 PC의 자동 동기화라 그것부터 옮기면 넉넉해집니다. | 팀이 나누기로 정할 때입니다. `.agents/skills`를 찾지 않는 에이전트도 있으므로 언제 무엇을 읽을지는 작업 지침의 표에 적습니다. ONNX처럼 파일을 링크로 잇는 방법은 쓰지 않습니다. Windows의 Git은 설정에 따라 링크를 글자 한 줄로 받습니다. 꼭 지킬 규칙과 문서의 자리는 나눈 뒤에도 작업 지침에 남깁니다. [까닭](#nextjs로-시작할-때)은 아래에 적었습니다. |

- **Observable의 스킬**은 Observable 사이트의 에이전트에게 줄 지침을 적은 [노트북](https://observablehq.com/@observablehq/skills)입니다. 저장소에서 일하는 에이전트에게는 [작업 지침](../AGENTS.md)이 그 일을 합니다. [11월 13일 배포](https://observablehq.com/@observablehq/release-notes-2026-11-13)는 노트북의 이전 판 보기와 새 채팅에 스킬을 붙이는 주소(`?skill=`)를 더했고, Plot의 변경은 적혀 있지 않습니다. 결과를 Observable 노트북으로 공개할 때 다시 봅니다.
- CVAT, CloudCompare, perception_open3d, MoveIt Visual Tools, CesiumJS, MSW, noVNC, libvirt와 SPICE는 설치해 보지 않았습니다. 12월 30일에는 perception_open3d와 MoveIt Visual Tools, 그리고 표에서 MSW부터 SPICE까지 확인했습니다. Zenoh부터 ONNX까지는 12월 31일에 봤습니다. OpenSearch, Stately, Triton과 Next.js도 설치해 보지 않았습니다. Oxfmt, Knip, websockify와 FastAPI는 저장소 밖에서 돌려 봤습니다. ONNX의 지침을 설명한 [DeepWiki 글](https://deepwiki.com/onnx/onnx/10.4-ai-agent-skills-and-instructions)은 요청이 많다는 답(429)만 와서 읽지 못했습니다.

#### Next.js로 시작할 때

[저장한 기록을 조회하는 화면](#웹-관제를-시작할-때)을 만들 때 할 일입니다. 12월 31일에 공식 안내를 읽고 적었고, 설치해 보지는 않았습니다. 버전이 바뀌면 안내부터 다시 봅니다.

1. **`web/` 아래에 폴더를 따로 만듭니다.** [16.2부터](https://nextjs.org/blog/next-16-2-ai#ai-ready-project-setup) 새 프로젝트를 만들면 `AGENTS.md`와, 그것을 읽으라는 한 줄짜리 `CLAUDE.md`가 함께 생깁니다. [16.5부터는](https://nextjs.org/docs/app/guides/ai-agents) `next dev`를 켤 때마다 `AGENTS.md`에서 표시해 둔 구역을 다시 적습니다. 그 구역은 고치지 말고 함께 커밋하고, 우리 규칙은 구역 밖에 적습니다. 저장소 루트의 [작업 지침](../AGENTS.md)에 섞이지 않는지 첫 실행에서 확인합니다.
2. **[사용 통계를 끕니다](https://nextjs.org/telemetry#how-do-i-opt-out).** PC마다 `npx next telemetry disable`을 한 번 실행하고, GitHub Actions와 Docker에는 `NEXT_TELEMETRY_DISABLED=1`을 넣습니다. 안내에 따르면 명령의 이름, 버전, CPU 수와 운영체제, 빌드에 걸린 시간과 페이지 수를 모읍니다. 환경 변수, 파일의 경로와 내용, 로그는 모으지 않는다고 합니다. `NEXT_TELEMETRY_DEBUG=1`로 실행하면 보내지 않고 무엇을 보낼지만 보여 줍니다.
3. **MCP 서버는 필요할 때만 켭니다.** [`next-devtools-mcp`](https://nextjs.org/docs/app/guides/mcp)는 개발 서버의 `/_next/mcp`에 붙어 오류, 로그와 페이지 목록을 읽습니다. 이 주소는 기본으로 열려 있으므로 개발 서버를 `127.0.0.1`에서만 켭니다. 안내의 `@latest` 대신 버전을 적고, [Playwright처럼](#에이전트로-화면-열어-보기) 저장소에 `.mcp.json`을 두지 않습니다.
4. **스킬은 그 일을 할 때만 받습니다.** 안내는 지식을 스킬이 아니라 함께 설치되는 `node_modules/next/dist/docs/`의 문서에서 읽으라고 합니다. [스킬 아홉 개](https://www.skills.sh/vercel/next.js)는 캐시를 바꾸거나 묶음을 줄이는 것 같은 절차입니다. 처음에는 화면을 고치고 확인하는 `next-dev-loop` 하나면 됩니다. skills.sh는 여러 사람이 올린 스킬을 모아 보여 주는 곳입니다. 명령으로 바로 받지 말고 내용을 먼저 읽습니다.
5. **목록에서 상세로 넘어갈 때 기다리게 되면 [즉시 이동](https://nextjs.org/docs/app/guides/instant-navigation#ai-workflow)을 씁니다.** `cacheComponents`와 `partialPrefetching`을 켜고, 링크를 눌렀을 때 바로 보여야 할 것을 `@next/playwright`의 `instant()`로 먼저 테스트합니다. 그 테스트가 실패하는 것을 본 뒤에 고칩니다.

[16.3의 개선](https://nextjs.org/blog/next-16-3-ai-improvements)은 위의 문서와 스킬, 고칠 방법을 함께 알려 주는 오류, 더 작아진 MCP 서버입니다. 문서 주소 끝에 `.md`를 붙이면 글만 볼 수도 있습니다.

**작업 지침을 나눌 때도 쓸모 있는 결과가 있습니다.** Next.js는 `AGENTS.md`에 문서의 자리를 적어 둔 것과 적지 않은 것을 [견줬습니다](https://nextjs.org/evals/agents-md)(12월 12일). 지금 재는 18가지 구성 가운데 10가지에서 성공한 과제가 7–18%p 늘었고 8가지는 같았습니다. 줄어든 것은 없습니다. 네 번 해서 한 번만 되어도 성공으로 셌고 Next.js의 과제만 봤으므로, 우리 저장소에서도 그만큼 나아진다는 뜻은 아닙니다. 그래도 꼭 지킬 규칙과 문서의 목록은 늘 읽는 지침에 남기고, 가끔 쓰는 절차만 따로 두는 쪽이 안전합니다.

#### Zenoh를 지금 쓰지 않는 까닭

[지원하는 언어](https://github.com/eclipse-zenoh/zenoh#language-support)와 [MQTT, Kafka, DDS와 비교한 글](https://zenoh.io/blog/2023-03-21-zenoh-vs-mqtt-kafka-dds/)을 읽고, Python 패키지(`eclipse-zenoh` 1.10.2)를 Linux 컴퓨터 한 대에서 돌려 봤습니다.

- **브라우저에는 중계 프로그램이 필요합니다.** Rust, C, C++, Python, Kotlin, Java와 Go는 바로 씁니다. [TypeScript판](https://github.com/eclipse-zenoh/zenoh-ts)은 `zenohd`나 `zenoh-bridge-remote-api`에 WebSocket으로 붙습니다. 그 안내에는 로그인도, 어느 사이트의 페이지가 접속했는지 가리는 방법도 없습니다. [명령을 받기 전에 정한 것](roadmap.md#2-2단계-웹에서-제어하기)을 지키려면 그 앞에 서버를 하나 더 두어야 합니다.
- **속도는 지금의 문제가 아닙니다.** 비교한 글에서 두 컴퓨터 사이의 지연은 Zenoh 13–41µs, DDS 37µs, MQTT 45µs, Kafka 81µs입니다. 가장 느린 Kafka도 멈추기의 한도인 0.5초에 견주면 6천분의 1이 안 됩니다. 우리가 한 컴퓨터 안에서 명령을 보내고 되돌려받으니 Zenoh는 0.045ms, HTTP는 0.109ms였습니다(1,000번의 중앙값). 비교한 글은 Zenoh를 만든 곳이 2023년에 0.7의 후보판으로 쟀고, Wi-Fi와 끊긴 연결, 보안은 다루지 않습니다.
- **연결이 살아 있다는 표시로 멈출 때를 정하면 늦습니다.** 상대 프로그램을 끄니 1ms 만에 알렸지만, 켜 둔 채 멎게 하니 기본 설정으로 8.5초가 걸렸습니다. 무엇으로 연결하든 로봇이 마지막 명령을 받은 때부터 직접 시간을 잽니다.
- **기본 설정은 열려 있습니다.** 모든 주소에서 접속을 받고 멀티캐스트로 주변의 프로그램을 찾습니다. 한 컴퓨터에서만 쓰려면 듣는 주소를 `127.0.0.1`로 바꾸고 찾기를 끕니다. IPv6가 없는 컴퓨터에서는 기본 설정으로 시작하지 못했습니다.

#### OpenSearch를 지금 쓰지 않는 까닭

에이전트 스킬은 에이전트에게 주는 지침이고, MCP 서버는 에이전트가 OpenSearch에 묻는 통로입니다. 로그는 OpenSearch에 따로 넣어야 합니다. 저장소의 스킬과 스크립트, MCP 서버의 문서를 읽었습니다.

**지금은 파일에 바로 묻는 편이 간단합니다.** 로봇이 어느 단계에서 왜 자주 멈추는지는 저장소 루트에서 아래 명령으로 셉니다. [DuckDB](https://duckdb.org/)가 파일을 읽기만 하고 끝나므로 켜 둘 서버가 없습니다.

```bash
uvx --from duckdb-cli==2.0.1 duckdb -c "select reason, stage, count(distinct episode_id) as episodes from 'logs/events.jsonl' where event = 'stopped' group by all order by episodes desc"
```

[12일차 평가](demo/day12/events.jsonl)의 30회에서는 `No empty bin`이 `SELECT`에서 3회로 가장 많습니다. 이 기록을 되풀이해 만든 10,020회(사건 127,588건, 26MB)도 0.5초 안팎에 셌습니다. 판정기만 찾은 실패는 `judged` 사건의 `fault_stage`에 있습니다. 한 에피소드를 자세히 볼 때는 [실행 로그](web_pages.md#실행-로그)를 씁니다.

- **서버를 켜 두어야 합니다.** 로그 분석 스킬은 켜져 있는 OpenSearch에 묻기만 합니다. [Docker 안내](https://docs.opensearch.org/latest/install-and-configure/install-opensearch/docker/)는 메모리를 4GB 이상 주라고 하고, [로그를 넣는 안내](https://docs.opensearch.org/latest/observing-your-data/log-ingestion/)는 Fluent Bit, Data Prepper와 Dashboards를 함께 띄웁니다.
- **로컬로 띄우는 스크립트는 그대로 쓰지 않습니다.** [기본값](https://github.com/opensearch-project/opensearch-agent-skills/blob/main/skills/opensearch-skills/scripts/start_opensearch.sh)이 로그인을 끄고 포트 9200과 9600을 모든 네트워크 주소로 엽니다. 같은 Wi-Fi의 누구나 읽고 지울 수 있습니다. 데이터를 둘 볼륨도 없어 다시 띄우면 사라집니다. 쓰려면 포트 앞에 `127.0.0.1:`을 붙이고 볼륨을 더합니다.
- **MCP 서버는 처음부터 지우는 일까지 합니다.** 기본으로 켜진 `GenericOpenSearchApiTool`이 모든 API를 부릅니다. `OPENSEARCH_SETTINGS_ALLOW_WRITE=false`로 쓰기를 끄고 필요한 도구만 켭니다.
- **스킬은 MCP 서버가 없으면 `.mcp.json` 같은 에이전트의 설정 파일에 스스로 적어 넣습니다.** 먼저 물어보라는 말은 없습니다. 써 볼 때는 다른 폴더에서 합니다.

#### 웹 제어를 FastAPI로 옮겨 본 결과

[웹 제어의 서버](../scripts/web_control.py)에서 요청을 받는 부분만 FastAPI 0.170.8과 uvicorn 0.58.0으로 바꾼 사본을 만들어 같은 요청을 보냈습니다. 로봇을 움직이고 멈추는 코드는 그대로 두었습니다.

| 본 것 | 지금(표준 라이브러리) | FastAPI 사본 |
| --- | --- | --- |
| 멈추기를 누르면 0.5초 안에 멈추는지 | 통과 | 통과 |
| 요청을 받는 코드 | 95줄 | 164줄 |
| 새로 설치하는 패키지 | 없음 | 14개, 11MB |
| 팔이 움직일 때 Ctrl+C | 그 자리에서 멈추고 0.5초 뒤에 끝남 | 안내에 나온 대로 만들면 열린 화면을 기다리느라 3초 가까이 더 움직임 |

- **안전에 필요한 검사는 대신해 주지 않습니다.** 들어 있는 기능(TrustedHostMiddleware, CORSMiddleware)만 켜고 다른 사이트의 주소(`Origin`)를 적은 명령을 보내니 그대로 실행했습니다. 브라우저가 먼저 물어보고 막아 주는 것에만 기대게 됩니다. 한 화면만 움직이게 하는 것과 멈추기 전에 보낸 명령을 버리는 것도 직접 써야 합니다.
- **OpenAPI 문서는 명령의 모양만 적습니다.** 한 화면만 움직일 수 있다는 규칙, 0.5초와 3초 같은 시간과 명령의 순서는 설명 글로만 남길 수 있습니다. WebSocket은 문서에 나오지 않습니다.
- **제어에 쓰게 되면 `/docs`, `/redoc`과 `/openapi.json`을 끕니다.** 두 화면은 [다른 사이트(cdn.jsdelivr.net)의 스크립트](https://github.com/fastapi/fastapi/blob/master/fastapi/openapi/docs.py)를 불러옵니다. 그 스크립트는 우리 서버의 주소에서 도므로 로봇을 움직일 수 있습니다. 종료할 때 기다리지 않게 `timeout_graceful_shutdown=0`도 줍니다.

#### 물리 엔진을 바꾸면 결과가 달라지는지

[운반 실패](#두-에피소드의-운반-비교하기)의 5.350초에서 상자의 위치와 속도를 꺼내고, 팔을 치운 채 3초 동안 떨어뜨렸습니다. Rapier는 react-three-rapier 2.2가 쓰는 0.19.2를 기본 설정으로 썼습니다. 크기, 질량과 마찰은 MuJoCo 모델에서 옮겼습니다.

| 물리 간격 | MuJoCo 4.1.0 | Rapier 0.19.2 | 멈춘 자리의 차이 |
| --- | --- | --- | ---: |
| 1/60초 · react-three-rapier의 기본값 | 받침 상자 위 | 받침 상자 위 | 3mm |
| 5ms · 이 프로젝트의 간격 | 받침 상자 위 | 받침 상자 위 | 3mm |
| 1ms | 받침 상자 위 | **책상 위** | 53mm |

MuJoCo는 간격을 바꾸거나 처음 속도를 5mm/s쯤 흔들어도 멈춘 자리가 축마다 2mm 안이었습니다. 어느 엔진이 실물에 가까운지는 이 실험으로 알 수 없습니다. 판정에 쓴 엔진과 다른 엔진으로 다시 계산한 화면을 기록으로 보여 주면 안 된다는 근거입니다.
