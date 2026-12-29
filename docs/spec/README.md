# 코드 명세와 모듈을 만드는 순서

04 Development · 10일차 작성 · 15일차 · 개발·QA 작성 · 팀 전원 검토 · 상태 작성 · v0.11 · 관련 R-02–R-06

[구조 대응표](../structure.md) · [모듈 표](../software.md#모듈과-함수) · [테스트 목록 D04](../tests.md) · [명세 양식](_template.md) · [점검표 양식](_check_template.md) · [개발 기록](../dev_log.md)

**테스트와 명세를 코드보다 먼저 정하고, 받은 코드는 명세와 한 줄씩 대조합니다.**

에이전트는 틀린 코드도 자신 있게 내놓습니다. 사람이 코드를 다 읽지 못해도 명세는 읽고 고칠 수 있습니다. 방법은 10일차 교안 17–27쪽을 따랐습니다.

## 모듈 하나를 만드는 순서

| 단계 | 누가 | 하는 일 | 남는 것 |
| --- | --- | --- | --- |
| 1 테스트 | QA | [테스트 쓰는 법](../tests.md#테스트-파일을-쓰는-법)대로 테스트를 먼저 씁니다 | `tests/unit/` 또는 `tests/fsm/` |
| 2 명세 받기 | 에이전트 | [양식](_template.md)을 채웁니다. 코드는 쓰지 않습니다 | `docs/spec/<모듈>.md`.<br />그 파일과 [명세 목록](#명세-목록)의 상태를 초안으로 |
| 3 명세 검토 | 개발·QA | 설계 문서와 대조합니다. 다르면 2로 돌아갑니다 | 두 곳의 상태를 승인으로 |
| 4 코드 받기 | 에이전트 | 승인한 명세대로 씁니다. `tests/`는 고치지 않습니다 | `src/robo_cleaner/<층>/<모듈>.py` |
| 5 pytest | 에이전트 | 테스트를 돌립니다. 실패하면 까닭을 설명하고 4로 돌아갑니다 | 실행 결과 |
| 6 명세로 점검 | 개발·QA | 규칙마다 코드를 찾아 대조합니다. 다르면 4로 돌아갑니다 | 명세의 "점검 결과" |
| 7 기록과 합치기 | 개발 | 모듈마다 한 줄을 적고 PR을 합칩니다 | [개발 기록](../dev_log.md), [구조 대응표](../structure.md)의 "지금" 열 |

1–6단계를 한 브랜치에서 차례로 커밋하고, pytest가 통과한 뒤에 합칩니다. 모듈이 없는 상태에서 파일 맨 위에서 가져오면 pytest가 수집 중에 멈춥니다. U-09는 테스트를 실행할 때 가져와 다른 테스트도 실행되게 했습니다.

## 요청문

**요청 하나에 모듈 하나만 맡기고, 명세와 코드를 두 번에 나눠 받습니다.**

아래는 `safety/safety.py`를 맡길 때의 요청문입니다. 다른 모듈은 함수의 이름을 [모듈 표](../software.md#모듈과-함수)에서, 나머지를 [명세 목록](#명세-목록)에서 찾아 바꿔 씁니다.

요청 1 · 명세

```text
AGENTS.md를 따라 아래 모듈의 코드 명세를 docs/spec/_template.md 양식으로 써 줘. 코드는 아직 쓰지 마.

할 일: src/robo_cleaner/safety/safety.py의 in_workspace, watchdog. 명세는 docs/spec/safety.md
함수: docs/software.md의 모듈 표
근거: docs/requirements.md의 R-05와 작업 영역, docs/scene.md의 공통 탁자, docs/risk.md의 S-01과 S-03
테스트: docs/tests.md의 U-02, U-03
환경: docs/env.md
```

요청 2 · 코드 (명세를 승인한 뒤)

```text
AGENTS.md를 따라 승인된 명세대로 코드를 써 줘. tests/는 고치지 마.

할 일: docs/spec/safety.md대로 src/robo_cleaner/safety/safety.py
테스트: tests/unit/test_safety.py가 모두 통과
환경: docs/env.md

끝나면 uv run --locked pytest -q tests의 첫 결과와 마지막 결과를 붙이고, 실패한 테스트가 있었으면 까닭을 설명해 줘.
명세의 "점검 결과"에는 규칙마다 코드의 어디인지 적어 줘.
```

- 근거에는 설계 문서의 줄을 그대로 옮깁니다. 저장소를 읽을 수 있는 에이전트라면 위처럼 문서와 번호만 적어도 됩니다. 앞에서 정한 제약도 적습니다. `control/arm.py`라면 "정지할 때 집게를 열지 않습니다"(D08 S-02)가 그렇습니다.
- 다시 요청할 때는 실패한 테스트의 출력과 어긴 문장(요구사항이나 명세의 줄)을 그대로 붙입니다. 방향이나 부호를 잘못 알아들었으면 그림이나 좌표의 예를 더합니다.

## 명세를 검토할 때

| 칸 | 사람이 보는 것 |
| --- | --- |
| 함수 | 이름, 데이터와 단위가 [인터페이스 표](../architecture.md#인터페이스-표), [모듈 표](../software.md#모듈과-함수)와 같은지 |
| 규칙 | 설계 문서의 어느 문장에서 왔는지 찾을 수 있고 뜻이 같은지. 확인할 테스트가 "없음"이면 QA가 더합니다 |
| 설정값 | 각 값의 출처가 [설정 파일](../../config/robo_cleaner.toml), 로봇 모델, [공통 탁자](../scene.md#공통-탁자) 중 어디인지 |
| 하지 않는 것 | 다른 층의 일을 하지 않는지 |

## 받은 코드를 볼 때

테스트를 통과해도 다섯 가지를 더 봅니다. 테스트가 없는 규칙은 어겨도 통과합니다.

| 확인 | 방법 |
| --- | --- |
| 테스트를 고쳤나 | `git status --short tests`와 `git diff --stat <테스트를 쓴 커밋> -- tests`가 비어 있는지 봅니다.<br />바뀌었으면 되돌리고 다시 요청합니다 |
| 명세와 같은가 | 규칙 한 줄마다 코드에서 찾아 같음, 다름, 없음으로 적습니다. 명세에 없는 동작이 코드에 있으면 추가 동작으로 적고, 설계에 넣을지 정합니다.<br />전이표처럼 줄이 많으면 [점검표](_check_template.md)를 `docs/spec/fsm_check.md`로 복사해 씁니다 |
| 숫자가 박혀 있나 | 설정이나 모델을 바꿨을 때도 이전 숫자를 쓰는 곳이 있는지 봅니다 |
| 경계와 예외 | `None`, 빈 목록과 경계 값에서 어떻게 되는지 봅니다 |
| 제자리에 있나 | 파일이 [구조 대응표](../structure.md)의 폴더에 있고 [층 규칙](../structure.md#층-규칙)을 지키는지 봅니다.<br />`git grep -nw mujoco -- src`에 `io/`의 파일만 나와야 합니다 |

## 명세 목록

처음 해 볼 모듈로는 `safety/safety.py`를 권합니다. QA가 U-02와 U-03의 테스트부터 씁니다. 회전축·반경과 정지 시간은 설정에서 읽고, 상판 경계와 윗면 높이는 [공통 탁자](../scene.md#공통-탁자)에서 구합니다. 단위 테스트에서는 이 경계값을 직접 주면 W01 전에 검사할 수 있습니다.

| 모듈 | 명세 | 상태 | 테스트 | 요청에 붙일 근거 | [작업](../wbs.md#무엇이-끝나면-다음-작업을-시작하나) |
| --- | --- | --- | --- | --- | --- |
| `config.py` | [config.md](config.md) | 초안 | U-12 | 10일차 교안 8쪽 | W01 |
| `io/sim.py`의 로봇과 Scene 합치기 | [sim.md](sim.md) | 초안 | U-11 | [D07](../scene.md) | W01 |
| `io/sim.py`의 `reset`, `advance`, `capture` | sim.md에 더할 예정 | 없음 | U-07 | [D07](../scene.md)의 배치 조건,<br />[D06](../architecture.md)의 ①, ⑤–⑧과 "시뮬레이션과 시간" | W01 |
| `safety/safety.py` | safety.md | 없음 | U-02, U-03 | [D03](../requirements.md)의 R-05, [D07](../scene.md#공통-탁자)의 상판,<br />[D08](../risk.md)의 S-01, S-03 | W03 |
| `perception/perception.py` | perception.md | 없음 | U-04, U-05 | [센서 설계](../sensors.md), [카메라 실험](../vision.md),<br />D08의 S-04, D06의 ①, ②, ⑦ | W02 |
| `control/arm.py` | arm.md | 없음 | U-06 | [동작 설계](../behavior.md)의 "어느 변을 잡을까", [기구 설계](../mechanism.md), [구동](../drive.md),<br />D08의 S-01, S-02, D06의 ③–⑤, ⑦ | W03 |
| `logging/episode_judge.py` | episode_judge.md | 없음 | U-08, U-10 | D08의 S-02, S-04, D06의 ⑧, ⑨와 "판정과 기록이 듣는 법" | W04 |
| [`logging/logger.py`](../../src/robo_cleaner/logging/logger.py) | [logger.md](logger.md) | 승인 | [U-09](../../tests/unit/test_logger.py) | D03의 R-06, D06의 ⑨ | W04 |
| `decision/fsm.py` | fsm.md | 없음 | D04의<br />S-01–S-23 | [동작 설계](../behavior.md)의 전이표, D08의 S-04 | W05 |
| [`run.py`](../../src/robo_cleaner/run.py) | [run.md](run.md) | 초안 | [인수 2건](../../tests/integration/qa_run.py) · [추가 14건](../../tests/integration/test_launcher.py) · [조건 1건](../../tests/integration/test_evaluation.py) · [정지 1건](../../tests/integration/test_defects.py) · I-01–I-05 | [한 에피소드 실행](../integration.md#시드로-한-에피소드-실행하기)과 [규칙별 점검](run.md#점검-결과)을 마쳤습니다. 명세의 승인 여부는 개발·QA가 정합니다. | W05 |

3일차의 [기존 판정 함수와 U-01](judge.md)은 색 분류 철회로 구현·승인 대상에서 제외했습니다.

[공통 로거](logger.md)는 명세 승인 후 기존 U-09 테스트 51개를 유지하고 구현했습니다. [재촬영 실험](../tests.md#집기-전-재촬영과-재판단)에서 사진 세 장과 전이 여섯 건을 연결합니다. 개발·QA는 [규칙별 코드 위치](logger.md#점검-결과)를 보고 승인한 명세와 구현을 대조합니다.

아래 두 모듈은 코드가 있는 상태에서 명세를 작성했습니다.

- `config.py`와 `io/sim.py`는 교안 8쪽과 10쪽의 구조를 갖추려고 만들면서 위의 순서를 지키지 못했습니다. 테스트 U-11과 U-12를 QA가 아니라 에이전트가 썼고, 명세를 승인받기 전에 코드를 썼습니다. U-11은 코드를 돌려 본 뒤 틀린 비교 하나를 고쳤습니다.
- QA가 두 테스트를, 개발·QA가 명세와 코드를 검토한 뒤 상태를 승인으로 바꿉니다.

승인한 명세에서 "점검 결과" 말고 다른 칸을 고치면 초안으로 되돌리고 다시 검토합니다.
