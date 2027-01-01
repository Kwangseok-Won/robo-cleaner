# 개발 이력 · 색 분류에서 빈 수납장 선택까지

16일차 · 개발 작성 · QA 검토 · 상태 작성 · v0.9 · 관련 R-02–R-06

[개발 기록](dev_log.md) · [로드맵](roadmap.md) · [요구사항](requirements.md) · [v0.9.1 릴리스 노트](release.md) · [최종 정리](final.md)

**2026년 11월 30일, 로봇팔 SO-101이 색이 다른 블록을 종류별 수납장에 나눠 담는 일로 시작했습니다.** 12월 24일에는 색을 잘못 고른 것과 잡다가 놓친 것을 구분하려고 색 분류를 범위에서 빼고, 단색 상자 하나부터 다시 시작했습니다. 목표가 빈 수납장 선택으로 바뀌면서 12월 28일에 색 분류와 그 판정 기준을 철회했습니다.

지금은 사진에서 읽은 수납장의 번호와 빈자리로 놓을 곳을 고릅니다. 12월 29일에 결함 다섯 건을 고친 v0.9.1은 고칠 때 쓰지 않은 배치 30회를 MuJoCo 시뮬레이션에서 모두 통과했습니다. v1.0은 [카메라 한 대와 흑백 A4 한 장으로 같은 일을 할 때](release.md#v10의-조건) 냅니다. 실물 로봇에서는 아직 실행하지 않았습니다.

**색으로 나누는 버전은 나온 적이 없습니다.** 12월 24일까지의 [로드맵](https://github.com/Kwangseok-Won/robo-cleaner/blob/aac11b2d2e98715865f2032f7ba605483a71b9de/docs/roadmap.md)에서는 색 분류가 들어 있던 1단계를 v1.0으로 내려고 했습니다. 색 분류를 뺀 뒤 빈 수납장을 고르는 코드를 12월 29일에 v1.0이라고 불렀다가, 12월 31일에 [v0.9.1](release.md)로 바꿔 불렀습니다. 문서에서 색 분류를 부르는 이름은 ‘색 분류 에피소드’이고 그때의 배치는 [Scene v0](scene.md#구성표)입니다. 에피소드는 정리를 시작해서 결과를 확인할 때까지 한 번 실행한 것입니다. 릴리스 목록의 `docker-lyrical-v1`은 실행 환경을 담은 첫 [Docker 이미지](../docker/README.md)입니다.

## 한눈에 보기

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 400, "rankSpacing": 18, "padding": 8, "diagramPadding": 4, "subGraphTitleMargin": {"top": 4, "bottom": 2}}}}%%
flowchart TD
    accTitle: 색 분류에서 빈 수납장 선택까지
    accDescr: 11월 30일에 색이 다른 블록을 나눠 담는 목표로 시작했습니다. 12월 24일에 색 분류를 빼고 단색 상자로 다시 시작했고 12월 28일에 색 분류를 철회했습니다. 12월 29일에 결함을 고쳐 지금의 v0.9.1이 됐습니다.
    subgraph OLD["처음 목표 · 색 분류"]
        A["<b>11월 30일</b> · 색이 다른 블록으로 시작"]
        B["<b>12월 16일</b> · 자리를 아는 블록 한 개를 옮김"]
        C["<b>12월 22일</b> · 카메라로 블록을 찾아 집음"]
        A --> B --> C
    end
    subgraph NEW["바꾼 목표 · 빈 수납장 선택"]
        D["<b>12월 24일</b> · 색 분류를 빼고 단색 상자로"]
        E["<b>12월 26일</b> · 번호와 격자로 빈 곳을 고름"]
        X["<b>12월 28일</b> · 색 분류와 그 판정을 철회"]
        F["<b>12월 29일</b> · 30회 가운데 23회 통과"]
        G["<b>12월 29일</b> · 결함을 고쳐 30회 모두 통과"]
        H["<b>12월 30일</b> · 웹에서 눌러 보는 화면"]
        D --> E --> X --> F --> G --> H
    end
    OLD --> NEW
    classDef old fill:#fde8d7,stroke:#b4530a,color:#5a2600
    classDef new fill:#dff1ee,stroke:#0f766e,color:#0b3b38
    classDef gone fill:#ffffff,stroke:#b4530a,color:#5a2600,stroke-width:2px,stroke-dasharray:6 4
    class A,B,C old
    class D,E,F,G,H new
    class X gone
    style OLD fill:#fff7f0,stroke:#e0a878,color:#5a2600
    style NEW fill:#f4fbfa,stroke:#86c0b8,color:#0b3b38
    linkStyle default stroke:#76828e,stroke-width:2px
