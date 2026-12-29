# 운영 절차 · 매일 돌리고, 멈추면 무엇부터 보나

07 Deployment · 15일차 · 시뮬레이션·운영 작성 · 팀 전원 검토 · 상태 작성 · v0.1 · 관련 R-02–R-06

[설치와 첫 실행](../README.md#처음-한-번) · [알려진 문제](release.md#알려진-문제) · [결함 기록](defects.md)

v1.0 시뮬레이션을 매일 돌리는 사람을 위한 절차입니다. 만든 사람이 없어도 이 순서대로 하면 됩니다. 실물에서 할 일은 [맨 아래](#비상-정지)에 따로 적었습니다.

## 매일 돌리는 순서

1. **받은 그대로인지 봅니다.** 저장소 폴더에서 `git status --short`를 실행해 아무것도 나오지 않는지 봅니다.
2. **실행합니다.** 시드는 오늘 날짜로 정합니다. 1월 5일이면 `105`입니다.

   ```bash
   uv run --locked python src/run.py --seed 105 --condition layout
   ```

3. **출력에서 `outcome`을 봅니다.**

   | `outcome` | 뜻 | 할 일 |
   | --- | --- | --- |
   | `success` | 상자를 빈 수납장에 놓았습니다 | 끝입니다. `bin_id`가 수납장 번호입니다 |
   | `stop` | 집기 전에 멈췄습니다. 팔은 움직이지 않았습니다 | [집기 전에 멈췄을 때](#집기-전에-멈췄을-때) |
   | `failure` | 움직이다가 실패했습니다 | [움직이다가 실패했을 때](#움직이다가-실패했을-때) |
   | 없음. `Episode error`가 나옴 | 실행하거나 기록하지 못했습니다 | [실행이 안 될 때](#실행이-안-될-때) |

4. **사진을 봅니다.** 출력의 `episode_id`와 이름이 같은 폴더가 `results/runs/`에 있습니다. `top.png`는 집기 전이고 `settled.png`는 놓은 뒤입니다. 실패하면 `settled.png`가 없습니다.
5. **기록을 확인합니다.** `logs/results.csv`의 마지막 줄이 이번 결과입니다. `stop`은 판정할 동작이 없어서 이 파일에 남지 않고 `logs/events.jsonl`에 남습니다.

## 멈추거나 실패하면

출력의 `reason`에 나온 문구를 표에서 찾습니다. 12–14일차에 실제로 본 증상입니다. 표에 없는 문구가 나오면 [결함으로 등록](#결함으로-등록하는-법)합니다.

### 집기 전에 멈췄을 때

| `reason` | 먼저 볼 것 | 할 일 |
| --- | --- | --- |
| `No empty bin` | `top.png`의 수납장 바닥. 세 곳 모두 흑백 격자가 상자에 가려졌으면 정상입니다 | 수납장을 비웁니다. 격자가 보이는데 사진이 어두우면 불을 켭니다([D-04](fixes.md#고치지-않은-결함)) |
| `Missing marker IDs: [8]` | `top.png`에서 그 번호의 마커. 1–4번은 책상 모서리, 5번은 위 상자, 6–8번은 수납장 테두리입니다 | 가린 물건을 치우고 마커와 렌즈를 닦습니다. 또렷한데도 멈추면 등록합니다(D-02 계열) |
| `Rim marker is not aligned` | `top.png`에서 비뚤게 놓인 수납장 | 책상 모서리와 나란히 놓습니다. 4°를 넘으면 멈출 수 있습니다 |
| `Box too near a bin` | `top.png`에서 상자와 수납장 사이 | 상자를 수납장에서 떨어뜨려 놓습니다 |
| `No reachable empty bin` | `top.png`에서 상자와 수납장의 자리 | 원래 자리로 옮깁니다. 제자리인데도 나오면 등록합니다(D-03 계열) |

### 움직이다가 실패했을 때

단계는 `logs/run_<시드>.csv`에서 `FINISH` 바로 앞줄입니다.

| `reason` | 먼저 볼 것 | 할 일 |
| --- | --- | --- |
| `Upper box turned` | 실패한 단계. `approach`면 집게가 위 상자를 쳤고 `carry`나 `lower`면 집게 안에서 기울었습니다 | `approach`면 팔의 처짐과 영점을, 뒤쪽이면 상자가 100g인지 확인합니다([여유가 얇은 곳](pilot.md#여유가-얇은-곳)) |
| `Not a vertical lift`, `Disturbed lower box` | 실패한 단계. 집을 때 상자가 옆으로 밀렸습니다 | 로봇과 책상 마커 사이의 거리를 다시 잽니다 |
| `Off centre 5.77 mm` | 수납장 가운데에서 벗어난 거리. 기준은 5mm입니다 | 등록합니다(D-01, D-06 계열) |
| `Lost grip at …` | 뒤에 적힌 단계 | 집게의 턱과 상자를 닦습니다. 되풀이되면 등록합니다 |
| `Unexpected contact during …` | 뒤에 적힌 두 물건 | 닿은 물건을 치웁니다. 치울 것이 없으면 등록합니다 |
| `Box fell off the desk`, `out_of_bounds` | **안전 요구를 어긴 것입니다.** 아직 나온 적은 없습니다 | 더 돌리지 않습니다. `results/runs/<episode_id>/` 폴더를 보관하고 심각도 높음으로 등록합니다 |

### 실행이 안 될 때

| 화면에 나온 말 | 까닭 | 할 일 |
| --- | --- | --- |
| `uv: command not found` | uv가 없거나 설치한 뒤 터미널을 새로 열지 않았습니다 | [처음 한 번](../README.md#처음-한-번)부터 합니다 |
| `Episode error: FatalError: an OpenGL platform library …` | 화면이 없는 Linux에서 그림을 그릴 방법을 정하지 않았습니다 | `export MUJOCO_GL=egl`을 실행하고 다시 합니다 |
| `Episode error: AttributeError: … 'eglQueryString'` | `MUJOCO_GL=egl`에 필요한 libEGL이 없습니다 | `sudo apt install libegl1`을 실행하고 다시 합니다 |
| `Episode error: Could not record result: Unexpected results header` | `logs/results.csv`의 첫 줄이 바뀌었습니다 | 그 파일의 이름을 바꿔 보관하고 다시 합니다. 새 파일이 생깁니다 |

### 이상해 보이지만 정상인 것

- `WARNING: Attaching a spec with an empty prefix …`는 로봇 모델을 붙일 때 MuJoCo가 내는 말입니다.
- 수납장이 모두 찼을 때 `stop`이 나오고 종료 코드가 1인 것은 맞는 결과입니다.
- 같은 시드를 다시 돌리면 `episode_id`만 다릅니다. `logs/run_<시드>.csv`는 새 결과로 바뀌고 `logs/results.csv`에는 줄이 하나 더 생깁니다.

## 결함으로 등록하는 법

[결함 기록](defects.md)의 표에 한 줄을 더합니다. 시드와 조건, 화면에 나온 한 줄, `git rev-parse --short HEAD`의 결과를 적습니다. 원인은 추측하지 말고 비워 둡니다. `results/runs/<episode_id>/` 폴더도 보관합니다.

## 비상 정지

시뮬레이션은 `Ctrl+C`로 끝냅니다. 그 에피소드는 결과가 남지 않습니다.

**실물 로봇은 아직 쓰지 않습니다.** 쓰기로 하면 아래를 갖춘 뒤에 시작합니다([파일럿 제안](pilot.md#파일럿-제안)).

1. 비상 정지를 누르면 모터의 전원만 끊깁니다. 전원이 끊겨도 [팔이 떨어지지 않게 받칠 것](drive.md#실물-서보와-전원)을 먼저 둡니다.
2. 사람을 알아보고 멈추는 기능이 없습니다. 팔이 움직이는 동안 손을 넣지 않습니다.
3. 멈춘 까닭을 적은 뒤에만 다시 켭니다.

## 연락

| 무엇이 문제인가 | 누구에게([역할](charter.md#역할)) |
| --- | --- |
| 코드와 실행 | 개발 |
| Scene, 로봇 모델, 카메라 | 시뮬레이션 |
| 결함 등록과 결과 기록 | QA·운영 |
| 지금 고칠지, 실물에 쓸지 | PM |
