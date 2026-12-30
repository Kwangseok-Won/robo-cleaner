# 외부 검토 가이드 · 빈 수납장 선택과 정지

11일차 · 개발 작성 · QA 검토 · 상태 작성 · v0.9 · 관련 D03–D04, R-02, R-03, R-05, R-06 / T-07

**[8번 안착과 운반 실패](#8번-안착과-운반-실패-비교하기)는 두 에피소드로, [8번 선택 → 7번 우회 → 집기 전 정지](#집기-전에-세-번-촬영하기)는 한 에피소드로 확인합니다.** 설치 없이 [24초 안착·정지 영상](img/bin_demo.mp4)과 [재촬영 화면 세 장](monitoring.md#rviz-2에서-한-에피소드-재생하기)도 볼 수 있습니다.

## 11일차 데모 한 건 대조하기

1. [영상](demo/day11/bin8.mp4)에서 6초에 일시 정지합니다. 8번으로 옮기는 중이고 양쪽 턱이 모두 상자와 닿아 있습니다.
2. [단계 CSV](demo/day11/logs/run_bin8.csv)에서 `carry` 5.205초와 `lower` 6.405초 사이인지, [경로 CSV](demo/day11/logs/path.csv)의 `6.000`행에서 `jaws`가 2인지 확인합니다.
3. [사건](demo/day11/logs/events.jsonl)의 마지막 `FINISH`와 [판정](demo/day11/logs/results.csv)의 ID·시간·결과를 대조합니다. 영상에 보이는 `b0bc36b2`는 ID 앞 8자리입니다. [고정 배치 재실행](integration.md#같은-조건으로-다시-확인하기)에서는 새 ID를 받습니다.

## 한 번 준비하기

[Git](https://git-scm.com/downloads)과 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치합니다. uv가 [Python 3.15와 MuJoCo 4.1.0](env.md)을 준비합니다. 아래 MuJoCo 실험에는 실물 로봇, Docker, ROS 2가 필요 없습니다.

```bash
git clone --depth 1 --branch codex/logger-u09 https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync --locked
```

[PR #62](https://github.com/Kwangseok-Won/robo-cleaner/pull/62)의 시연 브랜치입니다. 변경이 `main`에 반영된 뒤에는 첫 줄에서 `--branch codex/logger-u09`를 뺍니다.

## 8번 안착과 운반 실패 비교하기

화면이 없는 Linux에서 libEGL을 쓸 때는 먼저 `export MUJOCO_GL=egl`을 실행합니다.

```bash
uv run --locked python scripts/compare_episodes.py
```

6번에만 상자를 두고 두 번 실행합니다. 두 번 모두 사진에서 7·8번이 빈 것을 확인하고 8번을 고릅니다. 첫 번째는 8번에 안착합니다. 두 번째는 운반 중 일부러 집게를 일찍 열어 실패를 재현합니다. 터미널에서 `PASS T-07`과 함께 `logs/results.csv`의 행 수가 두 개 늘었는지 봅니다. 서로 다른 ID로 `success`와 `failure`가 한 행씩 남고, 실패 사유는 `Lost grip at carry`입니다.

**웹에서 보려면** Node.js와 npm이 설치된 호스트에서 다음을 실행합니다. 첫 줄은 처음 한 번과 패키지가 바뀐 뒤에 필요합니다. 서버가 `Missing`으로 시작하는 문장을 내고 끝나면 그 문장에 적힌 명령을 실행합니다. 비교 기록이 없으면 위의 `compare_episodes.py`, 패키지가 없으면 `npm ci`입니다.

```bash
npm ci --prefix web/compare --ignore-scripts
uv run --locked python scripts/serve_compare.py
```

[비교 화면](http://127.0.0.1:8765)에서 **실패 시점**을 누르면 5.350초의 집게 턱 접촉 수가 왼쪽 2개, 오른쪽 1개로 갈립니다. [실제 화면](img/compare_grip.png)과 대조해 보세요. 아래 [시간 그래프](img/compare_chart.png)에서는 실패의 굵은 띠가 같은 시각에 끝납니다. 그래프를 누르거나 옆으로 끌면 두 화면이 그 시각으로 이동합니다. **최종 판정**을 누르면 한쪽은 8번에 안착하고 다른 쪽은 상자를 놓친 자세에 멈춰 있습니다. 서버는 `Ctrl+C`로 종료합니다.

**화면의 동작까지 자동으로 확인하려면** 같은 기록으로 [브라우저 테스트](../web/compare/tests/) 27건을 실행합니다. 서버는 테스트가 켜고 끕니다. 첫 줄은 처음 한 번만 필요합니다.

```bash
npm exec --prefix web/compare -- playwright install chromium
npm run test:browser --prefix web/compare
```

Edge가 설치된 PC에서는 첫 줄 없이 `npm run test:edge --prefix web/compare`를 실행해도 됩니다. Linux의 Chromium에서 확인했고, Edge로는 아직 돌려 보지 않았습니다.

**RViz 2에서 보려면** WSL의 Ubuntu에서 같은 저장소를 엽니다. 처음 한 번 [이미지를 빌드](../docker/README.md#wsl에서-8번-안착과-운반-실패-비교하기)한 뒤 같은 두 에피소드를 재생합니다. 화면 없이 검사할 때는 마지막 명령에 `--headless`를 붙입니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh replay --compare
```

[두 화면](monitoring.md#두-에피소드의-운반-비교하기)은 같은 `results/compare/compare.json`을 읽습니다. 같은 ID로 다시 보려면 실험을 다시 실행하지 말고 재생 명령만 반복하세요.

**ROS 2로 재전송까지 확인하려면** WSL에서 [이미지를 빌드](../docker/README.md#ros-2-판정-서비스-검증)하고 `bash scripts/docker.sh judge --isolated`를 실행합니다. 첫 응답을 버린 `lost`가 `received=2 CSV=[1, 1]`인지 보세요. 로거가 첫 결과를 늦게 받으면 `CSV=[0, 1]`이고, 이것도 정상입니다. [기록 예시](tests.md#ros-2-서비스에서-i-04와-t-07-검증)와 비교할 수 있습니다.

## 집기 전에 세 번 촬영하기

```bash
uv run --locked python scripts/bin_recheck.py --out results/recheck
```

한 에피소드에서 6번만 채우고 8번의 바닥 체커보드와 테두리 마커를 차례로 숨깁니다. 에피소드 ID 다음에 나오는 세 줄과 **종료 코드 1**이 예상 결과입니다.

```text
1 SELECT 8
2 REROUTE 7
3 STOP Missing marker IDs: [8]
```

`results/recheck/latest.json`의 `observations`에서 각 촬영의 `photo` 값을 확인하고 `photos`에서 같은 이름의 사진 경로를 찾습니다. 마지막 `target`은 `null`이어야 합니다. 선택을 취소했으므로 팔은 움직이지 않고 안착 사진도 없습니다.

방금 찍은 사진과 [공통 로거](spec/logger.md)의 사건 여섯 건을 [WSL과 Docker](../docker/README.md#재촬영과-집기-전-정지)로 확인합니다. 저장소 루트에서 처음 한 번 `bash scripts/docker.sh build`를 하고 아래 명령을 실행하세요.

```bash
bash scripts/docker.sh replay --recheck --latest
```

방금 출력된 에피소드 ID가 맞는지 확인합니다. [내장 기록의 사건 여섯 줄](demo/recheck.jsonl)과 순서를 비교할 수 있습니다. 촬영 1·2·3에 각각 사건 1·2, 3·4, 5·6이 표시됩니다. 화면 없이 검사할 때는 `--headless`를 추가합니다. 직접 촬영하지 않고 내장 기록을 보려면 `--latest`를 뺍니다.

## 남은 공간에 따라 안착과 정지 확인하기

다음 두 명령은 서로 다른 에피소드로, 위 재촬영 실험과 별개입니다.

```bash
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 --tower --out results/review
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 7 8 --tower --out results/review
```

| 처음 채운 곳 | 예상 출력과 종료 코드 | 확인할 사진 |
| --- | --- | --- |
| 6번 | `PASS bin 8` · 0 | `top.png`에서 7·8번 바닥이 보이고 `settled.png`에서 8번에 상자가 있습니다. |
| 6·7·8번 | `STOP: No empty bin` · 1 (의도한 정지) | `top.png`만 남고 `photos.settled`는 `null`입니다. |

`results/review/<episode_id>/`마다 `episode.json`과 사진이 남습니다. `results/review/latest.json`은 마지막으로 저장을 마친 에피소드입니다. 두 번째 실행 뒤에도 첫 폴더의 안착 사진은 남아 있어야 합니다. `logs/events.jsonl`에는 두 ID의 사건이 남습니다. 집기 전에 멈춘 두 번째 실행은 `logs/results.csv`에 안착 판정 행을 추가하지 않습니다.

더 살펴보려면 [단계별 시각과 위치](demo/bin_stages.csv), [브라우저에서 대조한 결과](monitoring.md#브라우저에서-자세-대조하기), [RViz 2 재생 방법](monitoring.md#rviz-2에서-한-에피소드-재생하기)을 참고하세요.

## 검토 의견 남기기

[세 곳에 이미 상자가 있는 사진](img/bin_demo_stop.png)과 [세 곳을 비우고 조명만 낮춘 사진](img/bin_demo_dim.png)에서 모두 `No empty bin`이 나왔습니다. 실제로 남은 공간이 없는 경우와 사진이 어두워 빈자리를 확인하지 못한 경우를 어떻게 구분하면 좋을까요? [선택 기준](requirements.md#빈-수납장-선택)에서 놓친 반례도 환영합니다.

[이슈](https://github.com/Kwangseok-Won/robo-cleaner/issues)에 `git rev-parse --short HEAD` 결과, 운영체제, 실행 명령, 기대한 결과와 실제 차이를 적어 주세요. 해당 에피소드의 JSON과 사진을 함께 보면 원인을 좁힐 수 있습니다.
