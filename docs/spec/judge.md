# 코드 명세 — logging/judge.py

> 04 Development · 작성 에이전트 · 검토 개발·QA · 상태 초안 · 근거 [D03 판정 함수](../requirements.md#판정-함수), [모듈 표](../software.md#모듈과-함수)

3일차에 명세 없이 만든 코드입니다. 10일차에 명세를 쓰고 코드를 대조했습니다.

## 함수

| 함수 | 입력 (단위) | 출력 (단위) | 근거 |
| --- | --- | --- | --- |
| `judge_episode(targets, placed, dropped, elapsed_s)` | 대상 이름마다 맞는 수납장,<br />대상 이름마다 실제로 든 수납장,<br />떨어진 블록 수(개),<br />시작부터 종료까지의 시뮬레이션 시간(s) | R-01, R-02, R-03을 모두 만족하면 `True` | [D03](../requirements.md) R-01–R-03 |

## 규칙

| 번호 | 코드가 지킬 것 | 확인할 테스트 |
| --- | --- | --- |
| R1 | 맞는 수납장에 든 대상이 3개 이상이면 R-01을 만족합니다. 딱 3개도 만족합니다 | U-01 4개 |
| R2 | `placed`에 없는 대상은 틀린 것으로 셉니다. 오류로 멈추지 않습니다 | U-01 1개 |
| R3 | 정리 규칙에 없는 물건(파랑)은 세지 않습니다 | U-01 1개.<br />대상 2개와 파랑 1개를 넣었을 때 거짓인지는 없음 |
| R4 | 떨어진 블록이 하나라도 있으면 R-02를 만족하지 않습니다 | U-01 1개 |
| R5 | 120초 이하이면 R-03을 만족합니다. 정확히 120초도 만족합니다 | U-01 2개 |
| R6 | 기준 3개, 0개, 120초는 설정 파일에서 읽습니다 | 값은 U-12.<br />코드에 숫자가 없는지는 검토자가 눈으로 |

## 설정값

- `episode_limit_s`: `decision/fsm.py`도 같은 값을 씁니다.
- `logging.correct_min`, `logging.dropped_max`

## 하지 않는 것

- 실제 좌표에서 입력을 만들지 않습니다. `logging/episode_judge.py`가 합니다.
- 판정 불가를 가려내지 않습니다. `episode_judge.py`가 필요한 값이 모두 있을 때만 이 함수를 부릅니다.
- R-05 안전 기준은 보지 않습니다. T-06에서 따로 확인합니다.
- 결과를 파일에 쓰지 않습니다. `logging/logger.py`가 합니다.
- `tests/`를 고치지 않습니다.

## 점검 결과

찾은 곳은 에이전트가 적었습니다. 결과는 개발·QA가 대조해 적고, 그 뒤에 상태를 승인으로 바꿉니다.

| 규칙 | 코드에서 찾은 곳 | 결과 |
| --- | --- | --- |
| R1 | `correct = sum(...)`, `correct >= config["logging"]["correct_min"]` | |
| R2 | `placed.get(name) == goal` | |
| R3 | `for name, goal in targets.items()` | |
| R4 | `dropped <= config["logging"]["dropped_max"]` | |
| R5 | `elapsed_s <= config["episode_limit_s"]` | |
| R6 | `config = load_config()`. 3일차에 상수로 있던 세 숫자는 설정 파일로 옮김 | |

QA에게: [판정 테스트](../../tests/unit/test_judge.py)의 머리말에 옛 경로 `src/judge.py`가 남아 있고 테스트 번호 U-01이 없습니다. 파랑을 대상으로 세도 지금의 테스트는 통과합니다(R3). 사람이 관리하는 파일이라 고치지 않았습니다.
