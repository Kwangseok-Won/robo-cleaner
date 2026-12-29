# 코드 명세 — logging/logger.py

> 04 Development · 작성 에이전트 · 검토 개발·QA · 상태 승인 · 근거 [D03 R-06](../requirements.md#테스트), [D04 U-09](../tests.md#단위-테스트), [D06 ⑨](../architecture.md#판정과-기록이-듣는-법), [F-10](../behavior.md#공통-중단-조건)

한 에피소드에서 **어느 사진으로 목적지를 정했고, 몇 번째 시도에서 왜 멈췄는지** 사건으로 추적합니다. 집기 전에는 시도 횟수를 0으로 둡니다. 마지막 판정은 같은 ID로 결과 파일에서 찾습니다. 사건만 남은 에피소드의 판정은 미확인입니다.

## 함수

| 함수 | 입력 (단위) | 출력 (단위) | 근거 |
| --- | --- | --- | --- |
| `write_event(event)` | 사건 한 건을 담은 사전. 시뮬레이션 시각(s), 순번과 단계 포함 | `logs/events.jsonl`에 JSON 한 줄 추가 후 `None` | [모듈 표의 기록](../software.md#모듈과-함수), [D06 ⑨ 사건](../architecture.md#인터페이스-표) |
| `write_result(result)` | 판정기가 확정한 결과 한 건을 담은 사전. 경과 시간(s) 포함 | `logs/results.csv`에 처음 받은 결과 한 행 추가 후 `None`. 같은 결과를 다시 받으면 파일을 바꾸지 않고 `None` | [D03 T-07](../requirements.md#테스트), [D06 ⑧의 4–6](../architecture.md#판정과-기록이-듣는-법) |

두 함수 모두 잘못된 입력은 `ValueError`, 파일을 열거나 쓰지 못하면 `OSError`를 호출자에게 알립니다. 로거가 정상 반환한 것과 ⑧ 판정 요청을 처리했다는 응답은 따로 확인합니다.

### 사건 한 줄을 읽는 법

[빈 수납장 재촬영 실험](../multi_bin.md#집기-전-세-번-촬영하기)과 [전이표](../behavior.md#상태-전이-테이블)를 적용한 **입력 예시**입니다. 세 번 모두 시뮬레이션 시각은 0초입니다. 한 사진을 여러 사건이 참조하므로 사건 순번 `seq`와 촬영 순번 `capture_seq`를 구분합니다.

| 촬영 순번 | 사건 순번 | 전이표 행 | 그 사진에서 내린 판단 |
| --- | --- | --- | --- |
| 1 | 1·2 | 01 → 10 | 7·8번의 바닥 격자를 확인해 가까운 8번을 고릅니다. |
| 2 | 3·4 | 01 → 10 | 8번 격자가 사라져 7번으로 바꿉니다. |
| 3 | 5·6 | 14 → 22 | 8번 테두리 마커도 사라져 이전 선택을 취소하고 집기 전에 정지합니다. 종료 때 정지 사유를 보존합니다. |

```jsonl
{"episode_id":"ep-1","seq":1,"sim_time_s":0.0,"stage":"SCAN","event":"transition","row":1,"next_stage":"SELECT","capture_seq":1,"target":"box","bin_id":null,"attempt":0,"reason":"","photo":"ep-1/top.png","empty":[7,8]}
{"episode_id":"ep-1","seq":2,"sim_time_s":0.0,"stage":"SELECT","event":"transition","row":10,"next_stage":"SCAN","capture_seq":1,"target":"box","bin_id":8,"attempt":0,"reason":"","photo":"ep-1/top.png","empty":[7,8]}
{"episode_id":"ep-1","seq":3,"sim_time_s":0.0,"stage":"SCAN","event":"transition","row":1,"next_stage":"SELECT","capture_seq":2,"target":"box","bin_id":null,"attempt":0,"reason":"","photo":"ep-1/no_grid.png","empty":[7]}
{"episode_id":"ep-1","seq":4,"sim_time_s":0.0,"stage":"SELECT","event":"transition","row":10,"next_stage":"SCAN","capture_seq":2,"target":"box","bin_id":7,"attempt":0,"reason":"","photo":"ep-1/no_grid.png","empty":[7]}
{"episode_id":"ep-1","seq":5,"sim_time_s":0.0,"stage":"SCAN","event":"transition","row":14,"next_stage":"STOP","capture_seq":3,"target":null,"bin_id":null,"attempt":0,"reason":"Missing marker IDs: [8]","photo":"ep-1/no_marker.png","empty":null}
{"episode_id":"ep-1","seq":6,"sim_time_s":0.0,"stage":"STOP","event":"transition","row":22,"next_stage":"FINISH","capture_seq":3,"target":null,"bin_id":null,"attempt":0,"reason":"Missing marker IDs: [8]","photo":"ep-1/no_marker.png","empty":null}
```

재촬영 실험의 `episode.json`에서 `observations[].seq`는 촬영 순번(`capture_seq`), `observations[].target`은 목적지 번호(`bin_id`)입니다. 위 사건의 `target`은 집을 상자의 이름입니다. `empty=[]`는 유효한 사진에서 빈 곳을 확인하지 못한 경우이고, `empty=null`은 사진 검증에 실패한 경우입니다. `photo`에는 해당 사진의 저장 경로를 담습니다.

| 필드 | 의미와 경계 |
| --- | --- |
| `episode_id` | 두 파일에서 쓰는 같은 문자열입니다. 빈 문자열·공백뿐인 값과 줄바꿈은 거절합니다. 같은 시드로 다시 실행해도 새 ID를 발급하는 책임은 실행기에 있습니다. |
| `seq`, `sim_time_s` | 호출자가 한 에피소드 안에서 1부터 붙이는 정수 순번, 0 이상인 유한한 시뮬레이션 시각(s)입니다. 불리언은 숫자로 받지 않습니다. ROS 2에서는 여러 노드가 각각 부여한 순번 대신 수집 지점에서 한 번 부여할 계획입니다. |
| `stage`, `event`, `reason` | 현재 단계와 사건 종류는 비어 있지 않은 문자열입니다. `reason`도 문자열이며 항상 보냅니다. 정상 시작 등 사유가 없을 때는 빈 문자열을 씁니다. `stopped`, `error`와 `STOP`·`RETRY`로 가는 전이에는 실제 사유가 필요합니다. `STOP`에서 `FINISH`로 가는 22행에도 원래 정지 사유를 보냅니다. |
| `event="transition"`일 때 추가 | [전이표](../behavior.md#상태-전이-테이블)의 행 번호 `row`(정수 1–23), 다음 상태 `next_stage`(문자열), 촬영 순번 `capture_seq`, 상자 이름 `target`, 목적지 번호 `bin_id`, 시도 횟수 `attempt`(0 이상의 정수)를 보냅니다. 촬영 전에는 촬영 순번, 상자나 목적지를 확인하지 못하면 해당 값을 `null`로 둡니다. 첫 집기에 들어갈 때 1로 올립니다. |
| 보충 자료 | 시작 때 시드나 초기 배치, 설정·커밋 식별자, 촬영 때 사진의 상대 경로와 시각, 정지 때 단위가 붙은 측정값과 기준을 보냅니다. 이 값은 호출자가 제공한 JSON 자료형 그대로 보존합니다. 예를 들어 [교차 5층](../integration.md#공통-로거-제안)은 `observed_mm`와 `limit_mm`를 비교합니다. |

### 결과 한 행을 읽는 법

아래 여섯 필드는 모두 필수입니다. 첫 줄은 열 이름이며 순서를 고정합니다. 이어지는 행은 별도 에피소드의 결과 예시입니다. 위 재촬영 실험의 사건 여섯 줄만으로 결과를 만들지 않습니다.

```csv
episode_id,outcome,elapsed_s,reason,safety,environment
ep-4,failure,6.12,wrong_bin,clear,core
ep-5,success,120.0,,clear,core
ep-6,indeterminate,8.3,missing_samples,unknown,ros2
```

- 수납 과제의 `outcome`은 안착 조건, 낙하(R-02)와 시간(R-03)을 확인한 판정기가 보낸 `success`·`failure` 또는 자료가 부족한 `indeterminate`입니다. `reason`은 판정 근거입니다. 실패·판정 불가에는 비어 있지 않은 사유를 보냅니다. 동작을 중단한 이유는 같은 ID의 사건에서 확인합니다.
- `elapsed_s`는 0 이상인 유한한 시뮬레이션 경과 시간입니다. 120초를 넘겨도 실제 값을 보존합니다. `safety`는 R-05의 `clear`·`violation`·`unknown`입니다. `environment`는 [실행 환경](../wbs.md)의 `core` 또는 `ros2`입니다.
- 사유에 쉼표나 큰따옴표가 있으면 CSV 규칙으로 인용합니다. CSV의 문자열에 CR 또는 LF가 있으면 거절합니다. 긴 설명은 사건의 `detail`에 넣습니다.

## 규칙

사건 파일 이름 `events.jsonl`과 각 필드의 이름, 입력 검증과 충돌 처리 방식은 이번 검토안입니다. 단일 기록자가 순서대로 호출받는 코어를 대상으로 합니다.

| 번호 | 코드가 지킬 것 | 확인할 테스트 |
| --- | --- | --- |
| R1 | 실행 위치에 `logs/`가 없으면 만들고 UTF-8로 기록합니다. 사건은 호출마다 한 줄씩 즉시 읽을 수 있게 씁니다. 다른 에피소드가 끼거나 시각이 같아도 앞의 줄과 보충 자료를 보존합니다(U-09). | U-09 사건 5개 |
| R2 | 같은 시각에 반복한 촬영과 선택, 재시도의 대상·목적지·행·횟수·사유를 보존합니다. 사건의 줄바꿈은 JSON 안에서 이스케이프합니다. 처리 오류 사건만으로 결과 행을 만들지 않습니다(F-10, D06 ⑧). | U-09 사건 5개 |
| R3 | 사건의 필수 키 누락, 잘못된 순번·시각, 빈 단계·종류, 불완전한 전이, 사유가 없는 중단·오류, 중첩 자료의 비유한 수를 거절합니다. 앞의 줄은 유지합니다(U-09). | U-09 사건 키 6개, 잘못된 사건 11개, 전이 사유 누락과 범위 밖 행 4개 |
| R4 | 결과 파일의 머리글은 한 번 씁니다. 판정 불가도 한 행을 씁니다. 판정, 안전 위반, 실행 환경을 독립적으로 보존합니다(R-06, F-10). | U-09 결과 재전송 1개 |
| R5 | 재시작해도 기존 CSV의 ID와 나머지 다섯 값을 대조합니다. 경과 시간은 수로 비교합니다. 같은 ID로 내용이 달라지면 `ValueError`를 내고 원본을 유지합니다(D06 ⑧, T-07). | U-09 결과 재전송 1개와 기존 파일 5개 |
| R6 | 결과의 필수 키 누락, 잘못된 값, 사유가 없는 실패·판정 불가를 기록 전에 거절합니다. 잘못된 값으로 기존 데이터를 덮어쓰지 않습니다(R-06). | U-09 결과 키 6개와 잘못된 결과 11개 |
| R7 | 저장 실패를 숨기지 않고, 실패한 ID를 완료로 간주하지 않습니다. 저장 위치를 복구한 뒤 호출자가 다시 쓰면 한 건이 남습니다(R-06). | U-09 경로 오류 2개. 쓰던 중 디스크가 가득 찬 경우는 없음 |

### 검토할 테스트

[U-09 테스트 51개](../../tests/unit/test_logger.py)는 구현에 앞서 에이전트가 작성했습니다. QA 검토 전입니다. 한 테스트가 여러 규칙을 확인합니다.

```bash
uv run --locked pytest -q tests/unit/test_logger.py
```

기존 50개에 한 시각에 세 번 촬영한 사건을 보존하는 테스트를 추가했습니다. 구현 전 Windows와 WSL Docker에서 사건 26개, 결과 23개, 경로 오류 2개 모두 `logging/logger.py`가 없어 가져오기 단계에서 실패했습니다. 이후 [코어의 I-04와 T-07](../tests.md#i-04와-t-07-판정-및-기록-검증)에서 판정 응답 유실과 재전송, 두 에피소드의 실제 CSV 행 증가량을 별도로 확인했습니다. [ROS 2 서비스 검증](../tests.md#ros-2-서비스에서-i-04와-t-07-검증)에서는 `/logger` 한 곳에서 결과를 받아 CSV를 썼습니다. 같은 결과를 두 번 전달해도 한 행을 유지했습니다.

## 설정값

추가 설정 키가 없습니다. 설정과 모델의 판정 기준은 판정기가 적용합니다. 로거는 측정값과 판정 결과를 그대로 보존합니다.

## 하지 않는 것

- 시계·시드·순번·판정값을 만들거나 전이 가능 여부를 판단하지 않습니다. 단계와 사유는 호출자가 정합니다. 사건은 수신 순서대로 남깁니다. 조회 쪽은 에피소드 ID와 순번으로 겹치는 사건을 대조하고 빠진 순번은 누락으로 표시합니다.
- 손끝이나 물체의 실제 좌표, Scene 파일, 이미지 원본을 읽지 않습니다. 수납장 실험의 `PASS`·`STOP`·`ERROR`만 보고 결과를 추정하지 않습니다. 예상한 집기 전 정지는 안착 성공으로 세지 않습니다.
- ROS 2 구독, 재전송 결정, 웹 조회, 여러 프로세스의 동시 쓰기와 전원 차단 복구는 이 모듈의 범위에서 제외합니다. 구현 단계에서 `tests/`를 고치지 않습니다.

## 점검 결과

12월 28일 명세 승인 후 [공통 로거](../../src/robo_cleaner/logging/logger.py)를 구현했습니다. 위 ‘검토할 테스트’의 실패는 구현 전 기록입니다. 처음에는 51건이 모두 모듈을 가져올 때 실패했고, 구현 후 같은 51건이 통과했습니다. 테스트 원본은 유지했습니다. 아래 위치를 근거로 개발·QA가 명세와 코드를 대조해 결과를 정합니다.

| 규칙 | 코드에서 찾은 곳 | 결과 |
| --- | --- | --- |
| R1 | `_EVENTS`, `_append`, `write_event` · UTF-8과 한 줄씩 저장 | 대조 대기 |
| R2 | `write_event` · 시각·두 순번·보충 자료 보존과 줄바꿈 처리 | 대조 대기 |
| R3 | `_validate_record`, `_validate_transition`, `write_event` · 필드 검사와 유한한 JSON 값 | 대조 대기 |
| R4 | `_COLUMNS`, `write_result` · 고정 머리글과 결과 여섯 열 | 대조 대기 |
| R5 | `_already_written` · 파일에서 ID 조회, 경과 시간 수치 비교와 충돌 거절 | 대조 대기 |
| R6 | `_validate_record`, `_validate_result` · 결과 종류와 사유 검증 | 대조 대기 |
| R7 | `_append`, `write_result` · 쓰기 실패 전파와 부분 쓰기 복구 | 대조 대기 |

12월 29일에는 구현을 한 곳씩 망가뜨려 보고, 기존 51개가 놓친 규칙의 테스트 29개를 더했습니다. 모두 80개이며 코드는 고치지 않았습니다. 전이에서 빠지거나 잘못된 값, 빈 오류 사유, 깨진 결과 파일과 쓰다 만 줄의 복구를 확인합니다. 더한 테스트도 에이전트가 작성했고 QA 검토 전입니다.

U-09 외에 임시 파일에서 일부 바이트를 쓴 직후 `OSError`가 발생하도록 모의했습니다. 두 파일 모두 이전 내용이 유지되고 재시도한 사건·결과는 한 건씩만 추가됐습니다. Linux에서는 파일 크기를 제한해 쓰다 만 줄과 복구를 실제로 확인했습니다. 디스크가 가득 찬 경우와 전원 차단은 재현하지 않았습니다.
