# robo-cleaner · 책상 정리 로봇팔 v0.9.1

**두 층으로 쌓은 상자에서 위 상자를 빈 수납장으로 옮기는 SO-101 로봇팔의 MuJoCo 시뮬레이션입니다.** 카메라 사진에서 상자와 빈 수납장을 찾고, 빈 곳을 확인하지 못하면 집지 않습니다. 명령 한 줄로 한 에피소드를 실행하고 결과를 한 줄로 남깁니다. 실물 로봇팔에서는 실행하지 않았습니다. v1.0은 [카메라 한 대와 흑백 A4 한 장으로 같은 일을 할 때](docs/release.md#v10의-조건) 냅니다.

| 카메라가 본 책상 · 6번은 이미 찼음 | 8.3초 뒤 · 8번에 놓음 |
| :---: | :---: |
| ![위에서 찍은 사진. 수납장 세 개와 두 층으로 쌓은 상자가 있고, 맨 아래 6번 수납장에는 상자가 들어 있습니다](docs/img/bin_input.png) | ![위 상자가 8번 수납장에 들어가고 아래 상자는 제자리에 남은 모습](docs/img/bin_result.png) |

[한 페이지 요약](docs/one_page.md) · [영상](docs/demo/day11/bin8.mp4) · [평가 결과](docs/eval.md) · [알려진 문제](docs/release.md#알려진-문제) · [문서 안내](docs/README.md)

아래 순서대로 설치하고, 한 번 실행하고, 남은 기록을 찾아봅니다.

## 필요한 것

- Windows 11이나 Linux. v0.9.1은 Linux에서만 평가했습니다.
- [git](https://git-scm.com/downloads)과 [uv](https://docs.astral.sh/uv/getting-started/installation/). 설치한 뒤에는 터미널을 새로 엽니다. uv가 이미 있으면 최신으로 올립니다. 공식 설치 파일로 깔았으면 `uv self update`, 패키지 관리자로 깔았으면 그 관리자(예: `pipx upgrade uv`)로 올립니다. 오래된 uv는 Python 3.15의 테스트 판을 받습니다.
- Python 3.15, MuJoCo 4.1.0, NumPy 2.5.5. uv가 받으므로 따로 설치하지 않습니다([개발 환경 명세](docs/env.md)).
- 디스크 여유 약 1GB.
- 화면이 없는 Linux에서는 그림 라이브러리도 설치합니다. Ubuntu와 Debian은 `sudo apt update && sudo apt install libegl1 libgl1`입니다. `apt`가 없는 배포판에서는 `libEGL.so.1`과 `libGL.so.1`이 든 패키지를 그 배포판의 방법으로 설치합니다.

<a id="처음-한-번"></a>

## 설치 (처음 한 번)

1. 저장소를 받습니다. `git clone https://github.com/Kwangseok-Won/robo-cleaner.git`
2. 폴더로 들어갑니다. `cd robo-cleaner`
3. 환경을 만들고 패키지를 설치합니다. `uv sync --locked`
4. 버전을 확인합니다. `uv run --locked python -c "import mujoco, numpy; print(mujoco.__version__, numpy.__version__)"`

마지막에 `4.1.0 2.5.5`가 나오면 됩니다.

## 실행

저장소 폴더에서 실행합니다. 터미널을 새로 열었으면 받아 둔 `robo-cleaner` 폴더로 먼저 들어갑니다. 화면이 없는 Linux에서는 터미널을 열 때마다 `export MUJOCO_GL=egl`도 실행합니다.

```bash
uv run --locked python src/run.py --seed 200 --condition layout
```

- `--seed`는 물건의 배치를 정하는 번호입니다. 번호와 조건이 같으면 배치도 같습니다. `--condition layout`은 [30회 평가](docs/eval.md#평가-조건)처럼 자리와 각도까지 조금씩 바꿉니다.
- 한 번에 하나씩 실행합니다. 모든 실행이 같은 기록 파일에 씁니다.

## 정상이면 이렇게 나옵니다

```json
{"seed": 200, "condition": "layout", "bin_id": 7, "episode_id": "…", "outcome": "success", "elapsed_s": 8.3, "reason": "", "safety": "clear", "environment": "core"}
```

`outcome`이 `success`면 [요구사항](docs/requirements.md#빈-수납장-선택)을 지킨 에피소드입니다. 여기서는 위 상자를 7번 수납장에 놓았고 시뮬레이션의 시각으로 8.3초가 걸렸습니다. `episode_id`는 실행할 때마다 다릅니다. 앞에 나오는 `WARNING: Attaching a spec with an empty prefix …`는 신경 쓰지 않아도 됩니다.

상태 기록은 `logs/run_200.csv`에 남습니다. 단계마다 시작한 시각(초)이 한 줄씩 적힙니다.

<details>
<summary>시드 200의 단계 15개</summary>

```csv
t_s,state
0.0,SELECT
0.0,standby
0.005,unfold
1.505,prepare
2.505,approach
3.505,descend
4.105,close
4.505,hold
4.605,lift
5.205,carry
6.405,lower
7.005,release
7.305,retreat
7.805,settle
8.3,FINISH
```

`SELECT`에서 수납장을 고르고 `FINISH`에서 판정합니다. 그 사이는 팔이 움직이는 순서입니다. [단계마다 하는 일](docs/control.md#움직이는-동안에는-왜-더-뒤처지나)

</details>

## 기록은 어디에 남나

**`logs/`와 `results/`는 Git에 올리지 않습니다.** 없으면 실행할 때 생깁니다. 근거로 남길 기록만 골라 [`docs/demo/`](docs/demo/)에 복사합니다.

```mermaid
flowchart LR
    run(["src/run.py --seed 200"]) --> line["화면에 한 줄<br/>outcome과 까닭"]
    run --> logs
    run --> runs
    subgraph logs["logs/"]
        states["run_200.csv<br/>단계마다 시작한 시각"]
        events["events.jsonl<br/>무엇을 보고 무엇을 했나"]
        verdicts["results.csv<br/>판정한 에피소드마다 한 줄"]
    end
    subgraph runs["results/runs/"]
        photos["사진<br/>집기 전과 놓은 뒤"]
        copies["출력과 단계의 사본"]
    end
    line -.->|"success가 아니면"| book["운영 절차에서<br/>까닭을 찾음"]
    logs -.-> page["실행 로그 화면에서<br/>사진과 함께 봄"]
    runs -.-> page
```

| 파일 | 무엇이 적히나 | 다시 실행하면 |
| --- | --- | --- |
| `logs/run_200.csv` | 단계마다 시작한 시각. 이름의 숫자는 시드입니다 | 시드가 같으면 새 결과로 바뀜 |
| `logs/events.jsonl` | 한 줄에 사건 하나. 사진에서 찾은 자리, 고른 수납장, 단계의 시작, 멈춘 까닭 | 뒤에 이어 적음 |
| `logs/results.csv` | 판정한 에피소드마다 한 줄. 판정기가 정한 결과와 까닭. 집기 전에 멈추면 없습니다 | 뒤에 이어 적음 |
| `results/runs/<episode_id>/` | `top.png`(집기 전), `settled.png`(놓은 뒤), `summary.json`(화면에 나온 한 줄), `run_200.csv`(단계의 사본), `episode.json`(시각과 사진 목록) | 폴더가 새로 생김 |
| `results/runs/latest.json` | 마지막으로 끝난 에피소드의 `episode.json` | 새 결과로 바뀜 |
| `MUJOCO_LOG.TXT` | MuJoCo가 낸 경고. 지금은 위의 `WARNING` 한 줄뿐이라 보지 않아도 됩니다 | 뒤에 이어 적음 |

**여러 파일을 잇는 것은 `episode_id`입니다.** 화면에 나온 ID로 `logs/events.jsonl`, `logs/results.csv`와 `results/runs/`에서 찾습니다. `logs/run_200.csv`에는 ID가 없습니다. 같은 시드를 다시 실행했으면 그 에피소드의 폴더에 있는 사본을 봅니다.

성공하지 못해도 기록은 남습니다. 끝난 모습에 따라 남는 것이 다릅니다.

| `outcome` | 종료 코드 | `logs/run_<시드>.csv` | `logs/results.csv` | `settled.png` |
| --- | ---: | --- | --- | --- |
| `success` · 상자를 놓음 | 0 | `FINISH`까지 | 한 줄 | 있음 |
| `stop` · 집기 전에 멈춤 | 1 | `SELECT`만 | 없음 | 없음 |
| `failure` · 움직이다가 실패함 | 1 | 멈춘 단계까지, 끝에 `FINISH` | 한 줄 | 없음 |
| 없음 · `Episode error`가 나옴 | 2 | 지난번 결과가 그대로 있을 수 있음 | 대개 없음 | 대개 없음 |

- 종료 코드는 실행한 바로 뒤에 봅니다. Linux는 `echo $?`, PowerShell은 `$LASTEXITCODE`입니다.
- 빈 수납장이 없어서 나온 `stop`은 고장이 아니라 맞는 결과입니다. 판정할 동작이 없어서 `logs/results.csv`에는 적지 않습니다.
- 멈춘 까닭은 [운영 절차의 표](docs/runbook.md#멈추거나-실패하면)에서 찾습니다.
- 상자를 집지 못하면 사진을 다시 찍습니다. 첫 번째 뒤에는 `rescan_1.png`, 두 번째 뒤에는 `rescan_2.png`가 같은 폴더에 남습니다.
- [개발 서버](docs/web_pages.md#열기)로 [실행 로그 화면](docs/web_pages.md#실행하는-동안-보기)을 열면 사건과 사진을 나란히 봅니다. `--record`를 붙여 실행한 에피소드는 [3D 자세](docs/web_pages.md#사진과-3d-자세-함께-보기)도 나옵니다.
- 남에게 3D로 보이려면 처음부터 `--record`를 붙여 실행하고 [파일 하나로 만들어](docs/monitoring.md#한-에피소드를-파일-하나로-만들기) 보냅니다.

## Scene과 제어

[`scenes/top_box.xml`](scenes/top_box.xml)이 책상과 두 층으로 쌓은 상자입니다. 로봇은 [`models/`](models/README.md)의 SO-101입니다. 수납장을 세 개로 늘리고 번호와 격자를 붙이는 것은 [`scripts/multi_bin.py`](scripts/multi_bin.py)가 실행할 때 합니다. [실험별 배치](docs/scene.md#실험별-배치)

로봇은 멈춰서 사진을 한 장 찍고, 경로를 한 번에 계산한 뒤, 관절마다 PD 위치 제어(PID에서 적분을 뺀 방식)로 따라갑니다. 모델 예측 제어(MPC), 강화학습, VLM은 쓰지 않습니다. [제어 방식과 쓰지 않는 까닭](docs/control.md)

## 처음 설치 테스트에서 고친 것

- 새 Ubuntu에서 실행이 끊겼습니다. 그림 라이브러리 두 개를 필요한 것에 더했습니다.
- uv 0.11이 Python 3.15.0b4를 받았습니다. uv를 먼저 최신으로 올리게 했습니다.
- 그림을 그리지 못하면 긴 오류가 나왔습니다. 한 줄로 줄이고 [대응 표](docs/runbook.md#실행이-안-될-때)에 넣었습니다.

만들지 않은 사람이 해 보는 테스트와 Windows에서 하는 테스트는 남아 있습니다.

## 더 읽을 것

문서마다 무엇이 적혀 있는지는 [문서 안내](docs/README.md)에 있습니다.

| 하려는 일 | 볼 문서 |
| --- | --- |
| 무엇을 만들었는지 한눈에 보기 | [한 페이지 요약](docs/one_page.md) · [읽는 순서](docs/structure.md#처음-볼-때-읽는-순서) |
| 매일 실행하고, 멈추면 까닭 찾기 | [운영 절차](docs/runbook.md) |
| 되는 것과 [알려진 문제](docs/release.md#알려진-문제) 보기 | [릴리스 노트](docs/release.md) · [30회 평가](docs/eval.md) · [결함 기록](docs/defects.md) |
| 왜 이렇게 만들었는지 보기 | [요구사항](docs/requirements.md) · [시스템 구조](docs/architecture.md) · [제어 방식](docs/control.md) · [개발 이력](docs/history.md) |
| 코드를 고치기 | [구조 대응표](docs/structure.md) · [모듈을 만드는 순서](docs/spec/README.md) · [테스트 목록](docs/tests.md) |
| 실물로 옮기기 | [실물 준비](docs/setup.md) · [카메라](docs/camera.md) · [구동과 전원](docs/drive.md) · [PC](docs/env.md#실물까지-움직일-pc) · [파일럿 제안](docs/pilot.md) |
| 브라우저로 보기 | [웹 화면](docs/web_pages.md) · [관제 화면 검토](docs/monitoring.md) |
| 다음에 할 일 보기 | [로드맵](docs/roadmap.md) |
| 모든 문서와 버전 보기 | [산출물 목록](docs/register.md) · [개발 기록](docs/dev_log.md) |

## 라이선스

Copyright (C) 2026 Kwangseok-Won and contributors

코드, 설정과 문서는 [GNU AGPL 3판 또는 그 이후 판](LICENSE)(`AGPL-3.0-or-later`)으로 공개합니다. 누구나 쓰고 고칠 수 있습니다. 남에게 주거나 고친 판을 네트워크로 쓰게 하면, 받거나 쓰는 사람에게 그 소스도 같은 조건으로 줍니다. 쓰기 전에 [지킬 것 세 가지](docs/licenses.md)를 읽습니다. 보증은 없습니다.

SO-101 모델(Apache-2.0)과 교안의 그림처럼 [우리가 만들지 않은 것](docs/licenses.md#우리가-만들지-않은-것)에는 적용하지 않습니다.

---

<sub>07 Deployment · 16일차 · 시뮬레이션·운영 작성 · 팀 전원 검토 · 상태 작성 · v0.3 · 관련 R-06</sub>
