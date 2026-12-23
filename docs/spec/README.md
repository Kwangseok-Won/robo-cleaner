# 코드 명세와 모듈을 만드는 순서

04 Development · 10일차 작성 · 개발·QA 작성 · 팀 전원 검토 · 상태 작성 · v0.1 · 관련 R-01–R-07

[구조 대응표](../structure.md) · [모듈 표](../software.md#모듈과-함수) · [테스트 목록 D04](../tests.md) · [명세 양식](_template.md) · [개발 기록](../dev_log.md)

**테스트와 명세를 코드보다 먼저 정하고, 받은 코드는 명세와 한 줄씩 대조합니다.**

에이전트는 틀린 코드도 자신 있게 내놓습니다. 사람이 코드를 다 읽지 못해도 명세는 읽고 고칠 수 있습니다. 방법은 10일차 교안 17–27쪽을 따랐습니다.

## 모듈 하나를 만드는 순서

| 단계 | 누가 | 하는 일 | 남는 것 |
| --- | --- | --- | --- |
| 1 테스트 | QA | [테스트 쓰는 법](../tests.md#테스트-파일을-쓰는-법)대로 테스트를 먼저 씁니다 | `tests/unit/` 또는 `tests/fsm/` |
| 2 명세 받기 | 에이전트 | [양식](_template.md)을 채웁니다. 코드는 쓰지 않습니다 | `docs/spec/<모듈>.md`, 상태 초안 |
| 3 명세 검토 | 개발·QA | 설계 문서와 대조합니다. 다르면 2로 돌아갑니다 | 상태 승인 |
| 4 코드 받기 | 에이전트 | 승인한 명세대로 씁니다. `tests/`는 고치지 않습니다 | `src/robo_cleaner/<층>/<모듈>.py` |
| 5 pytest | 에이전트 | 테스트를 돌립니다. 실패하면 4로 돌아갑니다 | 실행 결과 |
| 6 명세로 점검 | 개발·QA | 규칙마다 코드를 찾아 대조합니다. 다르면 4로 돌아갑니다 | 명세의 "점검 결과" |
| 7 합치기와 기록 | 개발 | PR을 합치고 모듈마다 한 줄을 적습니다 | 커밋, [개발 기록](../dev_log.md) |

## 요청문

**요청 하나에 모듈 하나만 맡기고, 명세와 코드를 두 번에 나눠 받습니다.**

요청에는 다섯 가지를 담습니다.

- 할 일: 파일과 함수의 이름
- 근거: 설계 문서의 어느 줄인지
- 규칙 파일: [AGENTS.md](../../AGENTS.md)
- 테스트: 통과해야 할 파일
- 환경: [개발 환경 명세](../env.md)

아래는 `safety/safety.py`를 맡길 때의 예입니다. 다른 모듈은 [명세 목록](#명세-목록)의 근거와 테스트로 바꿔 씁니다.

요청 1 · 명세

```text
AGENTS.md를 따라 safety/safety.py의 코드 명세를 docs/spec/safety.md에 _template.md 양식으로 써 줘.
함수는 in_workspace와 watchdog이야.
근거는 docs/requirements.md의 R-05, docs/risk.md의 S-01과 S-03이고, 테스트 목록은 docs/tests.md의 U-02와 U-03이야.
코드는 아직 쓰지 마.
```

요청 2 · 코드 (명세를 승인한 뒤)

```text
승인된 docs/spec/safety.md대로 src/robo_cleaner/safety/safety.py를 만들어 줘.
환경은 docs/env.md를 따르고, tests/unit/test_safety.py가 모두 통과해야 해. tests/는 고치지 마.
끝나면 uv run --locked pytest -q tests의 결과를 붙이고, 명세의 "점검 결과"에 규칙마다 코드의 어디인지 적어 줘.
```

다시 요청할 때는 실패한 출력과 요구사항 문장을 함께 붙입니다.

## 명세를 검토할 때

| 칸 | 사람이 보는 것 |
| --- | --- |
| 함수 | 이름, 데이터와 단위가 [인터페이스 표](../architecture.md#인터페이스-표), [모듈 표](../software.md#모듈과-함수)와 같은지 |
| 규칙 | 설계 문서의 문장과 같은지, 확인할 테스트가 있는지. "없음"이면 QA가 테스트를 더합니다 |
| 설정값 | 숫자를 코드에 쓰지 않고 [설정 파일](../../config/robo_cleaner.toml)에서 읽는지 |
| 하지 않는 것 | 다른 층의 일을 하지 않는지 |

## 받은 코드를 볼 때

테스트를 통과해도 다섯 가지를 더 봅니다. 테스트가 없는 규칙은 어겨도 통과합니다.

| 확인 | 방법 |
| --- | --- |
| 테스트를 고쳤나 | 코드를 받은 커밋에서 `git show --stat HEAD -- tests`가 비어 있는지 봅니다 |
| 명세와 같은가 | 규칙 한 줄마다 코드에서 찾아 같음, 다름, 없음으로 적습니다.<br />전이표처럼 줄이 많으면 `docs/spec/fsm_check.md`로 나누고 결론과 조치(어디를, 누가, 무엇을)를 덧붙입니다 |
| 숫자가 박혀 있나 | 코드의 숫자가 설정 파일이나 로봇 모델에서 왔는지 봅니다 |
| 경계와 예외 | `None`, 빈 목록과 경계 값에서 어떻게 되는지 봅니다 |
| 제자리에 있나 | 파일이 [구조 대응표](../structure.md)의 폴더에 있고 [층 규칙](../structure.md#층-규칙)을 지키는지 봅니다 |

## 명세 목록

처음 해 볼 모듈로는 `safety/safety.py`를 권합니다. 시뮬레이터 없이 테스트할 수 있고 필요한 숫자가 설정 파일에 모두 있습니다.

| 모듈 | 명세 | 상태 | 테스트 | 요청에 붙일 근거 | 작업 |
| --- | --- | --- | --- | --- | --- |
| `config.py` | [config.md](config.md) | 초안 | U-12 | 10일차 교안 8쪽 | W01 |
| `io/sim.py`의 로봇과 Scene 합치기 | [sim.md](sim.md) | 초안 | U-11 | [D07](../scene.md) | W01 |
| `io/sim.py`의 `reset`, `advance`, `capture` | sim.md에 더함 | 없음 | U-07 | [D07](../scene.md)의 배치 조건,<br />[D06](../architecture.md)의 ①, ⑤–⑧과 "시뮬레이션과 시간" | W01 |
| `safety/safety.py` | safety.md | 없음 | U-02, U-03 | [D03](../requirements.md)의 R-05,<br />[D08](../risk.md)의 S-01, S-03 | W03 |
| `perception/perception.py` | perception.md | 없음 | U-04, U-05 | [센서 설계](../sensors.md), [카메라 실험](../vision.md),<br />D06의 ①, ②, ⑦ | W02 |
| `control/arm.py` | arm.md | 없음 | U-06 | [동작 설계](../behavior.md)의 "어느 변을 잡을까", [기구 설계](../mechanism.md), [구동](../drive.md),<br />D08의 S-02, D06의 ③–⑤, ⑦ | W03 |
| `logging/judge.py` | [judge.md](judge.md) | 초안 | U-01 | D03의 "판정 함수" | W04 |
| `logging/episode_judge.py` | episode_judge.md | 없음 | U-08, U-10 | D06의 ⑧, ⑨와 "판정과 기록이 듣는 법" | W04 |
| `logging/logger.py` | logger.md | 없음 | U-09 | D03의 R-06, D06의 ⑨ | W04 |
| `decision/fsm.py` | fsm.md | 없음 | S-01–S-23 | [동작 설계](../behavior.md)의 전이표, D08의 S-04 | W05 |

상태가 초안인 세 파일은 코드가 이미 있습니다. `judge.py`는 3일차에 만들었습니다. `config.py`와 `io/sim.py`는 교안 8쪽과 10쪽의 구조를 갖추려고 승인 전에 만들었습니다. 명세와 코드를 함께 검토한 뒤 상태를 승인으로 바꿉니다.
