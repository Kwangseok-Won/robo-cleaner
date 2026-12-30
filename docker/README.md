# Docker로 ROS 2와 MuJoCo 실행하기

저장소를 받은 사람이 자기 컴퓨터에서 실행하는 환경입니다. 호스트에는 Git과 Docker만 준비하세요. 처음 빌드할 때 ROS 2, Python, uv와 MuJoCo를 내려받습니다. 원본 WSL이나 개인 이미지 `python-book-ros:lyrical-sys`에 접근할 필요가 없습니다.

## 1. 준비

- **Windows**에서 [WSL 2](https://learn.microsoft.com/windows/wsl/install)와 [Docker Desktop](https://docs.docker.com/desktop/features/wsl/)을 설치합니다. Linux 컨테이너 모드에서 Settings → Resources → WSL Integration으로 들어가 사용하는 Ubuntu 배포판을 켭니다. 이후 명령은 Ubuntu 터미널에서 실행하세요. 저장소는 WSL 홈 디렉터리 아래에 두는 편이 빠릅니다.
- **Linux**에서는 [Docker Engine](https://docs.docker.com/engine/install/)과 BuildKit을 사용합니다. 일반 사용자 권한으로 Docker를 실행할 수 있어야 합니다.
- `docker version`에서 Client와 Server가 모두 표시되는지 확인하세요. 검증한 플랫폼은 Linux x86-64입니다. 전체 검사에는 GUI와 GPU가 필요 없습니다. [한 에피소드를 RViz 2로 보기](#wsl에서-한-에피소드-재생하기)에는 화면이 필요합니다.

## 2. 처음 실행

### 저장소의 코드로 실행하기

이미 `main`을 받았다면 저장소 루트에서 마지막 두 명령만 실행하세요. 처음 빌드할 때는 네트워크 연결과 디스크 여유 공간이 필요합니다.

```bash
git clone --branch main https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
bash scripts/docker.sh build
bash scripts/docker.sh check
```

빌드하면 `robo-cleaner:lyrical` 태그가 새 이미지를 가리킵니다. 다른 버전의 이미지가 같은 태그를 쓰고 있었다면 다시 빌드하세요. 검사할 때는 컨테이너의 외부 네트워크를 끕니다.

**마지막 줄에 `PASS ROS 2 + MuJoCo`가 나오면 준비가 끝났습니다.** 검사에서는 ROS 2 패키지 7개를 찾고 임시 노드를 생성합니다. [판정 서비스](#ros-2-판정-서비스-검증)로 I-04와 T-07을 검사합니다. [RViz 2 재생](#wsl에서-한-에피소드-재생하기)도 가상 화면에서 확인합니다. 이어서 [수납장에 넣기](../docs/pick_place.md), [두 상자 쌓기](../docs/stack_boxes.md), [손목 회전](../docs/wrist_place.md), [뒤집어 쌓기와 역굴리기](../docs/roll_stack.md), 통합 테스트를 실행합니다. 프로젝트 CLI, 단위 테스트, Ruff, Scene v0 검사(`5 0.5` 및 PASS 31개), 화면 없는 PNG 렌더링을 실행합니다. [도달 거리와 한 블록 집기](../docs/mechanism.md), [구동](../docs/drive.md), [카메라의 시야](../docs/sensors.md), [카메라로 찾아 집기](../docs/vision.md)도 검사합니다. `empty prefix` 경고는 현재 Scene의 알려진 경고입니다. 실물 로봇과 CUDA 가속은 검증 범위에 포함되지 않습니다.

### 이미지에서 공통 실행기 사용하기

v4부터 이미지 안에 [공통 실행기](../docs/integration.md#시드로-한-에피소드-실행하기)가 있습니다. `bash scripts/docker.sh check`는 실행기와 수납장 선택 실험의 기록을 컨테이너 안의 임시 폴더에 씁니다. 결과를 호스트에 보관하려면 저장소에서 다음 명령을 실행합니다.

```bash
bash scripts/docker.sh uv run --locked robo-cleaner --seed 0 --record
```

`logs/run_0.csv`의 첫 두 행은 같은 0초의 선택과 대기입니다. 모델과 자세는 `results/runs/<episode_id>/`에 있습니다. 저장소를 연결한 경우에는 호스트의 코드와 이미지의 버전을 맞추세요.

### 배포 이미지 검증 · v3부터

[배포 목록](https://github.com/Kwangseok-Won/robo-cleaner/releases)에서 같은 태그의 파일 6개를 한 폴더에 받습니다. Linux x86-64 또는 WSL 2의 Bash에서 최신 GitHub CLI와 Docker를 사용합니다.

| 파일 | 확인할 내용 |
| --- | --- |
| `robo-cleaner-lyrical.tar.gz`와 `.tar.gz.sha256` | 이미지와 전송 중 파일 손상 여부 |
| `robo-cleaner-lyrical.cdx.json` | CycloneDX 소프트웨어 구성 명세서(SBOM) |
| `robo-cleaner-lyrical.trivy.json` | 검사 시점의 HIGH·CRITICAL 취약점과 해당 패키지 |
| `provenance.sigstore.json` | 압축 파일과 두 보고서를 빌드한 워크플로의 출처 증명 |
| `sbom.sigstore.json` | 같은 압축 파일에 연결한 SBOM 증명 |

`tag`를 내려받은 버전에 맞춥니다. 아래 검증에 성공하면 이미지를 불러와 네트워크 없이 실행합니다.

```bash
(
  set -e
  repo=Kwangseok-Won/robo-cleaner
  tag=docker-lyrical-v4
  policy=(--repo "$repo" --source-ref "refs/tags/$tag" --signer-workflow "$repo/.github/workflows/docker-release.yml")
  sha256sum -c robo-cleaner-lyrical.tar.gz.sha256
  for file in robo-cleaner-lyrical.{tar.gz,cdx.json,trivy.json}; do
    gh attestation verify "$file" "${policy[@]}" --bundle provenance.sigstore.json
  done
  gh attestation verify robo-cleaner-lyrical.tar.gz "${policy[@]}" \
    --bundle sbom.sigstore.json --predicate-type https://cyclonedx.org/bom
  docker load -i robo-cleaner-lyrical.tar.gz
  docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
)
```

- [GitHub CLI](https://cli.github.com/manual/gh_attestation_verify)는 신뢰 자료를 받을 때 네트워크를 사용할 수 있습니다. 오프라인 PC로 옮기기 전에 검증하세요.
- [배포 워크플로](../.github/workflows/docker-release.yml)는 테스트한 로컬 이미지에 [Trivy 검사](release_scan.sh)와 SBOM 생성을 따로 실행합니다. 검사 오류, 필수 구성 요소 누락, 서명 또는 검증 실패 시 게시하지 않습니다.
- 빌드할 때 기존 검사에서 수정 버전이 확인된 Ubuntu 패키지를 [갱신](Dockerfile)합니다. ROS와 Python 의존성은 따로 관리합니다.
- 취약점은 패키지별로 세며 건수만으로 배포를 막지 않습니다. 실행 전에 보고서의 영향과 수정 버전을 확인하세요. 출처 증명은 취약점이 없음을 보장하지 않습니다.
- 구성 목록은 이미지에서 탐지한 패키지 기준입니다. [로봇 모델](../models/README.md)의 출처와 라이선스는 별도로 확인합니다. v1과 v2에는 보고서와 증명이 없습니다.

### 배포 버전 v1만 실행하기

Linux x86-64용 [v1 릴리스](https://github.com/Kwangseok-Won/robo-cleaner/releases/tag/docker-lyrical-v1)에서 `robo-cleaner-lyrical.tar.gz`와 `robo-cleaner-lyrical.tar.gz.sha256`을 같은 폴더에 저장합니다. 압축 파일은 약 585 MiB입니다. 아래 명령을 그 폴더에서 순서대로 실행하세요. 해시가 일치해야 다음 단계로 넘어갑니다. `docker load`는 기존에 같은 이름과 태그가 있으면 새 이미지에 태그를 연결합니다.

```bash
sha256sum -c robo-cleaner-lyrical.tar.gz.sha256 &&
docker load -i robo-cleaner-lyrical.tar.gz &&
docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
```

위 검사는 소스 저장소가 없어도 동작합니다. v1의 검사 범위는 ROS 2 준비, 프로젝트 CLI, 판정 테스트, Ruff, SO-101 모델, Scene과 렌더링까지입니다. 6·7·10일차의 부분 실험과 단색 상자 실험은 위의 `main` 빌드로 확인합니다.

v1 코드를 수정하려면 이미지와 같은 배포 태그를 별도 폴더에 받으세요. 작업 내용을 커밋할 때는 먼저 작업 브랜치를 만드세요.

```bash
git clone --branch docker-lyrical-v1 https://github.com/Kwangseok-Won/robo-cleaner.git robo-cleaner-v1
cd robo-cleaner-v1
bash scripts/docker.sh check
```

## ROS 2 판정 서비스 검증

WSL의 저장소 루트에서 실행합니다. 이 절차는 새 에피소드를 실행하므로 RViz 2나 화면이 필요 없습니다. 병합 전에는 [PR #62](https://github.com/Kwangseok-Won/robo-cleaner/pull/62)의 `codex/logger-u09` 브랜치를 사용하세요.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh ros2 interface show robo_cleaner_interfaces/srv/JudgeEpisode
bash scripts/docker.sh judge
```

- **T-07**에서 8번 안착과 운반 중 집게를 일찍 연 실패를 한 번씩 실행합니다. `logs/events.jsonl`과 `logs/results.csv`의 기존 기록을 보존합니다. `PASS T-07` 뒤에 CSV 데이터 행이 2개 늘고 중복·누락이 각각 0건인지 확인하세요.
- **I-04**에서 첫 요청 거절, 처리 직후 첫 응답 유실, 연속 거절, 운반 표본 누락, 대기 시간이 지난 뒤의 처리, 연속 무응답을 각각 실행합니다. `results/ros2/<실행 ID>/i04/logs/`에 따로 저장합니다. 응답이 유실되거나 늦어 결과를 두 번 받아도 CSV는 한 행입니다. 두 번 모두 거절하거나(`twice`) 두 요청을 모두 처리하지 않으면(`silent`) 결과 행 없이 `judge_unavailable`과 `r06=failure`가 남아야 합니다. 서버가 결과를 발행했는데 응답만 두 번 모두 늦으면 오류 기록은 같지만 CSV에 한 행이 남습니다.
- 마지막에 출력된 `results/ros2/<실행 ID>/report.json`에서 요청별 응답과 해당 에피소드의 누적 수신 횟수, CSV 행 수를 [검증 결과](../docs/tests.md#ros-2-서비스에서-i-04와-t-07-검증)와 대조하세요. 시간 초과로 끝난 요청의 두 값은 로거가 결과를 늦게 받으면 더 작을 수 있습니다. 같은 폴더에서 여러 기록자를 동시에 실행하지 마세요.

기록을 남기지 않고 검증만 하려면 위의 마지막 명령을 다음으로 바꿉니다. `bash scripts/docker.sh check`에도 이 검사가 포함됩니다.

```bash
bash scripts/docker.sh judge --isolated
```

빌드 중 `colcon`으로 [서비스 형식](../ros2/robo_cleaner_interfaces/srv/JudgeEpisode.srv)을 컴파일하고 `/opt/robo-cleaner/interfaces`에 설치합니다. [ROS 2 노드 세 개](../docs/architecture.md#판정-서비스-실험)는 시스템 Python 3.14에서 실행합니다. MuJoCo는 uv의 Python 3.15에서 실행하고 판정 자료를 파이프로 전달합니다. 실행 중 외부 네트워크는 꺼져 있습니다.

## WSL에서 8번 안착과 운반 실패 비교하기

[시연 브랜치](../docs/review.md#한-번-준비하기)에서 WSL Ubuntu 터미널을 열고 저장소 루트로 이동합니다. RViz 2 창을 띄우려면 WSLg가 필요합니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh uv run --locked python scripts/compare_episodes.py
bash scripts/docker.sh replay --compare
```

이미 [웹 비교](../docs/review.md#8번-안착과-운반-실패-비교하기)용으로 두 에피소드를 만들었다면 두 번째 명령은 생략합니다. 다시 실행하면 새 ID 두 개로 판정하고 비교할 자료도 바뀝니다. 재생만 반복하면 기록은 그대로입니다.

[RViz 2 비교 화면](../docs/img/compare_rviz.png)에서 왼쪽은 8번 안착, 오른쪽은 운반 중 놓침입니다. 0.5배속으로 재생합니다. 터미널에서 스페이스바로 일시 정지하거나 재개합니다. 5.350초에 오른쪽은 집게의 한쪽 턱만 닿아 `JAWS-1/2`에서 멈춥니다. 왼쪽은 8.300초까지 재생하며, 상자를 놓은 뒤에는 `JAWS-0/2`입니다. 마지막에 RViz 창을 닫습니다.

- 화면 없이 검사하려면 `bash scripts/docker.sh replay --compare --headless`를 실행합니다. `PASS RViz 2 replay (bin 8 comparison, 27 events, 2 results, 179 frames)`를 확인합니다.
- [재생기](compare_bag.py)는 `results/compare/compare.json`만 읽기 전용으로 연결하고 컨테이너 안에 임시 MCAP을 만듭니다. `/episode/stage`와 `/episode/result`는 로거의 사건과 결과입니다. `/episode/markers`는 실제 관절·손끝·상자 위치와 사진에서 추정한 수납장 위치를 두 화면으로 나눠 표시합니다. 양쪽을 벌려 놓은 거리는 시각화에만 적용됩니다.
- [재생 검사](play_episode.py)는 RViz 구독과 재생기 연결을 확인한 뒤 재생을 시작합니다. 수신한 사건과 결과를 원본과 대조합니다. 화면 없는 검사에서는 시각과 자세를 포함한 마커 배열도 전부 대조합니다. `--compare`는 아래의 `--recheck`, `--latest`와 따로 씁니다.

## WSL에서 한 에피소드 재생하기

[WSLg](https://learn.microsoft.com/windows/wsl/tutorials/gui-apps)를 사용할 수 있는 **Ubuntu 터미널**에서 실행합니다. 저장소에 [MCAP](demo/bin8.mcap)과 [RViz 2 설정](demo/bin8.rviz)이 있어야 합니다. 처음에는 이 저장소의 코드로 이미지를 빌드하세요. 이 기능을 추가하기 전의 배포 이미지에는 재생 자료가 없습니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh replay
```

두 번째 명령만 다시 실행하면 처음부터 재생합니다. 재생 속도는 0.5배입니다. 재생 중 터미널에 포커스를 두고 스페이스바로 일시 정지하거나 다시 시작할 수 있습니다. 마지막 화면에서 RViz 창을 닫으면 컨테이너가 종료됩니다.

| [운반 중 · 6.10초](../docs/img/rviz_bin8_carry.png) | [안착 확인 · 8.30초](../docs/img/rviz_bin8_pass.png) |
| --- | --- |
| ![9단계에서 SO-101이 상자 하나를 8번으로 옮기는 모습](../docs/img/rviz_bin8_carry.png) | ![13단계를 마치고 8번에 놓인 상자와 PASS를 표시한 화면](../docs/img/rviz_bin8_pass.png) |

왼쪽은 MuJoCo의 전체 화면입니다. 오른쪽의 노란 선은 관절과 손끝을 이은 선이고 하늘색은 손끝이 지나온 경로입니다. 초록색 테두리는 [번호와 격자로 선택한 수납장](../docs/scene.md#표식을-줄이는-실험)을 강조합니다. 물체 색은 이 선택에 쓰지 않습니다. `Displays`에서 `Camera and gripper frames`를 켜면 카메라와 손끝의 좌표계도 볼 수 있습니다.

| 시뮬레이션 시각 | 터미널과 화면에서 확인할 내용 |
| --- | --- |
| 0초 | `capture → sense → select`에서 7·8번이 비었고 8번을 고른 것을 확인합니다. |
| 0–4.60초 | `standby → unfold → prepare → approach → descend → close → hold` 순으로 맨 위 상자를 잡습니다. |
| 4.60–7.30초 | `lift → carry → lower → release` 순으로 상자를 들어 옮긴 뒤 놓습니다. |
| 7.30–8.30초 | `retreat → settle` 후 5ms 간격으로 100번 안착을 확인한 결과가 `PASS`입니다. |

**화면 없이 검사할 때**는 아래 명령 중 하나를 실행합니다. 가상 화면(Xvfb)에 RViz 2를 띄우고 1배속으로 재생합니다. 마지막에 `PASS RViz 2 replay`가 표시됩니다.

```bash
# 이 저장소와 이미지의 버전을 확인하고 재생합니다.
bash scripts/docker.sh replay --headless

# 같은 기능이 포함된 이미지 하나만 받은 경우입니다.
docker run --rm --network none robo-cleaner:lyrical bash docker/replay.sh --headless
```

[재생 검사](play_episode.py)는 RViz의 두 구독을 확인한 뒤 재생합니다. 촬영·인식·선택, 대기 자세를 포함한 13단계와 최종 판정까지 같은 에피소드의 사건 17건을 순서대로 받습니다. 별도 결과 메시지와 마지막 판정도 대조합니다. 화면 없는 검사에서는 영상과 시각화 마커를 각각 167개씩 받아 시각이 같은지 확인합니다.

<details>
<summary>녹화 범위와 ROS 2 토픽</summary>

- [빈 수납장 선택](../docs/multi_bin.md)에서 6번만 채운 두 층 탑 배치(`--bins 3 --occupied 6 --tower`)로 실행했습니다. 에피소드 ID는 `015ca36f-d4e9-4c8e-b3ec-ff189f6aee79`입니다. [사진으로 선택](../scripts/multi_bin.py)하고 [동작과 안착을 판정](../scripts/bin_motion.py)한 뒤 저장한 자세로 화면을 다시 그려 MCAP을 만들었습니다. 재생할 때 새로 제어하거나 실물 로봇에 명령을 보내지 않습니다.
- `/camera/top/image_raw`와 `/camera/top/camera_info`는 위 카메라, `/episode/overview`는 전체 화면입니다. 선택에 쓴 사진은 첫 장뿐입니다. 이후 사진은 재생용입니다. 첫 입력 사진과 마지막 전체 화면은 원본 사진의 RGB 값과 일치했습니다.
- `/clock`, `/joint_states`, `/tf`, `/episode/markers`는 시뮬레이션 시각, 여섯 관절의 각도, 월드 좌표계에서 본 카메라·손끝 변환, RViz 표시입니다. 카메라와 수납장의 위치는 첫 사진에서 구했습니다. 5ms 간격의 자세 1,661개에서 처음과 끝을 포함해 10개마다 한 장을 그렸습니다.
- `/episode/stage`와 `/episode/result`는 재생용 JSON 문자열입니다. 단계 시각은 해당 단계가 처음 보이는 화면 기준입니다. 화면 간격은 50ms입니다. 예를 들어 운반은 5.20초에 시작하고 5.25초에 처음 표시됩니다. 이 자료는 수납장 실험 한 번에 한정됩니다. 공통 로거와 ROS 2 제어 노드의 연동은 별도 작업입니다.
- 기본 재생에서는 저장소를 연결하지 않습니다. 화면을 띄울 때만 X11 소켓 디렉터리를 읽기 전용으로 연결합니다. RViz와 재생기는 네트워크가 차단된 같은 컨테이너에서 실행합니다.

</details>

### 재촬영과 집기 전 정지

[재촬영 실험](../docs/multi_bin.md#집기-전-세-번-촬영하기)을 보려면 WSL의 저장소 루트에서 아래 명령을 실행하세요. 이 버전으로 이미 빌드했다면 두 번째 명령만 실행합니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh replay --recheck
```

왼쪽의 상부 사진과 오른쪽의 판단이 함께 바뀝니다. 화면을 천천히 보려면 터미널에서 스페이스바로 일시 정지·재개합니다. 마지막에 RViz 창을 닫으세요.

| [① 8번 선택](../docs/img/recheck_select.png) | [② 7번 우회](../docs/img/recheck_reroute.png) | [③ 집기 전 정지](../docs/img/recheck_stop.png) |
| --- | --- | --- |
| ![7번과 8번의 바닥이 보이고 8번 선택](../docs/img/recheck_select.png) | ![8번 격자가 사라져 7번 우회](../docs/img/recheck_reroute.png) | ![8번 테두리 번호가 사라져 이전 목표 취소](../docs/img/recheck_stop.png) |

**내장 기록**은 AprilTag 에피소드 `b3ac99eb-3ddf-4175-aa69-3e6767322323`입니다. [공통 로거](../src/robo_cleaner/logging/logger.py)가 쓴 [사건 여섯 줄](../docs/demo/recheck.jsonl)과 원본 사진 세 장을 [MCAP](demo/recheck.mcap)에 담았습니다. 화면 위쪽에는 사건 번호와 상태 전이가 나옵니다. `E03-04`에서는 목표가 7번으로 바뀌고, `E05-06`에서는 `SCAN/STOP/FINISH`와 함께 목표가 사라집니다.

**새로 찍은 기록**도 같은 화면에서 볼 수 있습니다. WSL의 저장소 루트에서 진행합니다. 아래 첫 명령이 `STOP Missing marker IDs: [8]`로 끝나면 종료 코드 1이 정상입니다. 오류 코드 2이면 재생 전에 원인을 확인하세요.

```bash
bash scripts/docker.sh uv run --locked python scripts/bin_recheck.py
bash scripts/docker.sh replay --recheck --latest
```

- `--latest`는 기본 출력 위치의 `results/recheck/latest.json`에서 ID를 읽고, [재생 파일 생성기](recheck_bag.py)가 `logs/events.jsonl`의 같은 ID만 골라 사진과 대조합니다. 이 두 입력 경로를 컨테이너에 읽기 전용으로 연결합니다. 임시 MCAP은 컨테이너가 종료되면 사라집니다. 최신 기록을 확인하지 못하면 재생을 중단합니다.
- `/episode/stage`는 로거의 사건 여섯 건입니다. `seq`는 1–6이고 `capture_seq`는 두 사건마다 1, 2, 3으로 바뀝니다. 촬영 시뮬레이션 시각은 모두 0초이며 재생 시각만 0초, 2초, 4초로 나눴습니다. 0.5배속 화면에서는 4초 간격입니다.
- `/episode/result` 한 건은 집기 전 정지와 그 사유를 알립니다. 결과 판정 없이 멈췄으므로 `result`는 `null`이고 `logs/results.csv`에 행을 추가하지 않습니다. [저장 규칙과 U-09](../docs/spec/logger.md)를 참고하세요.

화면 없이 검사하려면 설치 방식에 맞춰 한 줄만 실행합니다.

```bash
# 로컬에 방금 생성한 기록
bash scripts/docker.sh replay --recheck --latest --headless
# 내장 기록
bash scripts/docker.sh replay --recheck --headless
# 저장소 없이 이미지만 있는 경우
docker run --rm --network none robo-cleaner:lyrical bash docker/replay.sh --recheck --headless
```

`PASS RViz 2 replay (pre-grasp STOP)`은 세 장의 사진과 판단 순서, 마지막 목표 취소와 정지 사유가 기록에 맞았다는 뜻입니다. 실제 수납 결과는 없습니다. [기본 재생](#wsl에서-한-에피소드-재생하기)은 8번에 안착한 별도 에피소드입니다.

## 3. 코드 작업과 그림 저장

```bash
bash scripts/docker.sh
```

컨테이너의 `/src`에서 아래 예를 실행합니다. `exit`를 입력하면 셸이 닫히고 컨테이너는 삭제됩니다.

```bash
python3 -c "import rclpy; print(rclpy.__file__)"
ros2 pkg prefix robot_state_publisher
uv run --locked python -V
uv run --locked pytest -q tests
uv run --locked python scripts/render_scene.py --out logs/desk.png
exit
```

- `python3`는 Ubuntu의 Python 3.14와 ROS 2 Lyrical을 사용합니다. NumPy와 SciPy도 설치합니다.
- `uv run --locked`는 프로젝트의 Python 3.15와 MuJoCo 4.1.0을 사용합니다. [uv 실행 파일](uv)이 ROS용 `PYTHONPATH`를 제거해 서로 다른 Python의 패키지가 섞이지 않게 합니다.
- 저장소가 `/src`에 **읽기·쓰기**로 연결됩니다. `logs/desk.png`와 코드 수정은 호스트에 남습니다. `/tmp`와 컨테이너 내부의 패키지 변경은 사라집니다.
- 프로젝트 가상 환경은 이미지의 `/opt/robo-cleaner/venv`에 있습니다. 호스트의 가상 환경을 설치하거나 덮어쓸 필요가 없습니다. 로봇 모델은 저장소의 [`models/`](../models/README.md)에서 읽습니다.
- 컨테이너 안에서 외부 네트워크나 다른 컴퓨터의 ROS 노드에 연결할 수 없습니다. 호스트의 포트, GPU, Docker 소켓을 컨테이너에 전달하지 않습니다.

셸을 열지 않고 호스트에서 명령 하나만 실행할 수도 있습니다.

```bash
bash scripts/docker.sh uv run --locked python scripts/check_scene.py
```

### ROS 2로 시연 사진 한 장 받기

[시연 자료](../docs/monitoring.md#rviz-2에서-첫-사진-확인하기)가 있는 저장소 루트에서 실행합니다. 단일 사진용 `docs/demo/bin_top.mcap`은 저장소를 연결해야 보입니다. 배포 이미지 자체에는 이 파일이 없습니다. 파일이 없으면 [외부 검토 가이드](../docs/review.md#한-번-준비하기)에서 시연 브랜치를 확인하세요.

`scripts/docker.sh`는 호출할 때마다 네트워크가 분리된 컨테이너를 만듭니다. 같은 컨테이너에서 먼저 이미지 구독자를 시작하고 재생합니다.

```bash
bash scripts/docker.sh bash -c '
set -e
export ROS_DOMAIN_ID=42
ros2 bag info docs/demo/bin_top.mcap
ros2 topic echo /camera/top/image_raw sensor_msgs/msg/Image --qos-reliability reliable --field header --once --timeout 15 &
listener=$!
ros2 bag play docs/demo/bin_top.mcap --delay 2 --wait-for-all-acked 1000
wait "$listener"
'
```

`Messages: 4`와 수신한 헤더의 `frame_id: camera_top`을 확인합니다. 첫 사진만 있으므로 시뮬레이션 시각과 기록 길이는 0초입니다. 재생 명령이 정상 종료되어도 구독자가 사진을 놓칠 수 있습니다.

이 프로젝트의 `robo-cleaner:lyrical`과 교재 실습용 `python-book-ros:lyrical`에서 수신을 확인했습니다. 교재 이미지로 이미 셸을 열었다면 시연 저장소 루트에서 위 명령 중 `set -e` 다음 줄부터 `wait "$listener"`까지 실행합니다. 한 에피소드 전체는 프로젝트 이미지의 [RViz 2 재생](#wsl에서-한-에피소드-재생하기)을 사용합니다.

## 4. 업데이트와 오프라인 전달

코드와 모델의 변경은 다음 실행에 반영됩니다. uv 환경이나 Docker 설정을 바꾼 뒤에는 인터넷에 연결해 `bash scripts/docker.sh build`로 다시 빌드합니다. 실행 중에는 uv 자동 동기화와 네트워크를 끕니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
```

같은 CPU 아키텍처의 다른 컴퓨터에 이미지를 전달하려면 빌드한 쪽에서 다음을 실행하세요. 압축 파일은 Git 저장소 밖에 둡니다.

```bash
docker image save robo-cleaner:lyrical | gzip > ../robo-cleaner-lyrical.tar.gz
(cd .. && sha256sum robo-cleaner-lyrical.tar.gz > robo-cleaner-lyrical.tar.gz.sha256)
```

받는 쪽에서는 신뢰할 수 있는 배포처의 압축 파일과 체크섬을 같은 폴더에 두고 실행합니다. `docker load`는 같은 태그가 있다면 해당 태그를 불러온 이미지로 바꿉니다.

```bash
sha256sum -c robo-cleaner-lyrical.tar.gz.sha256
docker load -i robo-cleaner-lyrical.tar.gz
docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
```

위 마지막 명령은 저장소를 연결하지 않고 이미지에 포함된 코드로 검사합니다. 직접 수정할 때는 같은 버전의 저장소에서 `bash scripts/docker.sh`를 실행하세요.

## 문제 해결

| 증상 | 확인할 내용 |
| --- | --- |
| Docker 데몬에 연결할 수 없음 | Docker Desktop 또는 Docker Engine이 실행 중인지, 현재 배포판의 WSL Integration이 켜졌는지 확인합니다. |
| `No local X11 display` | WSL의 Ubuntu에서 `echo "$DISPLAY"`와 `ls /tmp/.X11-unix/`로 `:0`과 `X0`을 확인하세요. 화면이 없으면 `bash scripts/docker.sh replay --headless`를 사용합니다. |
| `The image is out of date` | 해당 브랜치의 저장소 루트에서 `bash scripts/docker.sh build` 후 판정이나 재생을 다시 실행합니다. |
| `/mnt/c`에서 `check`가 Ruff `EXE002`로 멈춤 | Windows 파일이 모두 실행 가능으로 보이는 경우입니다. WSL 홈 디렉터리에 복제해 검사하세요. 빌드한 이미지 내부는 Python 파일의 실행 권한을 제거하므로 `docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh`로도 확인할 수 있습니다. |
| 빌드 중 인증서 오류 | 조직에서 배포한 신뢰 가능한 PEM 인증서 묶음 경로를 `SSL_CERT_FILE`로 지정하고 다시 빌드합니다. 스크립트는 Python 설치 단계에 이 파일을 BuildKit secret으로 전달합니다. 이미지 가져오기 오류는 Docker 데몬의 인증서 설정을 확인하세요. |
| 검사가 해시 목록과 `Run scripts/docker.sh build on the host.`를 출력하고 끝남 | [빌드에 쓰는 파일](inputs.list)이 이미지를 만들 때와 달라졌습니다. v1 이미지를 이 버전의 저장소에 쓸 때도 나타납니다. `bash scripts/docker.sh build` 후 다시 검사합니다. |
| [`rclpy`](https://index.ros.org/p/rclpy/#rolling) 또는 `mujoco` 가져오기 실패 | ROS 코드는 `python3`, 시뮬레이션 코드는 `uv run --locked python`으로 실행하는지 확인하세요. |

## 구성 출처

[교재의 ROS 예제](https://github.com/Kwangseok-Won/python-book/blob/main/examples/vol3/ros/Dockerfile)와 [이 저장소의 잠금 파일](../uv.lock)을 기준으로 재구성했습니다. [교재 코드 라이선스](LICENSE.python-book)를 동봉합니다. [Dockerfile](Dockerfile)은 ROS와 uv의 기반 이미지를 다이제스트로 고정합니다. Ubuntu와 ROS의 추가 패키지는 빌드 시점의 저장소에서 받으므로 동일한 바이너리가 필요하면 이미지를 저장해 전달하세요.
