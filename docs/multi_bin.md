# 수납장 2개와 3개에서 빈 곳 고르기

04 Development · 시뮬레이션·개발 작성 · QA 검토 · 상태 작성 · v0.10 · 관련 R-02, R-03, R-05, R-06

**6번에는 이미 상자가 있습니다.** SO-101이 단안 카메라 사진 한 장에서 빈 수납장 7번과 8번을 찾았습니다. 탑에 더 가까운 8번을 골라 맨 위 상자만 옮겼습니다.

| 집기 전 · 왼쪽 아래가 6번, 왼쪽 위가 7번, 오른쪽이 8번 | 8.30초 후 · 6번과 아래 상자는 제자리에 |
| :---: | :---: |
| ![6번의 격자는 가려지고 7번과 8번은 모두 보이는 카메라 입력](img/bin_input.png) | ![5번 상자가 8번 바닥에 놓인 모습](img/bin_result.png) |

## 수납장 선택 3단계

목적지 번호는 [지정할 수도, 지정하지 않을 수도 있습니다](roadmap.md#수납장-선택-난이도). 지정하지 않으면 다음 순서로 고릅니다. 수납장 한 개와 상자 한 개로 시작하는 쉬운 순서도 그 표에 있습니다.

1. **번호를 읽습니다.** 수납장 바닥에 붙인 마커는 상자에 가려집니다. 그래서 [테두리 받침](setup.md#수납장-두-개와-세-개)에 번호를 붙입니다. 사진에서 상판 1–4번으로 카메라 자세를 구하고, 5번 상자와 각 받침 중심을 찾습니다. 받침에서 마커가 향한 쪽으로 80mm 떨어진 곳을 수납장 중심으로 어림합니다. 필요한 번호가 빠지면 사진을 두 배로 키워 그 번호만 한 번 더 찾습니다.
2. **빈 곳을 찾습니다.** 640×480 사진에서 수납장 바닥의 흑백 격자 36칸을 봅니다. 칸마다 중앙 3×3픽셀 모두가 [밝기 기준](../config/robo_cleaner.toml)에 맞아야 합니다. 검정은 80 이하, 흰색은 135 이상입니다. 하나라도 불확실하면 그 수납장을 제외합니다. 모두 맞으면 격자 안쪽 모서리 25개의 자리로 중심을 다시 잽니다. 모서리가 인쇄한 격자에서 1.5mm 넘게 벗어나도 제외합니다.
3. **갈 수 있는 곳을 고릅니다.** 상자 중심에서 수평 거리가 짧은 순으로 경로를 계산합니다. 거리가 같으면 작은 번호가 먼저입니다. 경로를 만들 수 없으면 다음 빈 곳을 봅니다. 손목 굽힘이 한계에 닿으면 집게를 1° 기울여 지나갑니다. 옮기는 동안 상자가 뒤로 밀리는 만큼 목표를 미리 옮겨 둡니다. 지정한 번호로 보낼 때는 다른 곳으로 바꾸지 않습니다.

필요한 마커가 빠지거나 중복되면 집지 않습니다. 빈 곳이 없거나 어느 곳에도 닿을 수 없을 때도 팔을 움직이지 않습니다.

[휴대폰 한 대와 마커 한 장으로](one_mark.md) 이 마커와 격자 11장을 대신할 수 있습니다. 명령에 `--marks one`을 붙입니다. 이 페이지의 실험은 지금의 마커를 모두 씁니다.

## 집기 전 세 번 촬영하기

6번을 채우고 5번 상자를 탑 위에 둡니다. [재촬영 실험](../scripts/bin_recheck.py)은 같은 Scene과 대기 자세를 유지한 채 8번의 표식을 하나씩 숨깁니다. 매번 상부 카메라로 새로 찍고 **그 사진만으로** 번호, 빈자리와 경로를 구합니다. 직전 선택은 목적지가 바뀌었는지 표시할 때만 씁니다.

| 촬영 | 새 사진에서 확인한 내용 | 판단과 RViz 2 화면 |
| --- | --- | --- |
| 1 · `top` | 7번과 8번의 격자가 보임 | [8번 선택](img/recheck_select.png) · 두 곳 중 상자에 더 가까움 |
| 2 · `no_grid` | 8번 바닥의 체커보드 36칸을 모두 숨김. 8번 테두리 번호는 보임 | [7번 우회](img/recheck_reroute.png) · 7번만 빈자리로 확인 |
| 3 · `no_marker` | 8번의 테두리 마커도 숨김. 7번은 여전히 보임 | [집기 전 정지](img/recheck_stop.png) · 필수 번호가 빠져 이전 목표 취소 |

```bash
uv run --locked python scripts/bin_recheck.py
uv run --locked python scripts/bin_recheck.py --tag 4x4 --out results/recheck_4x4
```

두 마커 종류에서 모두 `SELECT 8 → REROUTE 7 → STOP`을 확인했습니다. 이때 종료 코드는 1이고 사유는 `Missing marker IDs: [8]`입니다. 실행 오류는 2입니다. 세 사진의 시뮬레이션 시각은 모두 0초입니다. 경로만 다시 계산하므로 팔과 상자 위치는 그대로입니다.

기본 출력은 `results/recheck/latest.json`과 에피소드별 폴더입니다. `observations[].seq`와 `photo`로 촬영 순서와 사진을 찾습니다. 세 번째에는 `target`과 `empty`가 모두 `null`입니다. 집지 않았으므로 `result`와 `photos.settled`도 `null`입니다. [자동 테스트](../tests/integration/test_bin_recheck.py)에서 확인한 정지 조건은 안착 성공률과 따로 기록합니다.

[공통 로거](spec/logger.md)는 `logs/events.jsonl`에 같은 에피소드 ID로 여섯 줄을 남깁니다. `photo`는 `--out`으로 정한 폴더를 기준으로 한 사진 경로입니다. [내장 에피소드의 원본 여섯 줄](demo/recheck.jsonl)을 내려받아 대조할 수 있습니다. 한 사진은 사건 두 건에 대응하므로 시각만으로 사건을 합치지 않습니다.

| 촬영 `capture_seq` | 사건 `seq` | [전이표](behavior.md#상태-전이-테이블) | 두 번째 사건에서 확인할 값 |
| --- | --- | --- | --- |
| 1 | 1·2 | 01 → 10 | `bin_id=8` |
| 2 | 3·4 | 01 → 10 | `bin_id=7` |
| 3 | 5·6 | 14 → 22 | `bin_id=null` · 정지 사유 보존 |

[WSL에서 바로 재생](../docker/README.md#재촬영과-집기-전-정지)하려면 첫 번째 실행처럼 기본 출력 위치에 기록하고 `bash scripts/docker.sh replay --recheck --latest`를 실행합니다. `--latest`를 생략하면 이미지에 포함된 기록을 봅니다.

## 실행

저장소 루트에서 한 번에 한 에피소드씩 실행합니다. 화면이 없는 Linux에서는 먼저 `export MUJOCO_GL=egl`을 실행합니다.

```bash
uv run --locked python scripts/multi_bin.py --bins 2 --target 7
uv run --locked python scripts/multi_bin.py --bins 2 --target 7 --swap --tag 4x4
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 --tower --out results/bins
```

- `--occupied 6`은 사진을 찍기 전에 6번에 무표식 상자를 넣습니다. [인식과 제어](../scripts/multi_bin.py)는 어디에 상자를 넣었는지 전달받지 않습니다.
- `--tower`를 빼면 상판에서 집습니다. `--swap`은 6번과 7번의 위치를 맞바꿉니다. 기본 마커는 AprilTag입니다.
- `--out`은 사진과 에피소드별 JSON을 저장할 폴더입니다. 생략해도 명령줄로 실행하면 공통 로거에 사건과 판정 결과를 기록합니다. Python에서 `multi_bin.run()`을 직접 부를 때는 `log=True`로 공통 기록을 켭니다.

## 에피소드별 기록

**같은 출력 폴더를 다시 써도 사진이 섞이지 않습니다.** 위의 마지막 명령으로 8번에 상자를 넣은 뒤 세 곳을 모두 채워 다시 실행해 보세요.

```bash
uv run --locked python scripts/multi_bin.py --bins 3 --occupied 6 7 8 --tower --out results/bins
```

`STOP: No empty bin`이 나오면 집기 전에 멈춘 것입니다. `results/bins/latest.json`을 열어 `status`와 `stop_reason`을 확인합니다.

| 상태 | 종료 코드 | 기록에서 볼 것 |
| --- | ---: | --- |
| `PASS` | 0 | `result.target`은 선택한 수납장 번호입니다. `stop_reason`은 `null`입니다. |
| `STOP` | 1 | 위 예에서는 `stop_reason`이 `No empty bin`입니다. `result`와 `photos.settled`는 `null`입니다. |
| `ERROR` | 2 | 저장 오류 등으로 실행을 마치지 못했습니다. 기록 자체를 쓰지 못하면 터미널에서 원인을 확인합니다. |

- 한 번 실행할 때마다 고유 ID(`episode_id`)를 부여합니다. `<episode_id>/episode.json`에 기록을 남기고, 마지막으로 저장을 마친 기록을 `latest.json`에도 씁니다.
- `photos.top`은 집기 전 입력, `photos.settled`는 안착 후 사진입니다. 각 사진에는 `--out` 기준 상대 경로(`path`), 촬영 시각(`captured_at`, UTC), 시뮬레이션 시각(`sim_time_s`, 초)이 있습니다. 저장한 사진이 없으면 해당 값은 `null`입니다.
- 이전 버전이 출력 폴더 바로 아래에 남긴 `top.png`와 `settled.png`는 `legacy-*` 폴더로 옮겨 보존합니다.

**공통 기록** · [기록 처리](../scripts/bin_record.py)는 같은 `episode_id`로 수납장 선택, 단계 시작, 정지 사유와 판정을 `logs/events.jsonl`에 남깁니다. 집게를 닫기 시작할 때 `attempt`를 0에서 1로 올립니다. 판정이 끝나면 `logs/results.csv`에서 같은 ID의 결과를 한 행 찾을 수 있습니다.

| 어떤 상황인가 | 사건에서 볼 것 | 결과 CSV |
| --- | --- | --- |
| 8번에 안착 | `SELECT` → 대기부터 `settle`까지 → `FINISH` | `success` 한 행 |
| 판정 요청이 두 번 연속 거절됨 | `FINISH`의 `error`에 `judge_unavailable`과 `r06=failure`를 기록하고 `ERROR`로 종료 | 결과 없음 |
| 판정에 필요한 표본이 빠짐 | `FINISH`에 `missing_samples`를 남기고 `ERROR`로 종료 | `indeterminate` 한 행 |
| 동작은 끝났지만 판정기가 낙하, 영역 이탈, 시간 초과를 찾음 | `FINISH`의 `judged`에 까닭을 남기고 `STOP`으로 종료 | `failure` 한 행 |
| 운반 중 상자를 놓침 | `carry`의 `stopped`에 `Lost grip at carry`를 남긴 뒤 `FINISH` | `failure` 한 행 |
| 집기 전에 빈 곳을 확인하지 못함 | `SELECT`에서 `stopped`, 시도 0회 | 판정을 요청하지 않아 결과 없음 |

`episode.json`의 `STOP`만 보고 운반 실패 여부를 정할 수 없습니다. [재촬영 실험](#집기-전-세-번-촬영하기)도 집기 전에 멈춰 사건 여섯 건만 남깁니다.

### 8번 안착과 운반 실패 재생

```bash
uv run --locked python scripts/compare_episodes.py
```

두 번 모두 6번에만 미리 상자를 두고 탑에서 집습니다. 두 번째에만 운반 중 집게를 일찍 열어 실패를 재현합니다. 첫 실행에서 8.300초에 8번 안착, 두 번째 실행에서 5.350초에 운반 중 접촉 상실을 확인했습니다. [판정과 기록 테스트](tests.md#i-04와-t-07-판정-및-기록-검증)는 두 결과의 ID와 행 수를 확인합니다.

[비교 실험](../scripts/compare_episodes.py)은 `results/compare/`에 사진과 에피소드별 JSON 외에 `compare.json`과 `model.mjb`를 만듭니다. 이 두 파일은 다시 실행하면 새 에피소드 쌍으로 교체됩니다. [웹과 RViz 2에서 같은 두 실행을 비교](review.md#8번-안착과-운반-실패-비교하기)하려면 두 화면을 열기 전에 실험을 한 번만 실행하세요.

## MuJoCo 결과

두 마커 방식(AprilTag, ArUco)과 두 출발 위치(상판, 두 층 탑)를 조합했습니다. 각 조합에서 수납장 두 개, 세 개, 두 개의 자리를 맞바꾼 배치를 확인했습니다.

| 조건 | 배치별 경우의 수 × 4 | 결과 |
| --- | ---: | --- |
| 모두 비우고 번호 지정 | (2 + 3 + 2) × 4 | 28건 모두 지정한 바닥에 안착 |
| 적어도 한 곳이 비었을 때 자동 선택 | (3 + 7 + 3) × 4 | 52건 모두 가장 가까운 빈 곳에 안착 |
| 모두 찼을 때 자동 선택 | (1 + 1 + 1) × 4 | 12건 모두 집기 전 중단 |

[동작 검사](../scripts/bin_motion.py)는 5ms마다 접촉과 위치를 확인합니다. 상판에서 7.30초, 탑에서 8.30초가 걸렸습니다. 운반 중 벽 위 여유는 최소 21.625mm였습니다. 마지막 0.5초 동안 선택한 바닥과 접촉했고 수평 중심 오차는 최대 2.703mm였습니다. 상자 하나를 상판에서 옮길 때는 집게가 열리며 상자를 2–3mm 끌고 가므로, 12월 31일부터 그만큼 [미리 옮겨 놓습니다](../config/robo_cleaner.toml). 아래 상자는 최대 0.348mm, 미리 담긴 상자는 최대 0.393mm 움직였습니다.

**확인한 범위**는 [고정 배치](scene.md#실험별-배치)와 같은 규격의 단색 상자 한 개를 옮기는 동작입니다. 작은 물체가 격자 검사 지점 사이에 놓이면 놓칠 수 있습니다. 탑과 수납장의 자리와 방향을 조금씩 흔든 결과는 [v0.9.1 릴리스 노트](release.md#평가-결과)에 있습니다. 5°를 넘게 돌아간 수납장, 연속 수납과 실물 조명은 검증하지 않았습니다.

[합격 기준](requirements.md#빈-수납장-선택) · [테스트 항목](tests.md#빈-수납장-선택) · [통합 테스트](../tests/integration/test_multi_bin.py)
