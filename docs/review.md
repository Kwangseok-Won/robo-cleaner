# 외부 검토 가이드 · 빈 수납장 선택과 정지

11일차 준비 · 개발 작성 · QA 검토 · 상태 작성 · v0.3 · 관련 D03–D04, R-02, R-03, R-05

**8번을 골랐던 SO-101이 새 사진을 보고 7번으로 바꾼 뒤 집기 전에 멈추는지 확인합니다.** 설치 없이 [세 장의 RViz 2 화면](monitoring.md#rviz-2에서-한-에피소드-재생하기)을 보거나 [별도 안착·정지 영상 24초](img/bin_demo.mp4)과 비교하세요.

## 한 번 준비하기

[Git](https://git-scm.com/downloads)과 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치합니다. uv가 [Python 3.15와 MuJoCo 4.1.0](env.md)을 준비합니다. 아래 MuJoCo 실험에는 실물 로봇, Docker, ROS 2가 필요 없습니다.

```bash
git clone --depth 1 --branch codex/logger-u09 https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync --locked
```

[PR #62](https://github.com/Kwangseok-Won/robo-cleaner/pull/62)의 시연 브랜치입니다. 변경이 `main`에 반영된 뒤에는 첫 줄에서 `--branch codex/logger-u09`를 뺍니다.

## 집기 전에 세 번 촬영하기

화면이 없는 Linux에서 libEGL을 쓸 때는 먼저 `export MUJOCO_GL=egl`을 실행합니다.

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

## 같은 배치에서 두 번 실행하기

다음 두 명령은 서로 다른 에피소드로, 위 재촬영 실험과 별개입니다.

```bash
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 --tower --out results/review
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 7 8 --tower --out results/review
```

| 처음 채운 곳 | 예상 출력과 종료 코드 | 확인할 사진 |
| --- | --- | --- |
| 6번 | `PASS bin 8` · 0 | `top.png`에서 7·8번 바닥이 보이고 `settled.png`에서 8번에 상자가 있습니다. |
| 6·7·8번 | `STOP: No empty bin` · 1 (의도한 정지) | `top.png`만 남고 `photos.settled`는 `null`입니다. |

`results/review/<episode_id>/`마다 `episode.json`과 사진이 남습니다. `results/review/latest.json`은 마지막으로 저장을 마친 에피소드입니다. 두 번째 실행 뒤에도 첫 폴더의 안착 사진은 남아 있어야 합니다.

더 살펴보려면 [단계별 시각과 위치](demo/bin_stages.csv), [브라우저에서 대조한 결과](monitoring.md#브라우저에서-자세-대조하기), [RViz 2 재생 방법](monitoring.md#rviz-2에서-한-에피소드-재생하기)을 참고하세요.

## 검토 의견 남기기

[저조도 사진](img/bin_demo_dim.png)에서도 만석일 때와 같은 `No empty bin`이 나왔습니다. 실제로 모두 찼을 때와 사진에서 빈자리를 확인할 수 없을 때를 어떻게 구분하면 좋을까요? [선택 기준](requirements.md#빈-수납장-선택)에서 놓친 반례도 환영합니다.

[이슈](https://github.com/Kwangseok-Won/robo-cleaner/issues)에 `git rev-parse --short HEAD` 결과, 운영체제, 실행 명령, 기대한 결과와 실제 차이를 적어 주세요. 해당 에피소드의 JSON과 사진을 함께 보면 원인을 좁힐 수 있습니다.
