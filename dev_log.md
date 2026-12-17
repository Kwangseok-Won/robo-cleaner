# 책상 정리 로봇팔 개발 기록

9일차 기준 · 상태 작성 · v0.12

[산출물 목록](docs/register.md) · [테스트 기록과 남은 테스트](docs/tests.md)

6–9일차는 저장소의 [5일차까지 병합된 자료](https://github.com/Kwangseok-Won/robo-cleaner/tree/0c6a30f74662e916e2e1a6865e8c7f9fb84ea61f)와 인계받은 2026-12-15 진행표를 바탕으로 재구성했습니다. 진행표 당시 6일차는 재검토 중이었고 7일차 이후는 계획이었습니다. 이후 6일차 교안 원문과 설계 보관본, 7일부터 9일까지의 쪽별 교안 노트를 확인했습니다. 6일차 원작업의 커밋 자체는 확보하지 못했습니다. 이 기록의 수치는 저장소에서 다시 실행한 결과입니다.

## 5일차까지의 기준

- [기능 분해](docs/functions.md) v0.7과 [개념 설계](docs/concept.md) v0.6은 당시의 설계와 일정만 담습니다. 손끝이 닿을지 수평 거리로 비교한 단계였습니다. 기능 블록도에서 끝을 뜻하는 흰색 알약 모양은 이미 [PR #12](https://github.com/Kwangseok-Won/robo-cleaner/pull/12)에 반영됐습니다.
- 5일차 문서에서 참조하는 [당시 D03](https://github.com/Kwangseok-Won/robo-cleaner/blob/0c6a30f74662e916e2e1a6865e8c7f9fb84ea61f/docs/requirements.md)은 높이와 반경으로 작업 영역을 설명했습니다. 문서와 PR의 범위 표기는 GitHub에서 취소선이 생기지 않도록 정리했습니다.

## 6일차 · 어느 위치에서 집을 수 있나

- [기구 설계](docs/mechanism.md)에 검사 위치 21곳을 명시했습니다. 처음 재구성할 때는 진행표에 전체 좌표가 없어 고정 배치와 두 경계의 표본을 새로 골랐습니다. 보관본과 대조한 뒤 수납장 귀퉁이 8곳과 배치에서 제외한 두 점을 별도로 검사했습니다. 반경 여유 20mm와 수납장 거리 37mm는 잠정 조건입니다. [D07 v0.2](https://github.com/Kwangseok-Won/robo-cleaner/blob/a82b9e60fb21b4d9b7619cd19a4948adf21cb382/docs/scene.md)에 반영했습니다.
- [턱 방향을 고정한 검사](scripts/check_jaw_clearance.py)에서 131mm가 나온 조건을 재현했습니다. 정면, 높이 465mm, 턱 방향 +60°에서 반경 130mm는 카메라 받침과 위팔이 0.852mm 겹쳤고 131mm는 0.110mm 떨어졌습니다. 손목 관절각 +60°에서 간섭을 빼고 계산한 99.17mm와 조건이 다릅니다.
- 위치를 아는 빨강 한 개를 5.80초에 옮겼습니다. 운반 높이 480mm에서 손목 관절각 0°의 바깥 끝은 224.12mm입니다. 배치 바깥 경계에서는 같은 높이를 쓸 수 없습니다.

## 7일차 · 무엇을 움직이고 언제 찍나

- [구동과 전원 검토](docs/drive.md)에서 세 자세를 비교한 뒤 목표 21곳의 54자세까지 검사했습니다. 수평 비교 자세에서 블록 한 개를 포함한 어깨 정적 토크의 두 배는 2.6247N·m입니다. 실물 고정과 전원은 미확인입니다.
- 한 블록 실험에서 팔 네 축과 집게가 함께 토크 한계에 닿은 스텝은 1,160개 중 23개입니다. [부품표](docs/bom.md)의 전원은 후보입니다. 16.2A는 서보 여섯 개의 정지 전류를 합한 가정값입니다.
- [센서 설계](docs/sensors.md)에서 확인한 파랑 윗면의 가시 비율은 준비 자세 8.71%, 대기 자세 100%입니다. [D07 v0.3](https://github.com/Kwangseok-Won/robo-cleaner/blob/40e4f7aeb50eb1f951e01bf768a9596e8e1d5bb7/docs/scene.md)에 촬영 조건을 넣었습니다. 실제 영상 인식 오차는 아직 재지 않았습니다.

## 8일차 · 언제 다시 시도하고 언제 멈추나

- [동작 설계](docs/behavior.md)에 전이 22건과 상태별 시간을 적었습니다. 같은 물건은 한 번 더 집을 수 있습니다. 물건당 30초를 전부 쓰면 재시도 여유가 없습니다.
- [D08 v0.5](docs/risk.md)는 운반 중 시간 한도에 도달하면 현재 자세와 집게 상태를 유지하도록 정했습니다. 속도와 집기 판별 기준을 정하려면 추가 실험이 필요합니다. [D05 위험 목록](docs/plan.md)에 담당과 확인 방법을 적었습니다. 상태 전이는 아직 테스트하지 않았습니다.

## 9일차 · 무엇을 구현하고 어떻게 확인하나

- [D06 v0.4](https://github.com/Kwangseok-Won/robo-cleaner/blob/525afc183121aab66c76931b0eeae057c309a2d1/docs/architecture.md)에 판정용 실제 좌표와 제어용 카메라 관측을 구분했습니다. 집기 상태가 불분명하면 판정 불가로 기록합니다. 파랑을 다른 색으로 잘못 알아본 선택도 확인하려고 촬영 시각의 실제 위치와 대조하도록 설계를 보완했습니다.
- [D06 v0.7](https://github.com/Kwangseok-Won/robo-cleaner/blob/e9958624d1967ee417879961cc899f78d9a061c1/docs/architecture.md)의 인터페이스를 [모듈과 함수](docs/software.md)에 연결했습니다. 물건을 놓치는 순간 손끝이 작업 영역을 벗어나면 먼저 정지합니다.
- [D04 v0.5](https://github.com/Kwangseok-Won/robo-cleaner/blob/728c5fa4c2ee99796a99b5c43d4184fc60df5d43/docs/tests.md)에서 기존 U01과 부분 실험 S01–S05의 기록을 따로 두었습니다. 8일차 전이 22행에 테스트 번호를 붙였습니다. 한 행에 중단 사유가 여럿이면 사유마다 따로 테스트합니다. 전이 테스트는 모두 미실시입니다.
- [D05](docs/wbs.md)에서 먼저 할 일은 모듈 입출력을 대조하고 단위·전이 테스트를 쓰는 일입니다. 그 뒤 W01에서 Scene과 시각을 다룹니다. 통합·요구사항·여러 에피소드 비교 테스트와 실물 테스트는 하지 않았습니다.
- 과정에서 확인할 사항은 별도 D 번호 부여 여부, 환경 표의 양식, 모델을 참조하는 제출 방식, 그림 형식, 개발 기록의 제출 위치입니다. 현재는 원본 모델을 참조하고, 개발 기록은 루트에, 위험 목록은 `docs/plan.md`에, 상세 계획은 `docs/wbs.md`에 둡니다.

## 9일차 문서 대조

- [개정 전 목록](https://github.com/Kwangseok-Won/robo-cleaner/blob/a2dd3cc445d41de053b4ddcc569b2253f1d62eae/docs/register.md)에서 v0.2 이상인 산출물 10개에 초안 표시가 남아 있었습니다. 고친 문서의 상태와 버전을 [목록](docs/register.md)과 [개발 기준](docs/wbs.md#개발-기준)에 맞췄습니다. 개정 전 문서는 각 일차의 근거로 남겼습니다.
- [D06](docs/architecture.md)의 ②에서 빈 목록과 식별 실패를 구분했습니다. ③은 접근 전에 운반 경로까지 검사할 수 있도록 놓을 자세를 함께 보냅니다. ⑧에서 종료 요청을 다시 보낼 때도 에피소드 번호는 같습니다. [D04](docs/tests.md)에서 코어와 ROS 2로 확인할 조건을 나눴습니다. 모두 설계 단계입니다.
- [시스템 관계도](docs/architecture.md#관계도)와 [상태 머신 그림](docs/behavior.md#상태-머신-그림)을 Mermaid가 지원되지 않는 환경에서도 볼 수 있도록 원본 옆에 PNG를 놓았습니다. 그림을 고칠 때는 해당 Mermaid 블록에서 PNG를 다시 만듭니다.
- [Scene 구성표](docs/scene.md)와 관련 문서의 표기를 Scene으로 맞췄습니다. 교재 원고와 예제는 [python-book](https://github.com/Kwangseok-Won/python-book)에서, 서보 사양과 부품표는 [SO-ARM100](https://github.com/TheRobotStudio/SO-ARM100/blob/main/README.md)에서 확인했습니다.

## 검토에서 바꾼 기준

[PR #13의 검토](https://github.com/Kwangseok-Won/robo-cleaner/pull/13#discussion_r4947652509)에서 (−0.20, 0, 0.40)m가 기존 높이와 반경을 만족해도 책상 밖이라는 점을 확인했습니다. [D03 v0.3](https://github.com/Kwangseok-Won/robo-cleaner/blob/525afc183121aab66c76931b0eeae057c309a2d1/docs/requirements.md)에서는 상판 경계까지 검사합니다. S-01, T-06, 집기 실험의 목표와 매 물리 스텝 검사에 같은 조건을 적용했습니다. 경계 검사 다섯 건과 한 블록 실험이 통과했습니다. 제어기가 영역 밖 명령을 거절하는 통합 테스트는 남아 있습니다.
