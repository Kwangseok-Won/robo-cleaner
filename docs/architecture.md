# D06 시스템 구조 · D08 안전 개념: 책상 정리 로봇팔

D06·D08 · 시뮬레이션 작성 · 개발 · QA · 상태 초안 · v0.1 · 관련 R-01부터 R-07까지

모듈 흐름: 센서 → 인식 → 상태 기계 → 이동·그리퍼 → (mj_step) → 센서 … / 판정, 로그

## 구조 한눈에

구조는 두 겹입니다.

- **코어(core).** 계산을 하는 보통 파이썬입니다.<br />ROS 2를 부르지 않습니다. 그래서 이 PC에서 `uv run pytest`로 테스트할 수 있습니다.
- **노드(node).** 코어를 감싸는 얇은 ROS 2 프로그램입니다.<br />메시지를 받아 코어를 부르고 결과를 메시지로 보냅니다.

## 관계도

- 센서 → 인식: ① 컬러·깊이 사진
- 인식(Perception) → 상태 기계: ② 물건 목록
- 상태 기계 → 이동·그리퍼: ③ 작업 목표 또는 촬영 대기 자세 복귀
- 이동·그리퍼 → 상태 기계: ④ 도착·잡았는지
- 이동·그리퍼 → MuJoCo 장면: ⑤ 관절 커맨드
- MuJoCo 장면 → 센서: ⑥ 영상·관절 상태·시각
- 센서 → 이동·그리퍼: ⑦ 관절 각도·그리퍼 관절의 위치와 토크(torque)
- 상태 기계 → 판정: ⑧ 종료 요청과 집기 상태. 시뮬레이터 → 판정: ⑧ 블록의 실제 위치
- 모든 모듈 → 로그: ⑨ 선택·재시도 이력, 상태·이벤트, 판정 결과

| 모듈 | 맡는 일 | 코어(ROS 2 없이 도는 파이썬) | 감싸는 노드 | 지금 있는 것 |
| --- | --- | --- | --- | --- |
| 센서, MuJoCo 장면 | 관절 명령을 받아 시간을 한 스텝씩 진행합니다.<br />위 카메라의 컬러·깊이 사진과 관절 상태를 읽습니다 | Scene을 읽고, 제어 주기만큼 진행하고, 관절 상태와 사진을 돌려주는 클래스 | `simulator` | `scenes/desk_v0.xml`과 정지 화면 렌더링 스크립트가 있습니다. ROS 2에서 사진과 좌표를 보내는 기능은 설계 단계입니다 |
| 인식 | 사진에서 물건의 종류(색), 위치, 방향을 찾아 목록으로 만듭니다 | 사진 두 장과 카메라 포즈를 받아 물건 목록을 돌려주는 함수 | `perception` | 없습니다 |
| 상태 기계 | 목록에서 다음 물건과 놓을 수납장을 고르고,<br />다가가기 → 집기 → 옮기기 → 놓기 → 확인을 차례로 지시합니다 | 지금 상태와 관측을 받아 다음 상태와 손끝 목표를 돌려주는 함수 | `task` | 없습니다 |
| 이동·그리퍼 | 손끝 목표를 Inverse Kinematics로 관절 명령으로 바꾸고, 그리퍼를 열고 닫습니다.<br />작업 영역과 속도를 매 주기 검사합니다 | 손끝 목표를 관절 각도로 푸는 함수, 한 주기의 명령을 만드는 함수, 한계 검사 | `arm` | 없습니다 |
| 판정 | 각 episode의 결과를 판정합니다 | 낙하 이력을 누적하고 최종 배치를 집계해 `judge_episode()`를 부릅니다 | `episode_judge` | `src/judge.py`와 단위 테스트 9개가 있습니다. 관측값 집계는 설계 단계입니다 |
| 로그 | 사건과 각 episode의 결과를 파일에 남깁니다 | 사건 한 건을 JSON 한 줄로, episode마다 결과를 results.csv 한 줄로 쓰는 함수 | `logger` | 없습니다 |

4일차의 "판정·로그" 한 칸을 판정과 로그로 나누었습니다.

## 인터페이스 표

위치는 월드 좌표계 기준입니다.

