# Codex와 Claude Code가 한 장씩 이어 쓰는 법

작업 단위는 **디렉터리 하나**입니다. 예제와 설명을 함께 바꾸고 장별 명령으로 결과를 확인합니다. 같은 저장소에서 모델과 기준 Scene을 공유하므로 복사본마다 서로 다른 버전을 관리할 필요가 없습니다.

## 작업 시작

1. [루트 지침](../AGENTS.md)을 따릅니다. [CLAUDE.md](../CLAUDE.md)도 같은 지침을 가리킵니다. 인계받은 커밋이 있다면 `git rev-parse HEAD`, `git status -sb`와 대조하세요.
2. 주제에 해당하는 한 행을 고릅니다. 담당 장의 README와 실행 파일, 관련 공식 문서 절만 먼저 읽습니다. 잠금 파일 전체, 설치 로그, 노트북 출력은 대화에 붙이지 않습니다.
3. 한 장은 한 사람이 편집하고 다른 에이전트가 예제를 실행해 수치와 설명을 대조합니다. 공통 파일과 환경 변경은 통합 담당 한 명이 처리합니다. 동시에 다른 브랜치에서 작업할 때는 루트 지침을 따르고, 같은 파일을 동시에 수정하지 않습니다.

| 담당 경로 | 실행 파일 | 루트에서 검사 | 리뷰 기준 |
| --- | --- | --- | --- |
| `01-mujoco/` | `step.py` | `sh tutorials/check.sh 01` | 0.1초 후 공과 블록의 높이 |
| `01-mujoco/` 모델링 | `swing.py`, `inspect_scene.py`, `convert.py` | `sh tutorials/check.sh model` | 진자 좌표, 접촉력, URDF 왕복 결과 |
| `01-control/` | `track.py`, 세 XML, `replay.html` | `sh tutorials/check.sh control` | 2,001개 목표점 복원, 서보와 PD 일치, PID 최종 오차 |
| `02-warp/` | `batch.py` | `sh tutorials/check.sh 02` | 모든 월드의 시계, 블록 오차, 오버플로 |
| `02-warp/` GPU 검증 | 같은 파일 | `sh tutorials/check.sh cuda` | 실제 장치, 그래프, 드라이버 및 처리량 기록 |
| `03-gymnasium/` | `rollout.py` | `sh tutorials/check.sh 03` | 시간 제한과 각도 초과를 각각 재현 |
| `04-robotics/` | `reach.py` | `sh tutorials/check.sh 04` | 무제어와 비례 제어, 거리·보상·성공 신호 대조 |

## 짧게 인계하기

아래 예시처럼 다음 사람이 재현할 정보만 보냅니다. 실패했다면 첫 오류와 실패한 명령을 포함합니다. 공유 PR이 있을 때는 [저장소의 인계 양식](../AGENTS.md)을 사용합니다.

```text
작업 기준  <브랜치> / <전체 SHA> / <PR 또는 미공유 변경 경로>
대상       tutorials/02-warp/{README.md,batch.py} · D07의 ready Scene
검증       sh tutorials/check.sh 02 · CPU 2월드 × 20스텝 · 최종 오차 약 0.245 mm
미검증     CUDA 장치 없음
다음 작업  GPU에서 sh tutorials/check.sh cuda 실행, 장치와 그래프 사용 여부 확인
```

## 통합 전 확인

```sh
uv run --locked pytest -q tests
uv run --locked ruff check .
uv run --locked python scripts/fetch_model.py
uv run --locked python scripts/check_scene.py
sh tutorials/check.sh
```

Scene 검사는 첫 줄 `5 0.5`와 31개 PASS를 확인합니다. GPU에서는 CUDA 검사를 따로 실행합니다. 패키지 버전이나 환경 ID가 바뀌면 해당 장의 실제 출력과 공식 문서를 다시 대조하세요. CPU 실습, GPU 측정, 프로젝트의 T-01–T-08은 별도 결과로 남깁니다.
