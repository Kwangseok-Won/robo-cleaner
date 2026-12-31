# 코드 명세 — run.py

> 04 Development · 11일차 · 작성 에이전트 · 검토 개발·QA · 상태 초안 · 근거 11일차 교안 4–6, 12, 14–15쪽, [D04](../tests.md#실행기와-코어-통합-결과), [D06](../software.md#모듈-사이의-데이터-흐름), [공통 로거](logger.md)

[한 에피소드 실행 방법](../integration.md#시드로-한-에피소드-실행하기) · [패키지 코드](../../src/robo_cleaner/run.py) · [교안 경로](../../src/run.py)

실행기 구현 요청에 따라 기존 인수 조건을 유지했습니다. 아래 점검 결과는 개발·QA의 검토 자료입니다.

## 함수

| 함수 | 입력 (단위) | 출력 (단위) | 근거 |
| --- | --- | --- | --- |
| `main(seed)` | 0 이상의 정수. 기본 시드 0. `condition`의 기본값은 `fixed`, `error`의 기본값은 없음 | 사진으로 빈 수납장을 골라 위 상자 한 개를 옮긴 뒤 사건·단계·결과를 기록하고 결과 사전을 반환. 집기 전에 멈추면 `outcome`이 `stop`인 사전을 반환 | [수납장 선택](../multi_bin.md), [기록 요건](../requirements.md#테스트) |
| `cli()` | `--seed`와 선택적인 `--record`, `--condition`, `--error` | 표준 출력에 JSON 한 줄. 시드, 조건, 수납장 번호, 에피소드 ID, 판정·경과 시간(s)·사유·안전 상태·환경. 잘못된 입력이나 기록 실패는 0이 아닌 종료 코드 | 10일차 15–16쪽, 11일차 12·14쪽 |

## 규칙

| 번호 | 코드가 지킬 것 | 확인할 테스트 |
| --- | --- | --- |
| R1 | 교안 경로 `src/run.py`와 패키지 명령 `robo-cleaner`가 같은 실행기를 쓴다. 시드 오류는 기록하기 전에 거절한다. | [실행기 테스트 2건](../../tests/integration/qa_run.py) |
| R2 | 초기 배치는 Python 3.15의 `random.Random(seed).choice([(), (6,), (6, 8)])`로 정한다. 튜플은 사용 중인 수납장 번호다. 0은 6번 사용이다. 배치는 Scene 초기화에만 넘기며 목적지는 사진에서 고른다. 시뮬레이션은 [기존 실험](../../scripts/multi_bin.py)의 실제 동작 반복문과 판정기를 사용한다. | 시드 0 두 번, [시드 1·5](../../tests/integration/test_launcher.py) |
| R2-1 | `--condition`이 `fixed`가 아니면 [배치 코드](../../scripts/bin_layout.py)가 시드로 탑과 수납장의 자리, 찬 수납장을 정한다. `camera`, `warm`, `cold`, `dim`은 같은 배치에 카메라나 빛만 바꾼다. 이때도 배치는 모델에만 넣고 제어에는 사진만 준다. 모르는 조건은 기록하기 전에 거절한다. | [배치와 집계 테스트](../../tests/integration/test_evaluation.py) |
| R2-2 | `--error`를 주면 [오차 코드](../../scripts/bin_errors.py)가 관절 영점, 마찰, 사진 잡음 같은 오차를 한 가지만 더한다. 제어에는 알려 주지 않는다. 크기가 0이면 결과가 그대로여야 한다. 모르는 이름과 음수, 1을 넘는 `lens`·`soft`·`worn`은 기록하기 전에 거절한다. `height`만 아래쪽을 뜻하는 음수를 받는다. | [오차 테스트](../../tests/integration/test_errors.py) |
| R3 | `logs/run_{seed}.csv`에는 이번 에피소드의 실제 단계가 바뀐 첫 시각과 단계만 `t_s,state`로 쓴다. 같은 시각의 다른 단계도 남긴다. 같은 시드의 직전 파일은 완성된 기록으로 교체한다. 에피소드별 사본과 공통 누적 기록은 보존한다. | 시드 0 두 번, [동작 설계](../behavior.md)와 직접 대조 |
| R4 | [공통 기록](../../scripts/bin_record.py)에서 `logs/events.jsonl`과 `logs/results.csv`를 쓴다. 판정을 다시 만들어 추가하지 않는다. ID는 매번 다르지만 같은 환경에서 같은 시드의 단계·시각·결과는 같아야 한다. 정지나 예외를 안착 성공으로 표시하지 않는다. 시작한 뒤에 난 예외에는 `episode_id`를 붙인다. | 시드 0 두 번, [기록 통합 검사](../../tests/integration/test_bin_judgement.py) |
| R4-1 | 집기 전 정지를 입력 오류와 구분한다. 낡거나 잘린 사진으로 멈춘 것도 정지다([전이표](../behavior.md#상태-전이-테이블) 14번). `outcome`은 `stop`, `reason`은 멈춘 까닭으로 돌려주고 종료 코드는 1로 한다. 판정을 요청하지 않으므로 `results.csv`에는 행을 더하지 않고, 출력과 같은 한 줄을 에피소드 폴더의 `summary.json`에 남긴다. 단계 CSV는 R3을 따라 `SELECT` 한 줄로 교체한다. | [시드 103의 정지](../../tests/integration/test_defects.py), [앞선 성공 뒤의 정지](../../tests/integration/test_launcher.py) |
| R4-2 | 그림을 그릴 수 없을 때처럼 판정에 이르지 못한 오류는 `Episode error:` 한 줄과 종료 코드 2로 끝낸다. 에피소드가 시작했으면 그 폴더를 다음 줄에 적는다. 긴 추적 기록을 내지 않는다. | [화면이 없는 Linux](../../tests/integration/test_launcher.py) |
| R4-3 | 동작이 오류 없이 끝났어도 판정기가 실패로 판정하면 동작 실패와 똑같이 끝낸다. `outcome`은 `failure`, `reason`은 판정기가 적은 까닭이고 종료 코드는 1이다. 실패한 단계는 `judged` 사건의 `fault_stage`에 남긴다. 판정기가 이상을 먼저 봤으면 그 단계다. 판정기의 답이 `indeterminate`면 R4-2를 따른다. | [판정기만 찾은 실패](../../tests/integration/test_launcher.py), [평가 표의 단계](../../tests/integration/test_evaluation.py) |
| R5 | `--record`는 영상·경로 재현에 쓸 같은 에피소드의 모델과 단계별 실제 자세를 저장한다. 기록과 제어를 분리한다. | [다시 읽은 모델에서 자세 복원](../../tests/integration/test_launcher.py) |

## 설정값

시뮬레이션 간격은 모델의 `opt.timestep`을 따른다. [수납장 동작 검사](../../scripts/bin_motion.py)가 기존 작업 영역·접촉·안착 기준을 사용한다. 수납장 번호는 배치 조건이다. 교안의 순찰 로봇 예시 주기를 이 팔에 적용하지 않는다.

## 하지 않는 것

- `src/`의 실행기는 MuJoCo를 직접 가져오지 않는다. 실제 좌표를 선택이나 제어에 넘기지 않는다.
- 이번 실행기는 기존 한 상자 실험을 연결한다. 빈손 재시도는 수납장 실험에서 처리한다. 전이표 전체와 여섯 ROS 2 노드는 별도다. [30회 평가](../eval.md)는 이 실행기를 시드마다 부른다.
- 구현 중 QA 테스트를 바꾸지 않는다.

## 확인할 테스트

```bash
uv run --locked pytest -q tests/integration/qa_run.py tests/integration/test_launcher.py
```

두 파일 모두 기본 회귀 검사 대상입니다. 출력 경로는 명령을 실행한 폴더를 기준으로 합니다. 종료 코드는 성공 0, 판정된 동작 실패와 집기 전 정지 1, 잘못된 입력·실행 오류·기록 오류 2입니다. 집기 전 정지는 안착 판정을 만들지 않습니다.

## 점검 결과

최초 인수 검사 2건은 교안 진입점이 없고 잘못된 시드도 허용해 실패했습니다. [추가 검사 10건](../../tests/integration/test_launcher.py)에는 저장 오류 두 가지도 포함합니다. 실행기 검사 12건을 통과했습니다.

| 규칙 | 코드에서 찾은 곳 | 확인 결과 |
| --- | --- | --- |
| R1 | [교안 진입점](../../src/run.py)과 [설치 명령](../../pyproject.toml) → [`cli` → `main`](../../src/robo_cleaner/run.py) | 모듈 실행도 같은 경로를 사용합니다. 시드 오류 때 로그 폴더를 만들지 않습니다. |
| R2 | `main` → [`build`, `sense`, `plan`](../../scripts/multi_bin.py) | 시드 0·1·5에서 8·6·7번을 골랐습니다. 초기 점유 번호는 모델을 만들 때만 사용합니다. |
| R2-1 | `_fixture` → [`draw`, `arrange`](../../scripts/bin_layout.py) → [`run`의 `arrange`](../../scripts/multi_bin.py) | 시드 104의 배치가 다섯 조건에서 같습니다. 카메라 자세는 `camera`에서만 바뀝니다. |
| R2-2 | `_fixture` → [`prepare`](../../scripts/bin_errors.py) → [`run`의 `arrange`, `spoil`](../../scripts/multi_bin.py) | 아홉 가지 오차 모두 크기가 0이면 시드 1003의 결과가 그대로입니다. 두 배 무거운 상자의 모델은 처음부터 그 무게로 컴파일한 모델과 수치 배열이 모두 같습니다. 1.2배와 1.5배는 마지막 자리의 반올림만 다릅니다. |
| R3 | [`BinRecord.emit`](../../scripts/bin_record.py) → `_publish` | 0초의 선택과 대기를 포함해 15행입니다. 같은 시드로 다시 실행해도 첫 사본은 유지합니다. |
| R4 | `BinRecord.finish` → [`write_result`](../../src/robo_cleaner/logging/logger.py) | 시드 0을 두 번 실행해 ID가 다른 두 행을 확인했습니다. 손상된 결과 파일에 이어 쓸 때는 새 단계 CSV를 공개하지 않습니다. 재생 자료나 `summary.json` 저장, CSV 교체가 실패하면 최신 상태는 `ERROR`입니다. 집기 전에 멈춘 에피소드도 같습니다. |
| R4-1 | [`_execute`의 `StartError`](../../scripts/multi_bin.py) → `main` → `cli` | 세 곳이 모두 찬 시드 103이 `"outcome": "stop"`과 종료 코드 1로 끝나고 `results.csv`를 만들지 않습니다. `summary.json`은 출력과 같습니다. 같은 시드로 성공한 뒤에 멈춰도 `logs/run_103.csv`에는 이번 단계만 있습니다. |
| R4-2 | [`cli`](../../src/robo_cleaner/run.py)의 마지막 예외 처리 | `DISPLAY`와 `MUJOCO_GL`이 없으면 `FatalError`를 한 줄로 알리고 2로 끝납니다. 고치기 전에는 판정된 실패와 같은 1이었습니다. |
| R4-3 | [`_execute`의 마지막 판정](../../scripts/multi_bin.py) → `main` → `cli` | 판정기의 표본에만 아래 상자의 낙하와 영역 이탈을 넣고, 시간 제한은 판정기에서만 1초로 줄였습니다. 세 경우 모두 `"outcome": "failure"`와 종료 코드 1로 끝나고 `summary.json`이 남습니다. 고치기 전에는 `Episode error`와 2였습니다. 운반의 첫 표본에만 넣으면 `fault_stage`와 평가 표의 `stage`가 모두 `carry`입니다. 동작이 스스로 멈춘 시간 초과, 놓침, 안착 실패에서도 두 값이 같습니다. |
| R5 | [`snapshot`, `save_frames`](../../scripts/compare_episodes.py) | 저장한 모델로 첫 자세, 중간 자세와 끝 자세를 복원해 상자 중심을 대조했습니다. 두 파일과 `summary.json`의 SHA-256, 에피소드 ID는 `recording.json`에 있습니다. |
