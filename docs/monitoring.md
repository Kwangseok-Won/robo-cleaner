# 관제 화면에서 에피소드 따라가기

11일차 준비 · 개발 작성 · QA 검토 · 상태 작성 · v0.1 · 관련 D04–D06, R-06 / T-07

[24초 데모](img/bin_demo.mp4) · [통합 실험](integration.md) · [관제 로드맵](roadmap.md#첫-화면을-만들-때) · [개발 도구와 배포](#개발-도구와-배포)

**왜 이번에는 8번으로 옮기지 않았나?** 같은 배치에서 6번만 채운 경우와 세 곳을 모두 채운 경우를 차례로 엽니다. 두 번째 기록에는 정지 사유와 그때의 입력 사진이 보입니다. 앞선 실행의 안착 사진은 첫 번째 ID를 다시 선택할 때만 나타나야 합니다.

## 지금 볼 수 있는 기록과 앞으로 연결할 경로

| 시점 | 자료가 가는 곳 | 확인할 수 있는 범위 |
| --- | --- | --- |
| 현재 · 직접 실행 | [MuJoCo 실험](../scripts/multi_bin.py) → 에피소드별 JSON과 사진 → [데모 자료](integration.md#시연-순서) | 한 에피소드의 입력과 최종 결과. 중간 동작 영상은 별도 녹화입니다. |
| 11일차 준비 · 제안 | 저장된 기록 → 읽기 전용 화면 | 완료한 사례를 비교합니다. 공통 로거와 ROS 2를 기다리지 않고 검토할 수 있습니다. |
| W04–W05 · 웹 연계안 | Python 코어 → 공통 로거 → 사건과 결과 → 조회 서버 | 어느 단계에서 왜 멈췄는지 추적합니다. 실시간 표시는 W05의 한 물건 실행과 사건 기록이 연결된 뒤 확인합니다. |
| W07–W08 · 계획 | ROS 2 → 공통 기록 또는 RViz 2 | 웹에서 사건·결과를 보고 RViz 2에서 영상과 좌표계를 대조합니다. [코어 평가](wbs.md#무엇이-끝나면-다음-작업을-시작하나)를 먼저 진행할 수 있습니다. |

아래는 [웹 관제](roadmap.md#첫-화면을-만들-때)를 시작할 때 검토할 데이터 흐름입니다. 점선은 ROS 2를 연결하기 전의 입력 경로입니다. 한 에피소드에서는 기록을 보내는 경로를 하나만 사용합니다.

```mermaid
flowchart TD
    A["MuJoCo · SO-101"] --> B["ROS 2"]
    A -.->|저장 파일 또는 Python 코어| C["사건 및 결과 기록"]
    B --> C
    B --> D["RViz 2 · 영상과 좌표계"]
    C --> E["FastAPI · 읽기 전용 조회"]
    E --> F["TanStack Query"]
    F --> G["TanStack Table 또는 AG Grid Community"]
    F --> H["TanStack Charts"]
    F --> P["사진과 정지 사유"]
    G --> I["Next.js · React · shadcn/ui"]
    H --> I
    P --> I
    I --> J["PC · 모바일 관제"]
```

표·그래프·사진은 같은 에피소드를 보여 주는 React 화면의 구성 요소입니다. RViz 2는 [ROS 2의 영상과 변환](architecture.md#ros-2-설계)을 직접 받습니다. 조회 서버가 끊겨도 로봇은 제어와 기록을 계속할 수 있게 분리합니다. 원격 조작과 알림은 후속 과제입니다.

## 화면에서 확인할 네 가지 경우

| 조건 | 보일 내용 | 잘못된 표시 |
| --- | --- | --- |
| [8번 안착](img/bin_demo_pass.png) | 7·8번 중 8번 선택, 8.30초, 같은 ID의 입력과 안착 사진 | 다른 에피소드의 사진이나 벽시계 경과 시간을 사용 |
| [만석 정지](img/bin_demo_stop.png) | `STOP`, 확인된 빈 수납장 없음, 안착 사진 없음 | 직전의 8번과 안착 사진을 유지 |
| [저조도](img/bin_demo_dim.png) | 별도 조명 실험의 입력 사진과 `No empty bin` | 정지 메시지만 보고 실제로 모두 찼다고 단정 |
| [두 번째 사진 저장 실패](../tests/integration/test_bin_episodes.py) | 기록을 쓸 수 있으면 `ERROR`와 사유. 기록 자체가 없으면 마지막 저장 완료 시각 | 과거 `PASS`를 방금 끝난 실행의 결과로 표시 |

### 조회와 화면 상태를 나누는 기준

1. **기록의 출처**는 [에피소드별 파일](multi_bin.md#에피소드별-기록)입니다. `latest.json`은 마지막 저장 완료본을 찾을 때만 씁니다. ID를 선택한 뒤에는 해당 폴더의 `episode.json`을 읽고, 그 안의 경로로 사진을 찾습니다. `photos.settled`가 비어 있으면 사진 칸을 비웁니다. `bin_views.py`는 사진과 콘솔 출력을 남기므로 수납 동작의 에피소드와 구분합니다.
2. **서버에서 읽은 값**은 [TanStack Query](https://tanstack.com/query/latest)가 관리합니다. 목록과 상세의 [조회 키](https://tanstack.com/query/latest/docs/framework/react/guides/query-keys)를 `["episodes", filters]`와 `["episode", id]`처럼 나눕니다. ID가 바뀌면 이전 사진을 즉시 지웁니다. [이전 응답을 임시로 보여 주는 기능](https://tanstack.com/query/latest/docs/framework/react/guides/paginated-queries)은 상세 사진에 쓰지 않습니다. 늦게 도착한 응답의 ID도 확인합니다.
3. **화면에서 고른 값**은 선택한 ID, 필터, 재생 위치입니다. 한 화면 안에서는 React 상태로 시작하고 여러 화면이 공유할 때 [Zustand와 Redux Toolkit](integration.md#zustand와-redux-toolkit)을 비교합니다. 조회 응답 전체를 두 곳에 저장하지 않습니다.
4. **시간 축**은 시뮬레이션 초를 씁니다. 촬영 UTC와 마지막 수신 시각은 각각 별도로 표시합니다. [굴리기 기록](integration.md#어느-단계에서-멈췄는지-남기기)의 `time_s`와 `roll_deg`로 먼저 그래프를 검증합니다. 수납장의 사진 두 장으로 중간 경로를 추정하거나 아직 기록하지 않은 토크를 그리지 않습니다.

### 연결이 늦거나 끊긴 경우

**첫 화면은 저장한 결과로 채웁니다.** 이후 실시간 알림을 추가하면 구독이 준비된 직후와 재연결 직후에 다시 조회합니다. 첫 조회와 구독 시작 사이에 끝난 에피소드도 이때 확인합니다. 공통 로거를 연결한 뒤에는 에피소드 ID와 사건 순번으로 중복을 거르고 빠진 기록을 다시 읽습니다. 복구할 수 없는 구간은 미확인으로 남깁니다. 조회 재시도가 로봇 명령으로 이어지지 않게 합니다.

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

[로드맵에서 정한 구성](roadmap.md#첫-화면을-만들-때)을 기준으로 합니다. 아직 웹 패키지를 설치하거나 조회 API를 만들지 않았습니다.

| 역할 | 사용할 도구와 범위 | 선택하거나 검증할 일 |
| --- | --- | --- |
| 조회 서버 | [FastAPI](https://fastapi.tiangolo.com/#without-fastapi-cloud-cli)로 저장된 목록·상세·사진을 조회합니다. | 화면에서 파일 경로를 직접 받지 않고 ID와 사진 종류를 확인합니다. 클라우드 CLI를 제외한 설치 옵션은 `fastapi[standard-no-fastapi-cloud-cli]`입니다. |
| 데이터베이스 변경 | Python에서 DB를 쓰기 시작할 때 [Alembic](https://alembic.sqlalchemy.org/en/latest/)으로 이력을 관리합니다. | 파일 조회 단계에서는 DB가 필요 없습니다. [Drizzle과 Zod](https://orm.drizzle.team/docs/zod)는 TypeScript가 DB 스키마를 소유할 때 다시 봅니다. |
| PC·모바일 화면 | [Next.js](https://nextjs.org/docs/app/guides/ai-agents)와 React, [shadcn/ui](https://ui.shadcn.com/), pnpm을 사용합니다. | 좁은 화면에서도 ID·정지 사유·사진을 함께 봅니다. 사용법은 팀이 검토한 [MDX](https://mdxjs.com/) 원고로 제공합니다. |
| 표 | [TanStack Table](https://tanstack.com/table/latest/docs/overview)과 [AG Grid Community](https://www.ag-grid.com/react-data-grid/community-vs-enterprise/) 중 하나를 고릅니다. | 같은 기록으로 시간순 정렬, 정지 사유 필터, 키보드로 행 선택, 모바일 상세 보기를 비교합니다. [shadcn/ui 표 예제](https://ui.shadcn.com/docs/components/data-table)는 TanStack Table을 씁니다. |
| 시계열 | [TanStack Charts](https://tanstack.com/charts/latest/docs/overview)를 후보로 둡니다. React 진입점은 `@tanstack/charts/react`입니다. | `roll.csv`에서 처음 75°를 넘긴 표본(4.135초, 75.530°)을 찾고 누락 구간을 선으로 잇지 않는지 봅니다. [shadcn/ui Chart](https://ui.shadcn.com/docs/components/chart)는 Recharts 기반이므로 같은 그래프에 두 라이브러리를 붙이지 않습니다. |
| 사진 설명 | [Floating UI](https://floating-ui.com/docs/react)의 `@floating-ui/react-dom`으로 표시 위치를 계산합니다. | 화면 가장자리와 확대 상태에서도 선택한 마커와 설명이 맞는지 확인합니다. 중요한 사유는 터치나 키보드로도 읽을 수 있게 둡니다. |

구현 전에는 설치한 버전의 [FastAPI](https://fastapi.tiangolo.com/ai-development/), [Next.js](https://nextjs.org/docs/app/guides/ai-agents), [TanStack Table](https://tanstack.com/table/latest/docs/agent-skills) 지침을 확인합니다. [AG Grid](https://www.ag-grid.com/react-data-grid/skills/)를 고른 경우 구현은 `ag-dev`, 업그레이드 검토는 `ag-update`를 참고합니다. [Charts의 AI Authoring](https://tanstack.com/charts/latest/docs/guides/ai-authoring)은 자료형·축·표현과 결과를 확인할 때 씁니다. 저장소 [작업 지침](../AGENTS.md)은 유지합니다.

## 개발 도구와 배포

### 현재 저장소에서 쓰는 것

| 대상 | 적용 상태와 근거 |
| --- | --- |
| Python | [pytest](https://docs.pytest.org/en/stable/explanation/goodpractices.html#choosing-a-test-layout)와 Ruff를 [잠긴 환경](../pyproject.toml)에서 실행합니다. [pre-commit 설정](../.pre-commit-config.yaml)은 자동 수정 없이 Ruff를 실행하는 선택 사항입니다. |
| 커밋과 변경 이력 | [Commitizen](https://github.com/commitizen/cz-cli)과 [conventional-changelog](https://github.com/conventional-changelog/conventional-changelog)를 [선택 도구](../tools/changes/README.md)로 사용합니다. 이 폴더의 [CI](../.github/workflows/changes.yml)는 npm을 유지합니다. |
| Docker 배포 | [Trivy](https://www.trivy.dev/)로 HIGH·CRITICAL 보고서와 [CycloneDX](https://cyclonedx.org/) 구성 명세서(SBOM)를 [따로 생성](../docker/release_scan.sh)합니다. 발견 건수는 공개하며 그 수로 배포를 차단하지 않습니다. |
| 출처와 SBOM 증명 | [배포 워크플로](../.github/workflows/docker-release.yml)에서 [actions/attest](https://github.com/actions/attest)를 두 번 사용합니다. 압축 파일·보고서의 출처와 압축 파일에 연결한 SBOM을 [각각 검증](../docker/README.md#배포-이미지-검증--v3부터)합니다. `@actions/attest`는 Action 내부에서 사용합니다. |

[공급망 증명에 쓰는 in-toto](https://in-toto.io/), [빌드 출처를 설명하는 SLSA](https://slsa.dev/), [서명·검증에 쓰는 Sigstore](https://www.sigstore.dev/)를 구분합니다. 현재 증명만으로 프로젝트 전체의 SLSA 등급을 선언하지 않습니다.

### 도입 조건을 정해 둘 것

| 계기 | 검토할 도구와 확인할 점 |
| --- | --- |
| 웹 프로젝트 생성 | [pnpm test](https://pnpm.io/cli/test)로 웹 테스트를 실행합니다. [Prettier](https://prettier.io/docs/configuration.html#editorconfig)는 [기존 LF 설정](../.editorconfig)을 유지합니다. [Tailwind 클래스 정렬](https://tailwindcss.com/blog/automatic-class-sorting-with-prettier)을 쓰면 [정렬 플러그인을 마지막에](https://github.com/tailwindlabs/prettier-plugin-tailwindcss#compatibility-with-other-prettier-plugins) 둡니다. |
| 웹 의존성 갱신 | [Browserslist DB 갱신](https://github.com/browserslist/update-db#why-you-need-to-call-it-regularly)은 지원 브라우저 자료, [npm-check-updates](https://github.com/raineorshine/npm-check-updates#config-file)는 패키지 버전을 다룹니다. 두 변경을 구분해 잠금 파일과 테스트를 검토합니다. |
| 웹 패키지가 여러 개로 늘 때 | [pnpm Workspaces](https://pnpm.io/workspaces) 적용 범위를 정하고 반복 빌드 비용이 크면 [Turborepo](https://turborepo.dev/docs/reference/telemetry#disable)를 검토합니다. 사용 통계를 끄는 방법은 [Next.js](https://nextjs.org/telemetry#how-do-i-opt-out)의 `NEXT_TELEMETRY_DISABLED=1`과 `turbo telemetry disable`입니다. 로봇의 사건 기록과 별개입니다. |
| OpenAPI 문서를 공유할 때 | [Spectral](https://stoplight.io/open-source/spectral)은 문서 규칙, [oasdiff](https://github.com/oasdiff/oasdiff)는 변경 전후의 호환성, [Schemathesis](https://pypi.org/project/schemathesis/)는 테스트 서버의 실제 응답을 확인합니다. 사진이 없을 때의 `null` 처리가 첫 비교 사례입니다. |
| 커밋 검사 강화 | [commitlint](https://commitlint.js.org/)는 제목 규칙, [lint-staged](https://github.com/lint-staged/lint-staged#installation-and-setup)는 스테이징한 파일 검사용입니다. [Husky](https://github.com/typicode/husky)와 pre-commit을 같은 복제본에 중복 설치하지 않습니다. [pre-commit.ci](https://pre-commit.ci/#pricing)와 [MegaLinter](https://megalinter.io/latest/)는 기존 CI가 놓치는 검사부터 정합니다. |
| 의존성 검사 확대 | [OSV-Scanner](https://google.github.io/osv-scanner/)는 소스 의존성의 알려진 취약점, [Socket CLI](https://docs.socket.dev/docs/socket-cli)는 새 패키지의 위험 신호를 검토할 후보입니다. 현재 이미지 검사와 겹치는 결과를 구분합니다. |
| 배포 대상 변경 | 받는 쪽에서 요구하면 [SPDX](https://spdx.dev/) 형식을, 컨테이너 레지스트리에 직접 게시하면 [Cosign](https://docs.sigstore.dev/cosign/signing/signing_with_containers/) 서명을 검토합니다. |
| 버전 자동화 | [semantic-release](https://semantic-release.gitbook.io/semantic-release)와 [bump-everywhere](https://github.com/undergroundwires/bump-everywhere#gitops)는 보류합니다. 문서 개정 번호, Python 패키지 버전, 정수형 `docker-lyrical-vN` 태그의 변경 시점이 서로 다릅니다. |