단위는 길이 m, 각도 rad, 시간 s, 토크 N·m입니다.

이 표는 모듈 사이의 약속이고, ROS 2의 이름과 타입은 다음 절에 있습니다.

| 번호 | 보내는 쪽 → 받는 쪽 | 데이터 | 형식·단위 | 언제 | 관련 R 코드 |
| --- | --- | --- | --- | --- | --- |
| ① | 센서 → 인식 | 컬러 사진, 깊이 사진 | RGB 배열(높이×너비×3), 깊이 m | 다시 볼 때마다(대기 자세에서) | R-01 |
| ② | 인식 → 상태 기계 | 물건 목록 | [(이름, 종류, x·y·z, yaw)], meter, rad | 찾기가 끝날 때 | R-01, R-07 |
| ③ | 상태 기계 → 이동·그리퍼 | 작업 목표 또는 촬영 대기 자세 복귀 | 대기 여부, x·y·z m, yaw rad, 그리퍼 각도 rad | 상태가 바뀔 때 | R-01, R-03 |
| ④ | 이동·그리퍼 → 상태 기계 | 도착 여부, 잡았는지 | 남은 거리 m, True/False | 이동이나 집기가 끝날 때 | R-04 |
| ⑤ | 이동·그리퍼 → MuJoCo | joint 커맨드 | data.ctrl. 팔 5개 rad, 그리퍼 1개 rad | 매 제어 주기 | R-05 |
| ⑥ | MuJoCo → 센서 | 영상, joint 상태, 시뮬레이션 시각 | RGB 배열, 깊이 m, rad, rad/s, N·m, s | 매 주기. 영상은 다시 볼 때만 | R-01 |
| ⑦ | 센서 → 이동·그리퍼 | joint 각도, 그리퍼 joint의 위치와 토크 | rad, N·m | 매 제어 주기 | R-04, R-05 |
| ⑧ | 시뮬레이터 → 판정 | 블록 5개의 실제 위치와 시각 | m, s | 초기화 직후와 매 물리 스텝 | R-01, R-02, R-07 |
| ⑧ | 상태 기계 → 판정 | 종료 시각과 집게에 남은 물건 이름 | 시뮬레이션 시각, 문자열 | episode가 끝날 때 | R-01, R-03 |
| ⑨ | 모든 모듈 → 로그 | 선택·재시도 이력, 상태·이벤트, 판정 결과 | JSON 한 줄 | 이벤트마다 | R-04, R-06, R-07 |