```

점선은 그만둔 일입니다. 평가에서 통과는 그 회에 [요구사항](requirements.md#빈-수납장-선택)을 모두 지켰다는 뜻입니다.

## 무엇이 언제 왜 바뀌었나

12월 30일 오전의 [PR #86](https://github.com/Kwangseok-Won/robo-cleaner/pull/86)까지 정리했습니다. 그 뒤의 일 가운데서는 개발 순서를 바꾼 [PR #99](https://github.com/Kwangseok-Won/robo-cleaner/pull/99)만 더했습니다. 날짜는 커밋한 날이고 한국 시간입니다. **일차는 수업의 순서라서 달력의 날짜와 다릅니다.** 12–16일차는 모두 12월 29일 하루에 커밋했습니다. 12월 24일과 26일, 16일차를 마친 뒤의 일에는 일차가 없습니다. 까닭은 그때의 기록에 적힌 것만 옮겼습니다.

### 색으로 나눠 담기 · 11월 30일–12월 16일

| 날&#8288;짜&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 바뀐 것과 까닭 |
| :--- | :--- |
| 11월 30일<br />1–2일차 | **흩어진 물건을 종류별로 정리하기로 했습니다.** 물건은 색이 다른 블록입니다. [처음의 팀 차터](https://github.com/Kwangseok-Won/robo-cleaner/blob/81edddbbc81b42f82a02694892e1ecf6d60434e9/docs/charter.md) · [처음의 문제 정의서](https://github.com/Kwangseok-Won/robo-cleaner/blob/81edddbbc81b42f82a02694892e1ecf6d60434e9/docs/problem.md)<br />까닭 · 펜이나 컵 같은 실제 물건과 비교해 블록을 골랐습니다. 교재의 예제가 블록이고 주제 선정 가이드라인도 단순한 도형을 허용합니다<br />이 차터는 색 구분을 둘째 묶음에 뒀고, 12월 14일에 1단계로 옮겼습니다([PR #1](https://github.com/Kwangseok-Won/robo-cleaner/pull/1)) |
| 12월 2–3일<br />3–4일차 | **색 규칙을 합격 기준으로 만들었습니다.** 4개 가운데 3개 이상을 색에 맞는 수납장에, 떨어뜨리지 않고 120초 안에 넣는 것입니다. 이 기준을 세는 [판정 함수](../tests/legacy/judge.py)와 블록 다섯 개, 수납장 두 개의 [Scene v0](../scenes/desk_v0.xml)를 만들었습니다. [그때의 요구사항](https://github.com/Kwangseok-Won/robo-cleaner/blob/7943cf9b97ec8222ade0c635eb54a8a5bc769ffb/docs/requirements.md)<br />까닭 · 교재의 결과와 바로 비교하려고 4개로 정했습니다. 닿지 않는 물건 하나는 건너뛸 수 있게 3개부터 합격입니다 |
| 12월 14–15일<br />5일차 | **SO-101을 책상에 고정해 쓰기로 했습니다.** 팔은 첫 차터에서 이미 정했습니다. 이때는 책상 위를 오가는 직교 로봇, 이동 바닥에 올린 팔과 [형태를 비교](concept.md#형태-후보-비교)했습니다. ROS 2와 MuJoCo를 담은 첫 [Docker 이미지](../docker/README.md)도 냈습니다. [PR #2](https://github.com/Kwangseok-Won/robo-cleaner/pull/2) · [PR #11](https://github.com/Kwangseok-Won/robo-cleaner/pull/11)<br />까닭 · “플랫폼을 SO-101로 정했고(D02, D07), Scene v0의 블록과 수납장이 이 팔이 닿는 거리 안에 있으며” [그때의 개념 설계서](https://github.com/Kwangseok-Won/robo-cleaner/blob/f9390856bfa79ceded1ac04178f2978faad498e3/docs/concept.md) |
| 12월 16일<br />6–9일차 | **처음으로 블록 한 개를 옮겼습니다.** 자리를 미리 아는 빨간 블록이고 [5.80초](mechanism.md#긴-블록-한-개를-옮긴-방법)가 걸렸습니다. 구동, 센서, 동작과 모듈의 설계도 이날 올렸습니다. [PR #13](https://github.com/Kwangseok-Won/robo-cleaner/pull/13)<br />까닭 · 5일차에는 거리만 비교했습니다. 집게가 아래를 향한 채 집을 수 있는지 확인해야 했습니다 |

### 카메라로 자리 찾기 · 12월 22–23일

| 날&#8288;짜&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 바뀐 것과 까닭 |
| :--- | :--- |
| 12월 22일<br />10일차 | **순서를 바꿔 카메라를 맨 앞에 뒀습니다.** 바퀴와 충전은 5단계로 미뤘습니다. 그날 밤 거리까지 재는 깊이 카메라도 고정한 일반 카메라 한 대로 바꿨습니다. [로드맵](roadmap.md#순서를-이렇게-정한-이유) · [PR #38](https://github.com/Kwangseok-Won/robo-cleaner/pull/38)<br />까닭 · 그때까지의 집기는 시뮬레이션의 배치 파일(Scene 파일)에 적힌 좌표로 움직였습니다. 현실에서는 알 수 없는 값입니다 |
| 12월 22–23일<br />10일차 | **폴더와 만드는 순서를 정했습니다.** 코드를 여섯 층으로 나누고 테스트와 명세를 코드보다 먼저 씁니다. [구조 대응표](structure.md) · [PR #37](https://github.com/Kwangseok-Won/robo-cleaner/pull/37) · [PR #42](https://github.com/Kwangseok-Won/robo-cleaner/pull/42)<br />까닭 · 10일차 교안의 표준 구조와 규칙에 맞췄습니다 |
| 12월 22–23일<br />10일차 | **카메라 한 대로 블록을 찾아 집었습니다.** 책상에 붙인 마커(번호를 흑백 무늬로 나타낸 정사각형 표식)로 사진마다 카메라의 자리를 다시 구하자, 22일 밤에 배치 20개에서 모두 집었습니다. Scene 파일에 적힌 카메라 자리를 쓰면 4개였습니다. 이 값은 23일 새벽에 다시 쟀습니다. [카메라 실험](vision.md#찾은-위치로-집히나) · [PR #38](https://github.com/Kwangseok-Won/robo-cleaner/pull/38)<br />까닭 · 물건뿐 아니라 카메라가 어디에 달렸는지도 재야 했습니다 |
| 12월 23일<br />10일차 | **30회 평가를 ROS 2 연결보다 먼저 하기로 했습니다.** [개발 계획](wbs.md#무엇이-끝나면-다음-작업을-시작하나) · [PR #44](https://github.com/Kwangseok-Won/robo-cleaner/pull/44)<br />까닭 · ROS 2에는 정한 일차가 없어 평가도 함께 밀릴 수 있었습니다 |

### 목표를 바꾼 닷새 · 12월 24–28일

| 날&#8288;짜&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 바뀐 것과 까닭 |
| :--- | :--- |
| **12월 24일** | **목표를 단색 상자 하나를 수납장 하나에 넣는 일로 좁혔습니다.** 색 분류는 범위에서 뺐습니다. 상자와 수납장은 색이 아니라 마커의 번호로 찾습니다. 색 분류의 판정 기준은 비교용으로 남겨 뒀다가 12월 28일에 함께 끝냈습니다. [첫 실험](pick_place.md) · [PR #48](https://github.com/Kwangseok-Won/robo-cleaner/pull/48)<br />까닭 · “색을 잘못 골랐을 때와 잡다가 놓쳤을 때를 구분하려고” [개발 기록](dev_log.md#12월-24일--목표를-집어-옮기기로-좁혔습니다) |
| 12월 24일 저녁 | **같은 상자로 다른 동작을 하나씩 해 봤습니다.** 쌓기, 굴리기, 손목 돌리기, 맨 위 상자만 옮기기, 공중에서 뒤집기와 탑 쌓기입니다. 책상도 [실제 탁자](setup.md#am7t-106mp-배치)의 크기로 바꿨습니다. [연습 순서](roadmap.md#쌓기와-회전) · [PR #49](https://github.com/Kwangseok-Won/robo-cleaner/pull/49)부터 [#54](https://github.com/Kwangseok-Won/robo-cleaner/pull/54)까지<br />까닭 · 한 번에 한 가지씩 조건을 더하면 어느 동작에서 오차가 생겼는지 구분하기 쉽습니다 |
| 12월 26일 | **수납장을 늘리고 빈 곳을 고르게 했습니다.** 번호는 테두리로 옮기고 바닥에는 흑백 격자 36칸을 깔았습니다. 모두 찼으면 집기 전에 멈춥니다. [빈 수납장 선택](multi_bin.md) · [PR #55](https://github.com/Kwangseok-Won/robo-cleaner/pull/55)<br />까닭 · 바닥에 붙인 번호는 이미 담긴 상자에 가려집니다 |
| 12월 26일 | **카메라를 상판 위 650mm에서 내려다보는 한 대로 정했습니다.** [조명과 카메라 수](bin_views.md#과제와-광량별-카메라-배치) · [PR #56](https://github.com/Kwangseok-Won/robo-cleaner/pull/56)<br />까닭 · 맞은편에서 비스듬히 보면 빈 수납장마다 36칸 가운데 6칸이 가렸습니다. 위에서는 모두 보였습니다 |
| **12월 28일**<br />11일차 준비 | **색 분류와 그 판정 기준을 철회했습니다.** 색으로 수납장을 고르던 코드와 설정을 지우고, 이전 판정 함수는 테스트 폴더로 옮겼습니다. 같은 PR에서 수납장의 표식을 하나씩 가리고 다시 찍어, 8번을 골랐다가 7번으로 바꾸고 끝내 집기 전에 멈추는 것까지 확인했습니다. [철회 기록](spec/judge.md) · [집기 전 세 번 촬영하기](multi_bin.md#집기-전-세-번-촬영하기) · [PR #63](https://github.com/Kwangseok-Won/robo-cleaner/pull/63)<br />까닭 · “목표가 빈 수납장 선택으로 바뀌어” [개발 기록](dev_log.md#12월-28일--색-분류-철회와-한-에피소드-안의-재판단) |
| 12월 28일<br />11일차 | **한 에피소드를 처음부터 끝까지 이었습니다.** 실행기, 공통 로그, ROS 2 판정 서비스와 성공·실패를 나란히 보는 웹 화면입니다. ROS 2는 여섯 노드 가운데 판정에 쓰는 세 개만 연결했습니다. [통합 기록](integration.md) · [PR #62](https://github.com/Kwangseok-Won/robo-cleaner/pull/62) · [PR #64](https://github.com/Kwangseok-Won/robo-cleaner/pull/64)<br />까닭 · 11일차 교안은 한 에피소드의 영상, 로그와 재현 조건을 요구합니다. 교안의 실행 방법이 저장소에 없었습니다 |

### 30회 평가와 결함 수정 · 12월 29일

| 날&#8288;짜&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 바뀐 것과 까닭 |
| :--- | :--- |
| 12월 29일<br />12일차 | **탑과 수납장의 자리를 조금씩 바꾸자 30회 가운데 23회만 통과했습니다.** 결함 여섯 건을 적었습니다. [30회 평가](eval.md) · [PR #67](https://github.com/Kwangseok-Won/robo-cleaner/pull/67)<br />까닭 · 11일차의 시드(배치를 정하는 번호)는 찬 수납장만 바꿔, 30회를 돌려도 같은 배치 셋이 되풀이됐습니다 |
| **12월 29일**<br />13일차 | **다섯 건을 고쳤습니다.** 그때는 v1.0이라고 불렀고 지금의 v0.9.1입니다. 같은 시드와 새 시드에서 각각 30회 모두 통과했습니다. 어두우면 멈추는 결함 D-04는 남겼습니다. [수정 기록](fixes.md) · [PR #69](https://github.com/Kwangseok-Won/robo-cleaner/pull/69)<br />까닭 · 심각도가 같으면 실패를 많이 낸 것부터 고쳤습니다. D-04는 잘못 놓는 대신 멈추므로 뒤에 뒀습니다 |
| 12월 29일<br />14일차 | **실물에서 생길 오차를 일부러 넣어 봤습니다.** 사진 잡음과 두 배 무거운 상자에는 30회 모두 버텼습니다. 팔의 모터(서보)가 실물을 어림한 값만큼 무르면 상자를 하나도 옮기지 못했습니다. [파일럿 제안](pilot.md) · [인수 테스트](uat.md) · [PR #70](https://github.com/Kwangseok-Won/robo-cleaner/pull/70) · [PR #74](https://github.com/Kwangseok-Won/robo-cleaner/pull/74)<br />까닭 · 30회 평가에서는 무게, 마찰, 사진 잡음과 관절 영점을 바꾸지 않았습니다 |
| 12월 29일<br />15–16일차 | **설치 안내와 운영 절차를 쓰고 하루 3회씩 7일 치를 돌렸습니다.** 5일째에 일부러 넣은 고장(렌즈의 지문)을 기록만으로 찾았습니다. 수납장용 마커도 [인쇄본](../static/bin_markers.pdf)으로 만들었습니다. [운영 절차](runbook.md) · [운영 리포트](ops_report.md) · [PR #71](https://github.com/Kwangseok-Won/robo-cleaner/pull/71) · [PR #72](https://github.com/Kwangseok-Won/robo-cleaner/pull/72) · [PR #76](https://github.com/Kwangseok-Won/robo-cleaner/pull/76)<br />까닭 · 만든 사람이 없어도 설치하고, 멈춘 까닭을 찾을 수 있어야 합니다 |

### 테스트 점검과 웹 화면 · 12월 29–30일

| 날&#8288;짜&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 바뀐 것과 까닭 |
| :--- | :--- |
| 12월 29일 밤–30일 | **통과하던 테스트를 다시 확인했습니다.** 코드를 일부러 망가뜨려 테스트가 잡는지 보고 빠진 확인을 더했습니다. 파일 검사도 모든 PR에서 돌립니다. [망가뜨려 보는 방법](tests.md#일부러-망가뜨려-보기) · [PR #79](https://github.com/Kwangseok-Won/robo-cleaner/pull/79) · [PR #81](https://github.com/Kwangseok-Won/robo-cleaner/pull/81) · [PR #82](https://github.com/Kwangseok-Won/robo-cleaner/pull/82) · [PR #86](https://github.com/Kwangseok-Won/robo-cleaner/pull/86)<br />까닭 · 처음부터 통과한 테스트는 무엇을 잡는지 알 수 없습니다. 문서만 바꾸는 PR에서는 커밋 메시지만 검사하고 있었습니다 |
| 12월 30일 | **브라우저에서 눌러 보는 화면을 만들었습니다.** 비교 화면에 시간 그래프를 넣고 소개 Scene과 배치마다 보는 평가 화면을 더했습니다. [웹 화면](web_pages.md) · [PR #83](https://github.com/Kwangseok-Won/robo-cleaner/pull/83) · [PR #84](https://github.com/Kwangseok-Won/robo-cleaner/pull/84) · [PR #85](https://github.com/Kwangseok-Won/robo-cleaner/pull/85)<br />시간 그래프의 까닭 · 비교 화면이 한 시각의 접촉 수만 보여 줘서, 두 에피소드가 언제 갈렸는지 시각을 옮겨 가며 찾아야 했습니다 |
| 12월 30일 | **웹 관제를 4단계에서 2단계로 올렸습니다.** 보기, 웹에서 제어, 휴대폰 알림으로 나누고 알림은 나중으로 미뤘습니다. 육면체가 아닌 물건은 4단계가 됐습니다. [로드맵](roadmap.md#2단계-웹-관제-모바일-원격제어와-알림) · [PR #99](https://github.com/Kwangseok-Won/robo-cleaner/pull/99)<br />까닭 · 팀 차터에서 먼저 바꾼 순서를 따랐습니다. 그 순서로 정한 까닭은 적혀 있지 않습니다 |
| 12월 31일 | **두 번째와 세 번째 카메라를 Galaxy S7 edge와 Galaxy Grand Max로 정했습니다.** 앞에서는 Galaxy S6 Active와 가정한 세 번째 카메라로 적었습니다. [카메라 비교](camera.md#어떤-카메라로-시작하나) · [PR #102](https://github.com/Kwangseok-Won/robo-cleaner/pull/102)<br />까닭 · 가지고 있는 기종은 S7 edge입니다. Grand Max에는 다른 운영체제를 깐 적이 없어 순정 카메라를 씁니다 |
| 12월 31일 | **무르고 헐겁고 밀리는 팔에서 버티는 방법을 견줬습니다.** 처짐을 재서 고치는 보정이 외란 여덟 가지를 함께 넣은 92회 가운데 10회를 80회로 늘렸습니다. 강화학습으로 배운 신경망을 더한 83회는 우연과 구별되지 않아 쓰지 않기로 권했습니다. 로봇이 기본으로 쓰지는 않고, `--control`로 골라 다시 해 볼 수 있습니다. [외란에 강한 제어](robust_control.md) · [PR #107](https://github.com/Kwangseok-Won/robo-cleaner/pull/107)<br />까닭 · 14일차에 지금의 프로그램이 팔의 오차에 약하다는 것을 알았습니다 |
| 12월 31일 | **브라우저에서 시뮬레이션의 로봇을 보고 멈추고 움직이게 했습니다.** 실행 로그에서 그때의 사진과 3D 자세를 함께 보고(2-1단계), 웹 제어 화면에서 시작하고 잠깐 멈추고 멈춥니다(2-2단계의 MuJoCo). [웹 화면](web_pages.md#웹-제어) · [PR #103](https://github.com/Kwangseok-Won/robo-cleaner/pull/103) · [PR #109](https://github.com/Kwangseok-Won/robo-cleaner/pull/109)<br />까닭 · 하루 앞서 웹 관제를 2단계로 올렸습니다. 화면은 부탁만 하고 로봇 쪽 프로그램이 정하게 해, 연결이 끊기거나 늦어도 로봇이 스스로 멈춥니다 |
| 12월 31일 | **마커와 바닥 격자 11장을 A4 한 장까지 줄일 수 있는지 쟀습니다.** 수납장 한 개와 상자 한 개부터 다섯 난이도로 나눴고, 시뮬레이션에서는 모두 됐습니다. 로봇에는 아직 넣지 않았습니다. [결과](fewer_marks.md) · [PR #100](https://github.com/Kwangseok-Won/robo-cleaner/pull/100)<br />까닭 · 물건마다 마커를 붙이면 실물에서 만들고 인쇄할 것이 많습니다 |
| 12월 31일 | **다음 버전의 숫자를 올리는 규칙을 정했습니다.** SemVer를 따르고, 아직 붙이지 않은 태그를 `v1.0`에서 `v1.0.0`으로 바꿨습니다. 실물에 쓸 PC에서 볼 것도 적었습니다. [다음 버전의 숫자](release.md#다음-버전의-숫자) · [PC에서 볼 것](env.md#실물까지-움직일-pc) · [PR #106](https://github.com/Kwangseok-Won/robo-cleaner/pull/106)<br />까닭 · 패키지는 1.0.0인데 태그는 숫자가 두 개뿐이었고, 무엇을 바꿨을 때 몇 번이 되는지 적혀 있지 않았습니다 |
| 12월 31일 | **v1.0의 조건을 정했습니다.** 카메라 한 대, 흑백으로 인쇄한 마커 한 장, 번호 없는 수납장과 단색 상자입니다. v1.0이라고 부르던 코드는 v0.9.1로 바꿔 부릅니다. [v1.0의 조건](release.md#v10의-조건) · [PR #112](https://github.com/Kwangseok-Won/robo-cleaner/pull/112)<br />까닭 · 지금은 물건마다 마커를 붙여야 합니다. 저장소 주인이 정했습니다 |
| 1월 1일 | **흑백 A4 한 장에 마커를 여러 개 인쇄할 수 있습니다.** 수직 지주에 단 S8+ 한 대와 마커 네 개를 [기본안](setup.md#수직-지주식-거치대)으로 삼았습니다. [한 대로 다시 잰 결과](fewer_marks.md#한-대로-다시-확인한-결과) · [PR #118](https://github.com/Kwangseok-Won/robo-cleaner/pull/118)<br />까닭 · 인쇄물은 한 장으로 유지하면서 마커 간격으로 카메라 자세를 구합니다. 종이와 팔 받침 사이의 거리는 따로 확인합니다. |

## 색 분류는 어디까지 했나

**블록 네 개를 색대로 나눠 담는 에피소드는 한 번도 실행하지 않았습니다.** 철회하기 직전의 [README](https://github.com/Kwangseok-Won/robo-cleaner/blob/4850ddfc19a79d37a41a5e6412e2616892f5fbd3/README.md)에는 네 개를 차례로 옮기는 제어기가 설계 단계이고 T-01–T-08을 아직 실행하지 않았다고 적혀 있습니다.

| 물&#8288;음&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 기록에 있는 답 |
| :--- | :--- |
| 실제로 옮긴 것 | 빨간 블록 한 개씩입니다. 자리를 미리 아는 [고정 배치](mechanism.md#긴-블록-한-개를-옮긴-방법), 카메라로 찾은 [배치 20개](vision.md#찾은-위치로-집히나)와 받침의 단단하기를 세 가지로 바꾼 [배치 60개](drive.md#실물-팔의-처짐과-흔들림)입니다 |
| 12월 24일에 뺀 까닭 | “색을 잘못 골랐을 때와 잡다가 놓쳤을 때를 구분하려고, 단색 상자 하나와 수납장 하나부터 시작합니다.” [개발 기록](dev_log.md#12월-24일--목표를-집어-옮기기로-좁혔습니다) |
| 12월 28일에 철회한 까닭 | “목표가 빈 수납장 선택으로 바뀌어 색 분류 에피소드와 그 판정 기준을 철회했습니다.” [개발 기록](dev_log.md#12월-28일--색-분류-철회와-한-에피소드-안의-재판단) |
| 함께 끝난 것 | 요구사항 R-01과 R-07, 테스트 T-01, T-02, T-08과 U-01, 파란 블록의 위험 S-05입니다. 요구사항과 테스트의 번호는 [다시 쓰지 않습니다](requirements.md#공통-요구사항과-검증) |
| 지금 색을 쓰는 곳 | 카메라의 [위치 오차](vision.md)를 잴 때 블록을 구분하는 데만 씁니다. 수납장을 고를 때는 쓰지 않습니다 |

## 그만둔 것과 까닭

만들었거나 계획했지만 지금은 쓰지 않는 것입니다. 따옴표 안은 기록을 그대로 옮긴 것입니다.

| 그&#8288;만&#8288;둔&nbsp;것&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; | 까닭, 대신 쓰는 것, 남은 곳 |
| :--- | :--- |
| **색 분류와 그 판정**<br />12월 24일 범위에서 뺌<br />12월 28일 철회 | 까닭 · “목표가 빈 수납장 선택으로 바뀌어” [개발 기록](dev_log.md#12월-28일--색-분류-철회와-한-에피소드-안의-재판단)<br />대신 · [번호와 빈자리](multi_bin.md#수납장-선택-3단계)로 고르기<br />남은 곳 · [판정 함수](../tests/legacy/judge.py)와 [테스트 9개](../tests/unit/test_judge.py), [Scene v0](../scenes/desk_v0.xml), [철회 기록](spec/judge.md) |
| **Scene 파일의 좌표로 집기**<br />12월 22일 | 까닭 · “현실에서는 쓸 수 없습니다.” [개발 기록](dev_log.md#개발하는-순서를-바꾸고-고정-카메라-한-대로-집을-수-있는지-먼저-확인하기)<br />대신 · 사진에서 구한 자리<br />남은 곳 · [첫 집기 실험](../scripts/pick_poc.py). 기구를 검사할 때만 돌리고, 움직이는 함수는 지금의 실험도 씁니다 |
| **깊이 카메라**<br />12월 22일 | 까닭 · “실물에서 쓸 수 없어 걷어 냈습니다.” [개발 기록](dev_log.md#개발하는-순서를-바꾸고-고정-카메라-한-대로-집을-수-있는지-먼저-확인하기)<br />대신 · 고정한 일반 카메라 한 대와 마커<br />남은 곳 · [첫 실험의 기록](https://github.com/Kwangseok-Won/robo-cleaner/blob/55f77129b1aa7aa702ac77303c796c0fbbd6a4ee/docs/vision.md)만 있고 지금 코드에는 없습니다 |
| **마커 카드로 한 번만 보정하기**<br />12월 22일 | 까닭 · “그 뒤에 카메라를 건드렸을 때 다시 틀립니다.” [개발 기록](dev_log.md#개발하는-순서를-바꾸고-고정-카메라-한-대로-집을-수-있는지-먼저-확인하기)<br />대신 · 찍을 때마다 책상 마커로 카메라의 자리 구하기<br />남은 곳 · 두 방법을 비교하는 [카메라 실험](../scripts/find_blocks.py) |
| **조금만 벌리는 첫 집기**<br />12월 24일 | 까닭 · 구한 위치가 움직이는 턱 쪽으로 4mm만 벗어나도 집게가 블록의 윗면을 눌렀습니다. “6일차의 집기로는 위치 오차 목표 5mm가 너무 큽니다.” [카메라 실험](vision.md#집기는-얼마나-틀려도-되나)<br />대신 · 집게를 더 벌리기. 0.50rad에서 0.70rad으로 늘렸습니다<br />남은 곳 · [첫 집기 실험](../scripts/pick_poc.py)과 두 집기의 [비교 측정](../scripts/pick_by_camera.py) |
| **수납장이 둘 이상일 때 바닥의 번호**<br />12월 26일 | 까닭 · “바닥 마커는 이미 담긴 상자에 가려집니다.” [개발 기록](dev_log.md#12월-26일--테두리-번호와-바닥-격자로-빈-수납장을-골랐습니다)<br />대신 · 테두리의 번호와 바닥의 격자<br />남은 곳 · 수납장이 하나인 실험은 지금도 바닥의 6번을 씁니다. [수납장에 넣기](pick_place.md) · [손목 회전](wrist_place.md) · [맨 위 상자](top_box.md) |
| **집게를 더 조이기, 덜 들어 올리기**<br />12월 29일 | 까닭 · 더 조이면 상자가 턱 사이에서 돌아갔고, 덜 들면 집게가 위 상자에 부딪혔습니다. [수정 기록](fixes.md#해-보고-되돌린-방법)<br />대신 · 밀리는 만큼 목표를 미리 옮기기, 손목이 한계에 닿으면 집게를 1° 기울이기<br />남은 곳 · 수정 기록의 글뿐입니다 |

- **미룬 것**은 그만둔 것과 다릅니다. 바퀴와 충전은 [5단계](roadmap.md#5단계-바퀴와-충전)로, 물체의 종류를 알아보는 검출기는 그때의 2단계인 [지금의 4단계](roadmap.md#4단계-육면체가-아닌-물건)로 미뤘습니다. 휴대폰 알림은 [2-3단계](roadmap.md#2-3단계-휴대폰으로-알리기)로 적어 두고 언제 할지 정하지 않았습니다.
- **자리만 옮긴 것**도 있습니다. 개인 자습서는 12월 21일에 [자습서 브랜치](https://github.com/Kwangseok-Won/robo-cleaner/tree/tutorials/robot-simulation/tutorials)로 옮겼습니다. 저마다 내려받던 로봇 모델은 12월 23일부터 [`models/`](../models/README.md)에 둡니다.
- 해 보거나 읽어 보고 넣지 않은 도구는 [관제 화면 검토](monitoring.md#관제에-쓸-도구를-더-검토한-결과)에 있습니다.

## 이 이력으로 알 수 없는 것

- **누가 정했는지는 적혀 있지 않습니다.** 색 분류를 뺀 PR #48과 철회한 PR #63에는 병합한 뒤의 코드 리뷰만 있고, 다른 방법과 비교한 기록도 없습니다.
- **색의 약점 때문에 철회했다는 기록은 없습니다.** 약점은 10일차에 쟀습니다. [같은 색 블록이 붙어 보이면](vision.md#물건은-어디에-있나) 윤곽이 합쳐졌고, [색이 다른 두 빛이 섞이면](vision.md#빛이-달라지면) 놓치는 것이 생겼습니다.
- **색과 번호를 같은 과제로 비교한 적은 없습니다.** 블록의 [수평 위치 오차](vision.md#한-대로-어디까지-되나)만 쟀습니다. 중앙값이 마커는 0.13mm, 색과 크기는 0.36mm였습니다.
- **실물로 확인한 것은 없습니다.** 여기에 적은 횟수와 시간은 모두 MuJoCo 시뮬레이션의 결과입니다. [실물 카메라의 사진](camera.md#이-결과만으로-알-수-없는-것)으로 잰 값도 아직 없습니다.
- **탁자의 크기를 바꾼 까닭은 적혀 있지 않습니다.** 12월 24일에 실제 제품의 크기로 바꿨다는 것만 알 수 있습니다.
- **태그를 붙인 버전이 아직 없습니다.** v0.9.1은 [PM의 승인](release.md#이번-버전)을 기다립니다.
- **일한 날과 커밋한 날은 다를 수 있습니다.** 6–9일차는 12월 16일 밤 23시 18분과 19분에 함께 커밋했습니다. 개발 기록의 제목 여섯 곳은 커밋한 날보다 하루 이릅니다.
