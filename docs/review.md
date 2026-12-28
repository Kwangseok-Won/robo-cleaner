# 외부 검토 가이드 · 빈 수납장 선택과 정지

11일차 준비 · 개발 작성 · QA 검토 · 상태 작성 · v0.1 · 관련 D03–D04, R-02, R-03, R-05

**SO-101이 탑의 맨 위 상자만 옮기고, 빈자리가 없으면 집기 전에 멈추는지 확인합니다.** 설치 없이 보려면 [24초 영상](img/bin_demo.mp4)과 [안착·정지 사진](integration.md)을 비교하세요.

## 한 번 준비하기

[Git](https://git-scm.com/downloads)과 [uv](https://docs.astral.sh/uv/getting-started/installation/)를 설치합니다. uv가 [Python 3.15와 MuJoCo 4.1.0](env.md)을 준비합니다. 실물 로봇, Docker, ROS 2는 필요 없습니다.

```bash
git clone --depth 1 https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
uv sync --locked
```

기본 명령은 `main`을 받습니다. [PR #61](https://github.com/Kwangseok-Won/robo-cleaner/pull/61) 병합 전에 해당 문서까지 받으려면 첫 줄의 `--depth 1` 뒤에 `--branch codex/day11-integration-demo`를 붙입니다.

## 같은 배치에서 두 번 실행하기

화면이 없는 Linux에서는 libEGL이 있으면 먼저 `export MUJOCO_GL=egl`을 실행합니다. 렌더링을 쓸 수 없으면 `uv run --locked python scripts/check_scene.py`로 Scene v0 구성만 확인합니다. 첫 줄은 `5 0.5`, 검사 항목은 모두 `PASS`가 예상값입니다.

```bash
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 --tower --out results/review
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 7 8 --tower --out results/review
```

| 처음 채운 곳 | 예상 출력과 종료 코드 | 확인할 사진 |
| --- | --- | --- |
| 6번 | `PASS bin 8` · 0 | `top.png`에서 7·8번 바닥이 보이고 `settled.png`에서 8번에 상자가 있습니다. |
| 6·7·8번 | `STOP: No empty bin` · 1 (의도한 정지) | `top.png`만 남고 `photos.settled`는 `null`입니다. |

`results/review/<episode_id>/`마다 `episode.json`과 사진이 남습니다. `results/review/latest.json`은 마지막으로 저장을 마친 에피소드입니다. 두 번째 실행 뒤에도 첫 폴더의 안착 사진은 남아 있어야 합니다.

더 살펴보려면 [단계별 시각과 위치](demo/bin_stages.csv), [브라우저에서 대조한 결과](monitoring.md#브라우저에서-자세-대조하기), [RViz 2용 입력 사진과 재생 방법](monitoring.md#rviz-2에서-첫-사진-확인하기)을 참고하세요.

## 검토 의견 남기기

[저조도 사진](img/bin_demo_dim.png)에서도 같은 정지 사유가 나왔습니다. 실제로 모두 찼을 때와 사진에서 빈자리를 확인할 수 없을 때를 어떻게 구분하면 좋을까요? [선택 기준](requirements.md#빈-수납장-선택)에서 놓친 반례도 환영합니다.

[이슈](https://github.com/Kwangseok-Won/robo-cleaner/issues)에 `git rev-parse --short HEAD` 결과, 운영체제, 실행 명령, 기대한 결과와 실제 차이를 적어 주세요. 해당 에피소드의 JSON과 사진을 함께 보면 원인을 좁힐 수 있습니다.