- ⑤의 joint 커맨드는 팔 5개와 그리퍼 1개이고 모두 rad입니다. 이름은 `shoulder_pan`, `shoulder_lift`, `elbow_flex`, `wrist_flex`, `wrist_roll`, `gripper`입니다.
- ④와 ⑦의 "잡았는지"는 그리퍼 joint의 위치와 토크로 봅니다.<br />SO-101에는 손가락 접촉 센서가 없습니다. Threshold는 테스트해서 정합니다.
- 제어 주기는 0.02초(잠정)로 잡았습니다. 모델의 시간 간격 0.005초의 네 스텝입니다.<br />[교재 원고 7.10절](https://github.com/playideas/python-book/blob/main/manuscript-vol3/chapters/07-hardware.md#710-작은-컴퓨터-무엇을-어디서-돌릴까)은 SO-101에 50 Hz 안팎으로 목표를 보낸다고 적습니다. 사진 크기는 아직 정하지 않았습니다.

## ROS 2 설계

이름과 틀은 수업 코드에서 가져왔고, 표에 그 파일을 적었습니다.

수업 코드는 수업 저장소의 `src/05-ros2-basics/`와 `src/06-urdf/`입니다.

### 노드

| 노드 | 감싸는 모듈 | 하는 일 | 수업 코드의 본보기 | 지금 |
| --- | --- | --- | --- | --- |
| `simulator` | 센서, MuJoCo 장면 | MuJoCo의 데이터(`MjData`)를 혼자 가지고 `mj_step`도 혼자 부릅니다.<br />joint 커맨드를 받아 제어 주기만큼 진행하고, 시각과 joint 상태를 알립니다.<br />요청을 받으면 사진을 찍어 보냅니다.<br />블록의 진짜 위치도 알립니다 | `시뮬레이터노드.py`(노드 이름도 `simulator`) | 설계만 있습니다 |
| `perception` | 인식 | 사진을 받아 물건 목록을 보냅니다.<br />받은 사진의 시각을 그대로 적습니다 | `센서노드.py`(받은 머리말을 그대로 복사해 보냅니다) | 설계만 있습니다 |
| `task` | 상태 기계 | 물건 목록을 받아 다음 손끝 목표를 액션으로 보냅니다.<br />episode의 시간 한도를 봅니다 | `판단노드.py`(판단 자리), `이동클라이언트.py`(액션 클라이언트) | 설계만 있습니다 |
| `arm` | 이동·그리퍼 | 액션 서버입니다.<br />손끝 목표를 받아 joint 커맨드를 매 주기 보내고, 남은 거리를 중간에 알리고, 끝나면 결과를 돌려줍니다 | `이동서버.py`(액션 서버, 목표 검사, 취소) | 설계만 있습니다 |
| `episode_judge` | 판정 | 블록의 진짜 위치를 듣다가 episode가 끝나면 `judge_episode()`로 판정합니다 | 없습니다. 진짜 값을 듣는 자리는 `센서노드.py`가 `true_position`을 듣는 것과 같습니다 | 설계만 있습니다 |
| `logger` | 로그 | 모든 노드의 로그와 판정 결과를 `logs/`의 파일로 씁니다 | `로그노드.py`(로그 수준), `녹화보기.py`(녹화에서 로그 읽기) | 설계만 있습니다 |

- 판단 노드는 `task`, 판정 노드는 `episode_judge` 입니다.
- 판정과 로그는 처음에는 한 노드로 시작해도 됩니다.

### 토픽, 서비스, 액션

"번호"는 위 인터페이스 표의 줄입니다.

이름은 상대 이름으로 적었습니다(5장 20차시의 이름 규칙).

`/clock`, `/tf`, `/tf_static`, `/rosout`만 ROS 2가 정한 절대 이름입니다.

| 번호 | 이름 | 종류 | 타입 | 보내는 노드 → 받는 노드 | 수업 코드에 본보기가 있나 |
| --- | --- | --- | --- | --- | --- |
| ⑥ | `/clock` | 토픽 | `rosgraph_msgs/msg/Clock` | `simulator` → `use_sim_time`을 켠 모든 노드 | 있습니다. `b16_sim_time.py` |
| ⑥, ⑦ | `joint_states` | 토픽 | `sensor_msgs/msg/JointState` | `simulator` → `arm` | 있습니다.<br />6장 26차시의 `/joint_states`(`b12_rsp.sh`, `tf도구.py`).<br />시각을 찍어 한 스텝씩 맞추는 틀은 `시뮬레이터노드.py`의 `true_position` |
| ⑤ | `joint_command` | 토픽 | `sensor_msgs/msg/JointState` | `arm` → `simulator` | 틀만 있습니다.<br />`판단노드.py`의 `cmd_vel`(받은 시각을 그대로 적어 보냅니다).<br />joint 커맨드 토픽은 수업 코드에 없습니다 |
| ① | `capture` | 서비스 | `std_srvs/srv/Trigger` | `task` → `simulator` | 틀만 있습니다.<br />`모터서버.py`와 `모터스위치.py`(`std_srvs/srv/SetBool`) |
| ① | `camera/top/image_raw`, `camera/top/depth`, `camera/top/camera_info` | 토픽 | `sensor_msgs/msg/Image` 둘, `sensor_msgs/msg/CameraInfo` | `simulator` → `perception` | 없습니다 |
| ① | `/tf_static`의 `world` → `camera_top` | tf2 정적 변환 | `tf2_msgs/msg/TFMessage`(안에 `geometry_msgs/msg/TransformStamped`) | `simulator` → `perception` | 있습니다.<br />6장 27차시의 `b16_static_camera.py` |
| ② | `objects` | 토픽 | `vision_msgs/msg/Detection3DArray` | `perception` → `task` | 틀만 있습니다.<br />`센서노드.py`. 이 타입은 수업 코드에 없습니다 |
| ③, ④ | `move_arm` | 액션 | `robo_cleaner_interfaces/action/MoveArm`(새로 만듭니다) | `task`(클라이언트) → `arm`(서버) | 있습니다.<br />`인터페이스패키지.sh`의 `MoveTo.action`, `이동서버.py`, `이동클라이언트.py`, `b19_action.sh` |
| ⑧ | `/tf`의 `world` → `truth/<블록 이름>` | tf2 변환 | `tf2_msgs/msg/TFMessage`(안에 `geometry_msgs/msg/TransformStamped`) | `simulator` → `episode_judge` | 틀만 있습니다.<br />6장 27차시의 동적 변환과 `tf도구.py`의 `변환` |
| ⑧ | `judge_episode` | 서비스 | `robo_cleaner_interfaces/srv/JudgeEpisode`(설계) | `task` → `episode_judge` | 서비스 호출은 `모터스위치.py`, 서버는 `모터서버.py` 참고 |
| ⑨ | `episode_result` | 토픽 | `std_msgs/msg/String`(JSON 한 줄) | `episode_judge` → `logger` | 틀만 있습니다.<br />5장 20차시의 발행과 구독 |
| ⑨ | `/rosout` | 토픽 | `rcl_interfaces/msg/Log` | 모든 노드 → `logger`, 녹화기 | 있습니다.<br />`로그노드.py`, `b25_record.sh`, `녹화보기.py` |

타입을 고른 까닭과 다른 선택지입니다.

- **표준 타입을 먼저 썼습니다.** 작업 목표와 종료 판정에는 각각 `MoveArm`과 `JudgeEpisode`를 설계했습니다.
- **`judge_episode`.** 요청에 종료 시각 `builtin_interfaces/Time end_stamp`와 집게에 남은 물건 `string held_object`를 담습니다. `task`가 선택한 이름과 `arm`의 마지막 `holding` 결과를 사용하고 빈손이면 빈 문자열을 보냅니다. 응답 `bool success`와 `string message`에는 판정 처리 완료 여부와 사유를 담습니다. 한 판의 성공 여부는 `episode_result`에 기록합니다.
- **`joint_states`.** 관절 이름 여섯은 6장 28차시의 SO-101 표와 같습니다.<br />`position`은 rad, `velocity`는 rad/s, `effort`는 구동기의 토크(N·m)입니다. 코어는 `effort`에 MuJoCo의 `data.actuator_force`를 넣습니다.<br />머리말의 시각은 시뮬레이션 시각입니다.
- **`joint_command`.** 관절 이름, 목표 각도, 시각이 한 메시지에 들어 있어서 `joint_states`와 같은 타입을 골랐습니다.<br />`simulator`는 명령의 이름 여섯이 맞는지 봅니다. 이름이 하나라도 다르면 오류를 기록하고 그 명령을 쓰지 않습니다.<br />궤적을 보내는 표준 타입은 `trajectory_msgs/msg/JointTrajectory`입니다. 수업 저장소의 `ros/Dockerfile.sys`는 "팔 제어 메시지"로 `control_msgs` 패키지를 깝니다. 그 안의 `control_msgs/msg/JointCommand`도 joint 커맨드에 맞는 꼴이지만 기본 이미지에는 없습니다. `MoveArm`을 만들 때 다시 봅니다.
- **`objects`.** 물건마다 종류, 포즈, 크기가 필요합니다.<br />수업 저장소의 `ros/Dockerfile`(커밋 `df29467`)은 `vision_msgs`와 `cv_bridge`를 깝니다. 이미지가 예전 Dockerfile로 만든 것이면 없을 수 있습니다. 그때는 이미지를 다시 만들거나, 종류마다 토픽 하나씩 `geometry_msgs/msg/PoseArray`로 보냅니다.
- **`capture`.** 위 카메라는 팔이 대기 자세일 때만 책상을 가리지 않고 봅니다. 그래서 사진은 상태 기계가 요청할 때만 찍습니다.
- **`move_arm`.** 수업의 `MoveTo` 액션은 목표가 x와 y뿐입니다. 같은 세 부분(목표, 결과, 중간 알림)에 칸을 더한 타입을 만듭니다.

| 부분 | 칸 | 타입 | 뜻 |
| --- | --- | --- | --- |
| 목표(goal) | `standby` | bool | 참이면 촬영 대기 자세로 복귀합니다. 거짓이면 아래 작업 목표를 사용합니다 |
| 목표 | `x`, `y`, `z` | float64 | `gripperframe`이 갈 곳. `world` 기준, m |
| 목표 | `yaw` | float64 | 턱이 벌어지는 방향, rad.<br />작업 목표에서는 손끝이 아래를 봅니다 |
| 목표 | `gripper` | float64 | 그리퍼 joint의 목표 각도, rad.<br />-0.1745부터 1.7453까지 |
| 결과(result) | `error` | float64 | 끝났을 때 목표까지 남은 거리, m |
| 결과 | `holding` | bool | 그리퍼가 물건에 막혀 멈췄는지 |
| 중간 알림(feedback) | `remaining` | float64 | 지금 남은 거리, m |

`.action` 파일 안의 순서는 목표, 결과, 중간 알림입니다(5장 22차시).

작업 목표는 작업 영역 밖에 있거나 Inverse Kinematics의 답이 없으면 거절합니다. 수업의 `이동서버.py`가 5 m보다 먼 목표를 거절하는 자리입니다.

재촬영할 때는 빈손으로 `standby=true`를 보냅니다. `arm`은 장면의 `standby` 키프레임에서 관절 목표 여섯 개만 읽어 집게가 위를 보는 자세로 이동합니다. 복귀 중에도 매 주기 R-05를 검사합니다. `task`는 도착을 확인한 뒤 `capture`를 요청합니다. 판 도중에 장면 전체를 키프레임으로 초기화하면 옮겨 놓은 블록까지 원위치로 돌아갑니다.

SO-101은 관절이 5개라서 손끝이 아래를 보는 자세에서는 위치와 yaw만 정할 수 있습니다. `wrist_roll`이 한 바퀴를 다 돌지 못하므로, 턱을 어느 쪽에 둘지는 `arm` 노드가 두 방향 가운데 하나를 고릅니다.

이 표는 아직 설계입니다.

### 시뮬레이션과 시간

- **시간을 진행하는 것은 `simulator` 노드 하나입니다.** MuJoCo의 데이터(`MjData`)는 이 노드만 가지고, `mj_step`도 이 노드만 부릅니다.<br />`arm`은 역기구학에 필요한 팔의 치수와 `standby` 관절 목표를 모델에서 읽습니다.
- **한 스텝.** 제어 주기 0.02초(잠정)에 `mj_step`을 네 번 합니다.<br />제어 주기가 모델의 시간 간격의 정수배가 아니면 코어가 오류를 냅니다.
- **시각은 스텝 수로 셉니다.** 시뮬레이션 시각은 스텝 수에 주기를 곱한 나노초 정수입니다.<br />MuJoCo의 `data.time`은 실수를 더해 가는 값이라서, 두 노드가 같은 시각인지 견주는 열쇠로 쓰지 않습니다.
- **록스텝(lockstep).** 5장 23차시의 `시뮬레이터노드.py`와 같은 약속입니다. 차례는 셋입니다.<br />먼저 `simulator`가 시각 t를 찍은 `joint_states`를 보냅니다.<br />다음에 `arm`이 같은 시각을 찍은 `joint_command`를 보냅니다. 목표가 없을 때도 지금 목표를 유지하는 명령을 보냅니다.<br />끝으로 `simulator`는 시각이 지금 시각과 같은 명령만 받아 한 스텝 가고, `/clock`과 다음 `joint_states`를 보냅니다. 시각이 다른 명령은 버리고 경고를 기록합니다.<br />이렇게 하면 메시지가 도착하는 때와 상관없이 episode마다 결과가 같아집니다.
- **록스텝은 벽시계를 기다리지 않습니다.** 명령이 오는 대로 다음 스텝을 가므로 시뮬레이션이 실제 시간보다 빨리 갑니다.<br />실제 시간에 맞춰 보려면 스텝 사이에 기다림을 넣어야 합니다.
- **첫 메시지가 사라질 때.** `시뮬레이터노드.py`의 `멈췄으면_다시_알리기`처럼, 벽시계로 0.5초 동안 한 스텝도 못 갔으면 지금 상태와 `/clock`을 다시 알립니다.<br />`arm` 노드를 껐다가 다시 켜면 이 알림을 받고 이어 갑니다.
- **시뮬레이션 시각.** `simulator`가 스텝마다 `/clock`에 지금 시각을 보냅니다. 다른 노드는 파라미터 `use_sim_time`을 켜고 그 시각을 따릅니다(5장 22차시의 `b16_sim_time.py`).<br />episode의 제한 시간(120초)과 실제로 걸린 시간은 모두 이 시각으로 잽니다.<br />`/clock`을 보내는 노드가 없으면 타이머가 불리지 않습니다(5장 22차시의 자주 하는 실수).
- **액션 서버의 스레드.** `arm` 노드는 액션을 실행하는 동안에도 `joint_states`를 받아야 합니다.<br />수업의 `이동서버.py`는 `MultiThreadedExecutor`로 돌고, 5장 22차시는 콜백 그룹을 나누지 않으면 효과가 없다고 적습니다.
- **좌표계.** `robot_state_publisher`(6장 26차시)는 URDF가 있어야 합니다. Menagerie의 SO-101 폴더에는 MJCF만 있습니다.<br />1단계에서는 띄우지 않고, `world`와 `camera_top`과 `truth/<블록 이름>`만 tf2로 알립니다. 받침이 움직이는 2단계에서 다시 봅니다.

### 판정과 기록이 듣는 법

- **판정.** `simulator`는 블록 다섯 개의 진짜 위치를 tf2로 알립니다. 좌표계 이름은 `truth/block_red_0`처럼 `truth/`로 시작합니다.<br />`episode_judge`만 이 이름을 봅니다. `perception`과 `task`는 보지 않기로 합니다. 수업의 점 로봇에서 판단 노드가 `true_position`을 듣지 않는 것과 같은 약속입니다.
- **낙하(T-03).** `episode_judge`는 처음 위치를 저장하고 물리 스텝마다 블록 5개의 위치를 확인합니다. 책상 밖으로 떨어져 중심이 상판 높이 0.40 m 아래로 내려간 블록의 이름을 집합에 넣습니다. 다시 올려놓아도 이름을 유지하며 같은 블록은 한 번만 셉니다. 새 판을 시작할 때 집합을 비웁니다.
- **종료(T-01~T-04).** `judge_episode` 요청의 종료 시각까지 모든 표본을 확인합니다. 관측이 누락되면 판정 불가로 기록합니다. 수납장에 안착한 대상 중 `held_object`를 제외해 `placed`를 만듭니다. 대상별 목적지, `placed`, 낙하 집합의 크기, 시뮬레이션 경과 시간을 `src/judge.py`의 `judge_episode()`에 넘깁니다.
- **선택과 재시도(T-05, T-08).** `task`는 선택한 물건의 이름, 시도 순서와 실패 사유를 ⑨에 남깁니다. T-08에서는 이 기록에서 파란 블록의 선택이 0회인지, `episode_judge`가 잰 처음과 끝의 3차원 변위가 5 mm 이하인지 모두 확인합니다.
- **기록.** `episode_judge`는 결과를 `episode_result`에 JSON 한 줄로 보냅니다. `logger`가 그 줄을 `logs/`의 results.csv에 한 줄로 씁니다(R-06).<br />노드마다 `get_logger()`로 남긴 로그는 `/rosout`으로 모이고, `logger`가 `logs/`에 JSON 한 줄씩 씁니다.

### 정하지 못한 것

- 사진의 크기와 인코딩, `Detection3DArray`의 어느 칸에 무엇을 넣을지.
- "잡았는지"의 Threshold(그리퍼 joint의 위치와 토크).
- joint 커맨드의 속도 한계(S-02).
- 무작위 배치를 누가 하는지. 지금은 `simulator`가 씨앗을 받아 하는 것으로 잡았습니다.
- 여러 episode를 잇달아 돌리는 방법. episode마다 launch를 다시 띄우는 것이 가장 단순합니다.
- 록스텝을 실제 시간에 맞출지.

## D08 안전 개념

이 표는 시뮬레이션 episode의 정지와 기록 규칙입니다.

실물 로봇의 안전 기능은 이 표로 정해지지 않습니다.

"맡는 노드" 열은 ROS 2 설계의 자리입니다. 다섯 줄 모두 아직 만들지 않았습니다.

| 번호 | 하면 안 되는 일 | 감지 방법 | 막는 동작 | 맡는 노드 | 관련 R 코드 |
| --- | --- | --- | --- | --- | --- |
| S-01 | 손끝이 작업 영역 밖으로 나감 | 목표를 받을 때 검사,<br />매 주기 손끝 위치 검사 | 목표 거절.<br />움직이는 중이면 즉시 정지, 그리퍼는 쥔 채 유지 | `arm` | R-05 |
| S-02 | 물건을 든 채 빠르게 움직임 | 한 주기에 바뀌는 joint 커맨드의 크기 검사 | 이동 속도 제한 | `arm` | R-02 |
| S-03 | 명령이 끊겨도 계속 움직임 | 0.5초(잠정) 안에 새 명령이 없음(watchdog) | 지금 자세에서 멈춤 | `simulator` | R-05 |
| S-04 | 사진이 이상하거나 episode가 시간 한도를 넘김 | 깊이 값이 오지 않음,<br />episode 경과 시간 120초 초과 | 대기 자세에서 멈추고 까닭을 기록 | `task` | R-03 |
| S-05 | 정리 규칙에 없는 물건을 밂 | episode가 끝날 때 처음 위치와 비교(5 mm) | 기록.<br />다음 설계에서 그 물건 둘레를 피하는 길을 넣음 | `episode_judge` | R-07 |

S-01과 S-02는 예시문 A의 두 줄을, S-03은 예시문 B의 watchdog 줄을, S-04는 [교재 원고 21.1절](https://github.com/playideas/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#211-요구사항과-설계)의 watchdog을 가져온 것입니다.

0.5초는 교안의 예시 값입니다.

- S-02의 한계 값은 정하지 않았습니다.
- S-03은 록스텝에서 뜻이 조금 달라집니다. 명령이 오지 않으면 시뮬레이션이 가지 않으므로, 지금 자세에서 멈추는 것은 저절로 지켜집니다.<br />남는 문제는 episode가 끝나지 않는 것입니다. 그래서 `simulator`는 벽시계로 0.5초마다 지금 상태를 다시 알리고, 그래도 2초(잠정) 동안 지금 시각의 명령이 없으면 까닭을 기록하고 episode를 끝냅니다.<br />실물로 옮기면 이 줄은 드라이버 노드의 일이 됩니다. 명령이 끊기면 드라이버가 그 자세에서 멈춰야 합니다.

## 뒤 단계를 막지 않으려고 고른 것

- 물건 위치는 월드 좌표계 기준으로 주고받습니다.<br />바퀴를 달면 팔 받침이 움직이므로, 받침 기준 위치는 tf2로 바꿉니다(6장 27차시).
- 상태 기계는 작업 목표와 대기 자세 복귀를 요청하고, 팔 관절 각도 계산은 `arm`에 맡깁니다.<br />[교재 원고 21.8절](https://github.com/playideas/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기)도 인지와 판단은 그대로 쓴다고 적습니다.
- 이동 바닥의 자리는 속도 명령 `cmd_vel`(`geometry_msgs/msg/TwistStamped`, v m/s, ω rad/s)로 남겨 두었습니다.<br />5장 23차시의 점 로봇이 쓰는 토픽이고, 예시문 B의 인터페이스 표와 같은 형식입니다.
- 바퀴를 달면 안전 개념에 예시문 C의 줄을 더합니다. 팔을 편 채 이동하지 않고, 이동 명령 전에 팔이 접혔는지 확인합니다.
- 실물 SO-101로 옮길 때는 `simulator` 자리에 서보 드라이버 노드를 끼우고 `use_sim_time`을 끕니다.<br />[교재 원고 21.8절](https://github.com/playideas/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기)은 관절 각도의 영점과 방향을 보정으로 맞춰야 한다고 적습니다.
