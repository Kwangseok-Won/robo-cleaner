# robo-cleaner 작업 지침

## 작업 시작

- [산출물 목록](docs/register.md)에서 맡은 문서를 찾고 [요구사항과 테스트 기준](docs/requirements.md)을 확인합니다. 9일차까지 판정 함수, MuJoCo Scene과 [부분 실험](docs/tests.md)을 실행할 수 있습니다. [ROS 2 노드](docs/architecture.md)는 설계 단계입니다.
- `git status --short --branch`로 기존 작업을 확인하고 `git fetch origin`으로 최신 커밋을 받습니다. 새 작업은 `origin/main`에서 브랜치를 만듭니다.
- 인계받은 PR은 `gh pr checkout <번호>`로 열거나 해당 원격 브랜치를 체크아웃합니다. `git rev-parse HEAD`와 인계받은 SHA가 다르면 추가 커밋부터 검토합니다. 같은 브랜치를 둘이 동시에 수정할 때는 각자 별도 브랜치를 사용합니다.

## 로컬 동기화

- Windows에서 Codex 실행과 관계없이 자동 동기화를 요청하면 [예약 작업 안내](README.md#windows에서-병합된-변경-자동으로-받기)를 따릅니다. 대상 복제본 안에서만 `--install-task`로 등록합니다. 다른 작업이나 기존 설치본은 덮어쓰지 않습니다. `.git/robo-cleaner-sync.log`와 `git status -sb`를 확인합니다. 예약 작업은 원격에서 바뀌지 않은 파일의 스테이징 전 편집을 보존하며 fast-forward할 수 있습니다.
- 사용자가 로컬 Codex를 열 때만 동기화하도록 요청하면 저장소 루트의 `main`과 `origin/main`을 확인합니다. 추적 파일이 깨끗하고 로컬 전용 커밋이 없을 때만 `git merge --ff-only --no-autostash --no-overwrite-ignore origin/main`으로 갱신합니다. [설치 코드](scripts/sync_main.py)와 [훅](.codex/hooks.json)을 검토하고 `uv run --no-project --no-config --isolated --python 3.15 python -I -S scripts/sync_main.py --install`을 실행합니다.
- 설치할 때 LF로 변환한 파일 수를 확인합니다. `git ls-files --eol`의 텍스트에 `w/crlf` 또는 `w/mixed`가 남았는지, `git status -sb`와 `git rev-list --left-right --count HEAD...origin/main`이 예상과 맞는지 보고합니다. 훅 신뢰 여부는 사용자가 선택합니다.
- 훅을 지원하지 않는 환경에서 사용자가 작업 전 동기화를 요청했고 `.git/robo-cleaner-sync.py`가 있다면 `uv run --offline --no-project --no-config --isolated --python 3.15 python -I -S .git/robo-cleaner-sync.py`로 한 번 확인합니다. 동기화를 원하지 않거나 읽기만 요청한 경우에는 실행하지 않습니다.
- 설치한 사본은 브랜치를 바꿔도 그대로입니다. 교체나 제거는 사용자가 요청할 때만 합니다. 갱신을 건너뛰면 원인을 확인합니다. 동기화를 위해 작업을 강제로 덮어쓰거나 stash를 만들거나 적용하지 않습니다.

## 변경과 검증

- [판정 테스트](tests/test_judge.py)는 사람이 관리합니다. 에이전트는 이 파일을 수정하지 않습니다. 판정 함수는 R-01–R-03을 다루며 R-05 안전 기준은 별도로 확인합니다.
- Scene을 바꾸면 [구성표](docs/scene.md), [XML](scenes/desk_v0.xml), 검사 스크립트와 그림을 함께 대조합니다. `.menagerie/`와 `.venv/`는 각자 아래 명령으로 만듭니다.
- 기능 표나 흐름을 바꾸면 [기능 분해서](docs/functions.md)의 다른 절, [기능 블록도](docs/img/function_blocks.svg)와 그 대체 글(alt text), README의 "기능" 열, [개념 설계서](docs/concept.md)의 F 번호를 함께 대조합니다.
- 코드는 영어로 씁니다. 식별자, 주석, docstring, 출력 문자열(도움말과 오류 메시지 포함)이 대상이고 코드 파일 이름은 ASCII snake_case입니다. 문서와 README의 설명은 한국어로 씁니다.
- 개인 실습은 [자습서 브랜치](https://github.com/Kwangseok-Won/robo-cleaner/tree/tutorials/robot-simulation/tutorials)에서 이어 갑니다. 팀 프로젝트의 `main`에는 실습 파일을 넣지 않습니다.
- 저장소 루트에서 Python 3.15와 uv를 사용합니다. 패키지 버전과 실행 환경은 [개발 환경 명세](docs/env.md)에서 확인합니다.

```bash
uv sync --locked
uv run --locked pytest -q tests
uv run --locked ruff check .
uv run --locked python scripts/fetch_model.py
uv run --locked python scripts/check_scene.py
uv run --locked python scripts/check_reach.py
uv run --locked python scripts/check_jaw_clearance.py
uv run --locked python scripts/pick_poc.py
uv run --locked python scripts/check_drive.py
uv run --locked python scripts/check_sensors.py
```

Scene 검사는 첫 줄이 `5 0.5`이고 모든 항목이 PASS여야 합니다. Linux에서 화면 없이 확인하려면 `MUJOCO_GL=egl uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png`를 실행합니다. 이 명령에는 libEGL이 필요합니다. libEGL이 없으면 `xvfb-run -a env MUJOCO_GL=glfw uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png`를 실행합니다. 단위 테스트와 Scene 검사 결과는 실제 정리 작업 T-01–T-08과 구분해 기록합니다.

## 인수인계

다음 에이전트가 다른 환경에서 이어갈 수 있도록 공유 브랜치에 올린 마지막 커밋을 기준으로 PR에 아래 내용을 남깁니다. 명령은 저장소 루트 기준으로 적습니다.

```text
브랜치 / 커밋 SHA / PR 주소
이번 작업의 목표와 관련 D·R·T 번호
바꾼 파일과 결정한 이유
실행한 명령과 결과 / 실패 또는 미실시 항목
남은 문제와 다음에 할 일
```

## 일차와 버전

- 작성한 일차와 개정한 내용을 구분합니다. 뒤에 얻은 실험 결과는 실험한 일차의 문서에 적습니다. 기준을 바꾼 이유는 [개발 기록](dev_log.md)에 남깁니다. 프로젝트 문서는 현재 파일로 가는 상대 링크를 씁니다.
- 상태가 작성인 문서도 변경하면 버전을 올립니다. 문서 머리말, [산출물 목록](docs/register.md), README의 일차별 링크를 함께 확인합니다.
- v0.1 이후 개정본에는 초안 표시를 남기지 않습니다. 검토나 승인을 받기 전까지 상태는 작성입니다. [개발 기준](docs/wbs.md#개발-기준)의 버전도 산출물 목록과 맞춥니다.

## 문서의 용어

- 한국어 설명에서 정리 시작부터 결과 확인까지의 실행 한 번은 한 에피소드(episode), test는 테스트로 씁니다. 함수 이름과 원문 링크의 앵커는 유지합니다.
- MuJoCo의 시뮬레이션 환경을 가리킬 때는 Scene으로 씁니다. 파일 이름과 교재 원문의 앵커는 유지합니다.
- 한국어 문서에서 state machine은 상태 머신으로 씁니다.
- 한국어 문서에서 world frame은 월드 좌표계, world coordinates는 월드 좌표로 씁니다. 이 좌표계를 가리키는 세계 기준, 세계 원점, 세계 축도 월드 기준, 월드 원점, 월드 축으로 씁니다. 현실 세계처럼 일상의 뜻으로 쓰는 세계는 그대로 둡니다.
- point cloud는 한국어 문서에서도 Point Cloud로 씁니다. 점구름, 점 구름, 포인트 클라우드로 옮기지 않습니다. 영어 문장과 코드에서는 point cloud로 씁니다.
- 자료의 원제, 직접 인용, 화면과 패키지 이름은 원래 표기를 지킵니다.
- 문서와 GitHub 이슈·PR에서 범위는 R-01–R-03, 6–9일차처럼 en dash(–)로 쓰거나 ‘부터’, ‘까지’로 풉니다. 물결표가 한 문단에 두 번 나오면 GitHub에서 취소선으로 보일 수 있습니다.
- 이 저장소에서는 수치와 단위 기호를 붙여 써도 됩니다(예: 20mm, 0.225m, 2.94N·m). 기존 표기와 인용은 불필요하게 바꾸지 않습니다.
