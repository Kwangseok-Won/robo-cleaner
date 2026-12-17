# D06 시스템 구조 · 책상 정리 로봇팔

D06 · 9일차 개정 · 시뮬레이션 작성 · 개발·QA 검토 · 상태 작성 · v0.9 · 관련 R-01–R-07

[4일차 원안 v0.1](https://github.com/Kwangseok-Won/robo-cleaner/blob/0c6a30f74662e916e2e1a6865e8c7f9fb84ea61f/docs/architecture.md) · [요구사항 D03](requirements.md) · [소프트웨어 구조](software.md) · [테스트 목록 D04](tests.md) · [개발 계획 D05](wbs.md) · [동작 설계](behavior.md) · [안전 개념 D08](risk.md)

**물건을 고를 때는 사진을 쓰고, 한 에피소드의 결과를 판정할 때는 Scene의 실제 좌표를 씁니다.** [Scene](../scenes/desk_v0.xml), [알려진 좌표에서 한 블록을 옮긴 실험](../scripts/pick_poc.py), [판정 함수](../src/judge.py)는 이미 있습니다. 카메라로 물건을 골라 한 에피소드를 끝내는 제어기와 ROS 2 노드 여섯 개는 설계 단계입니다.

## 구조 한눈에

- **코어(core).** 계산을 하는 보통 파이썬입니다.<br />ROS 2 없이 테스트합니다. 지금은 `uv run --locked pytest -q tests/test_judge.py`로 판정 함수의 테스트 9개를 실행할 수 있습니다.
- **노드(node).** 코어를 감싸는 얇은 ROS 2 프로그램입니다.<br />메시지를 받아 코어를 부르고 결과를 메시지로 보냅니다.

## 관계도

그림의 번호는 아래 [인터페이스 표](#인터페이스-표)와 같습니다. 양쪽에 화살표가 있으면 요청과 응답을 함께 표시한 것입니다. ③은 `task`가 보내는 목표이고 ④는 `arm`이 돌려주는 결과입니다. ⑧의 실제 좌표는 판정기만 받습니다.

<table>
<tr><th width="50%">Mermaid</th><th width="50%"><a href="img/architecture.png">관계도 PNG 열기</a></th></tr>
<tr><td>

```mermaid
flowchart TD
    subgraph simulator
        scene["SO-101"] -->|"⑥ 상태"| sensor["카메라·관절"]
    end
    task["task"] -->|"① 촬영 요청"| sensor
    sensor -->|"① 촬영 응답"| task
    sensor -->|"① 영상"| perception["perception"]
    perception -->|"② 물건 목록"| task
    task <-->|"③ 목표·④ 결과"| arm["arm"]
    arm -->|"⑤ 관절 명령"| scene
    sensor -->|"⑦ 관절 상태"| arm
    scene -->|"⑧ 판정 표본"| judge["episode_judge"]
    scene -->|"⑧ 정지 알림"| task
    task <-->|"⑧ 종료 요청·응답"| judge
    judge -->|"⑨ 한 에피소드의 결과"| logger["logger"]
    events["각 모듈"] -->|"⑨ 사건·사유"| logger
```

</td><td>

[![시뮬레이터, 인식, 상태 머신, 팔, 판정기와 기록 노드가 주고받는 값과 방향(①–⑨)](img/architecture.png)](img/architecture.png)

</td></tr>
</table>

①에서 `task`는 팔이 빈손으로 대기 자세에 도착했는지 확인한 뒤 `simulator`에 `capture`를 요청합니다. `simulator`는 처리 여부와 사유를 `task`에 응답하고, 사진은 별도 토픽으로 `perception`에 보냅니다. 영상을 받는 `perception`이 컬러·깊이·카메라 정보의 시각이 모두 같은지 검사합니다. 하나라도 빠지거나 시각이 어긋나면 오류를 기록하고 그 촬영의 ② 목록을 발행하지 않습니다. 정상 목록에는 촬영 시각을 그대로 붙입니다. 물건이 하나도 보이지 않아도 빈 목록을 발행합니다. 한 번에 한 건만 요청하고, `task`는 성공 응답과 새 목록을 모두 받은 뒤 선택합니다. 앞선 촬영의 목록이나 시각이 서로 다른 영상은 쓰지 않습니다.

### 코어가 주고받을 값

[소프트웨어 구조서](software.md#모듈과-함수)에 파일, 함수 인자, 입출력과 단위를 적었습니다. 그림의 `simulator`는 에피소드의 시뮬레이션 시간을 진행하고 `arm`은 매 제어 주기에 손끝 위치를 확인합니다. 둘이 쓰는 감시 함수는 `safety.py`에 둡니다. `episode_judge`는 실제 좌표로 판정 입력을 만들고, R-01부터 R-03까지의 Must 판정은 기존 [judge.py](../src/judge.py) 에 맡깁니다.

## 인터페이스 표

위치는 월드 좌표계 기준입니다. 길이는 m, 각도는 rad, 시간은 s, 토크는 N·m입니다. ROS 2의 이름과 타입은 [다음 절](#ros-2-설계)에 있습니다.

| 번호 | 보내는 쪽 → 받는 쪽 | 데이터 | 형식·단위 | 언제 | 관련 R 코드 |
| --- | --- | --- | --- | --- | --- |
| ① | 상태 머신 → 센서 → 상태 머신 | 촬영 요청과 응답 | 요청은 빈 값, 응답은 처리 여부와 사유 | 빈손으로 대기 자세에 도착했을 때 | R-01 |
| ① | 센서 → 인식(Perception) | 컬러 사진, 깊이 사진, 카메라 정보와 촬영 시각 | RGB 배열(높이×너비×3), 깊이 m, 시각 s | 촬영할 때 | R-01 |
| ② | 인식 → 상태 머신 | 촬영 시각과 물건 목록(식별 실패 시 해당 추적 이름은 빈 문자열) | 시각 s, 물건별 추적 이름·색·중심(x·y·z)·크기 m·긴 변의 방향 rad | 찾기가 끝날 때 | R-01, R-07 |
| ③ | 상태 머신 → 이동·그리퍼 | 작업 목표와 ②의 관측 목록 또는 촬영 대기 자세 복귀 | 대기 여부, x·y·z m, 턱 방향 yaw rad, 그리퍼 각도 rad, 관측 목록과 대상 이름, 놓을 때의 손끝 위치(m)와 턱 방향(rad) | 작업·복귀 요청 시 | R-01, R-03, R-05, R-07 |
| ③ | 상태 머신 → 이동·그리퍼 | 지금 진행 중인 목표의 취소 요청 | 수락한 목표의 식별자(Goal UUID)로 취소 API 호출 | 진행 중에 정지할 때 | R-03, R-05 |
| ④ | 이동·그리퍼 → 상태 머신 | 남은 거리, 도착 여부, 집기 상태와 중단 사유 | 거리 m, 액션 상태, 쥠·빈손·불명, 사유 코드 | 진행 중 거리 알림, 종료 시 결과 | R-04, R-05 |
| ⑤ | 이동·그리퍼 → MuJoCo | joint 커맨드 | data.ctrl. 팔 5개 rad, 그리퍼 1개 rad | 매 제어 주기 | R-05 |
| ⑥ | MuJoCo → 센서 | 영상, joint 상태, 시뮬레이션 시각 | RGB 배열, 깊이 m, rad, rad/s, N·m, s | 매 주기. 영상은 다시 볼 때만 | R-01 |
| ⑦ | 센서 → 이동·그리퍼 | 관절 각도·각속도·구동기 토크 | rad, rad/s, N·m | 매 제어 주기 | R-04, R-05 |
| ⑧ | 시뮬레이터 → 판정 | 블록 5개의 실제 위치·회전과 시각 | m, 단위 쿼터니언, s | 초기화 직후와 매 물리 스텝 | R-01, R-02, R-07 |
| ⑧ | 시뮬레이터 → 상태 머신 | 명령 단절로 인한 정지 | 에피소드 번호, 마지막 시각 s, 사유 | D08 S-03으로 중단할 때 | R-05 |
| ⑧ | 상태 머신 → 판정 | 에피소드 번호, 종료 시각, 집기 상태와 선택 기록, 중단 사유 | 시각 s, 추적 이름·색·추정 중심 m | 에피소드가 끝날 때 | R-01, R-03, R-07 |
| ⑧ | 판정 → 상태 머신 | 종료 요청 처리 여부와 사유 | bool, 문자열 | 요청을 처리한 뒤 | R-06 |
| ⑨ | 모든 모듈 → 로그 | 선택·재시도 이력, 상태·이벤트, 판정 결과 | JSON 한 줄 | 이벤트마다 | R-04, R-06, R-07 |

- ⑤의 joint 커맨드는 팔 5개와 그리퍼 1개이고 모두 rad입니다. 이름은 `shoulder_pan`, `shoulder_lift`, `elbow_flex`, `wrist_flex`, `wrist_roll`, `gripper`입니다.
- ④의 집기 상태는 ⑦의 그리퍼 관절각과 구동기 토크로 추정합니다. SO-101에는 손가락 접촉 센서가 없습니다. 문턱은 빈손과 쥔 상태를 비교해 정합니다.
- 제어 주기는 0.02초(잠정)로 잡았습니다. 모델의 시간 간격 0.005초의 네 스텝입니다.<br />[교재 원고 7.10절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/07-hardware.md#710-작은-컴퓨터-무엇을-어디서-돌릴까)은 SO-101에 50 Hz 안팎으로 목표를 보낸다고 적습니다. [센서 검사](sensors.md)에 쓴 640×480픽셀을 첫 촬영 크기 후보로 둡니다.

## ROS 2 설계

[D05](wbs.md)의 W01–W06에서는 코어를 직접 호출합니다. [개발 환경](env.md)에서 ROS 2 Lyrical의 `rclpy`는 Python 3.14, 프로젝트의 MuJoCo는 uv의 Python 3.15에 있습니다. 현재 Docker 이미지에는 `vision_msgs`도 없습니다. W07에서 한 프로세스의 `rclpy`와 MuJoCo 동작, ② 메시지 송수신을 확인합니다. W06과 W07을 마치면 W08에서 여섯 노드를 연결해 [I-01–I-05](tests.md)를 다시 실행합니다.

이름과 틀은 수업 저장소의 `src/05-ros2-basics/`와 `src/06-urdf/`에서 가져왔습니다. 표에는 본보기 파일을 적었습니다.

### 노드

| 노드 | 감싸는 모듈 | 하는 일 | 수업 코드의 본보기 | 지금 |
| --- | --- | --- | --- | --- |
| `simulator` | 센서, MuJoCo Scene | MuJoCo의 데이터(`MjData`)를 혼자 가지고 `mj_step`도 혼자 부릅니다.<br />joint 커맨드를 받아 제어 주기만큼 진행하고, 시각과 joint 상태를 알립니다.<br />요청을 받으면 사진을 찍어 보냅니다.<br />블록의 진짜 위치도 알립니다 | `시뮬레이터노드.py`(노드 이름도 `simulator`) | 설계만 있습니다 |
| `perception` | 인식 | 사진을 받아 물건 목록을 보냅니다.<br />받은 사진의 시각을 그대로 적습니다 | `센서노드.py`(받은 머리말을 그대로 복사해 보냅니다) | 설계만 있습니다 |
| `task` | 상태 머신 | 물건 목록을 받아 다음 손끝 목표를 액션으로 보냅니다.<br />에피소드의 시간 한도를 봅니다 | `판단노드.py`(판단 자리), `이동클라이언트.py`(액션 클라이언트) | 설계만 있습니다 |
| `arm` | 이동·그리퍼 | 액션 서버입니다.<br />손끝 목표를 받아 joint 커맨드를 매 주기 보내고, 남은 거리를 중간에 알리고, 끝나면 결과를 돌려줍니다 | `이동서버.py`(액션 서버, 목표 검사, 취소) | 설계만 있습니다 |
| `episode_judge` | 판정 | 블록의 실제 위치를 모읍니다. 에피소드가 끝나면 입력을 검증하고 `judge_episode()`를 부릅니다 | 없습니다. 진짜 값을 듣는 자리는 `센서노드.py`가 `true_position`을 듣는 것과 같습니다 | 설계만 있습니다 |
| `logger` | 로그 | 모든 노드의 로그와 판정 결과를 `logs/`의 파일로 씁니다 | `로그노드.py`(로그 수준), `녹화보기.py`(녹화에서 로그 읽기) | 설계만 있습니다 |

다음 행동을 고르는 노드는 `task`이고, 한 에피소드의 결과를 판정하는 노드는 `episode_judge`입니다.

### 토픽, 서비스, 액션

"번호"는 위 인터페이스 표의 줄입니다.

이름은 상대 이름으로 적었습니다(5장 20차시의 이름 규칙).

`/clock`, `/tf`, `/tf_static`, `/rosout`만 ROS 2가 정한 절대 이름입니다.

| 번호 | 이름 | 종류 | 타입 | 보내는 노드 → 받는 노드 | 수업 코드에 본보기가 있나 |
| --- | --- | --- | --- | --- | --- |
| ⑥ | `/clock` | 토픽 | `rosgraph_msgs/msg/Clock` | `simulator` → `use_sim_time`을 켠 모든 노드 | 있습니다. `b16_sim_time.py` |
| ⑥, ⑦ | `joint_states` | 토픽 | `sensor_msgs/msg/JointState` | `simulator` → `arm` | 있습니다.<br />6장 26차시의 `/joint_states`(`b12_rsp.sh`, `tf도구.py`).<br />시각을 찍어 한 스텝씩 맞추는 틀은 `시뮬레이터노드.py`의 `true_position` |
| ⑤ | `joint_command` | 토픽 | `sensor_msgs/msg/JointState` | `arm` → `simulator` | 틀만 있습니다.<br />`판단노드.py`의 `cmd_vel`(받은 시각을 그대로 적어 보냅니다).<br />joint 커맨드 토픽은 수업 코드에 없습니다 |
| ① | `capture` | 서비스 | `std_srvs/srv/Trigger` | 요청 `task` → `simulator`<br />응답 `simulator` → `task` | 틀만 있습니다.<br />`모터서버.py`와 `모터스위치.py`(`std_srvs/srv/SetBool`) |
| ① | `camera/top/image_raw`, `camera/top/depth`, `camera/top/camera_info` | 토픽 | `sensor_msgs/msg/Image` 둘, `sensor_msgs/msg/CameraInfo` | `simulator` → `perception` | 없습니다 |
| ① | `/tf_static`의 `world` → `camera_top` | tf2 정적 변환 | `tf2_msgs/msg/TFMessage`(안에 `geometry_msgs/msg/TransformStamped`) | `simulator` → `perception` | 있습니다.<br />6장 27차시의 `b16_static_camera.py` |
| ② | `objects` | 토픽 | `vision_msgs/msg/Detection3DArray` | `perception` → `task` | 틀만 있습니다.<br />`센서노드.py`. 이 타입은 수업 코드에 없습니다 |
| ③, ④ | `move_arm` | 액션 | `robo_cleaner_interfaces/action/MoveArm`(새로 만듭니다) | ③ `task` → `arm`<br />④ `arm` → `task` | 있습니다.<br />`인터페이스패키지.sh`의 `MoveTo.action`, `이동서버.py`, `이동클라이언트.py`, `b19_action.sh` |
| ⑧ | `/tf`의 `world` → `truth/<블록 이름>` | tf2 변환 | `tf2_msgs/msg/TFMessage`(안에 `geometry_msgs/msg/TransformStamped`) | `simulator` → `episode_judge` | 틀만 있습니다.<br />6장 27차시의 동적 변환과 `tf도구.py`의 `변환` |
| ⑧ | `episode_stop` | 토픽 | `std_msgs/msg/String`(JSON 한 줄) | `simulator` → `task` | D08 S-03의 정지 시각과 사유를 전하는 제안입니다 |
| ⑧ | `judge_episode` | 서비스 | `robo_cleaner_interfaces/srv/JudgeEpisode`(설계) | 요청 `task` → `episode_judge`<br />응답 `episode_judge` → `task` | 서비스 호출은 `모터스위치.py`, 서버는 `모터서버.py` 참고 |
| ⑨ | `episode_result` | 토픽 | `std_msgs/msg/String`(JSON 한 줄) | `episode_judge` → `logger` | 틀만 있습니다.<br />5장 20차시의 발행과 구독 |
| ⑨ | `/rosout` | 토픽 | `rcl_interfaces/msg/Log` | 모든 노드 → `logger`, 녹화기 | 있습니다.<br />`로그노드.py`, `b25_record.sh`, `녹화보기.py` |

타입을 고른 까닭과 다른 선택지입니다.

- **표준 타입을 먼저 썼습니다.** 작업 목표와 종료 판정에는 각각 `MoveArm`과 `JudgeEpisode`를 설계했습니다.
- **`judge_episode`.** 요청에 에피소드 번호, 종료 시각 `builtin_interfaces/Time end_stamp`, 집기 상태, 집게에 남은 물건 `string held_object`, 선택 기록과 중단 사유를 담습니다. 응답 `bool success`와 `string message`에는 요청 처리 여부와 사유를 담습니다. 한 에피소드의 성공 여부는 [⑧ 판정과 ⑨ 기록](#판정과-기록이-듣는-법)에서 구분합니다.
- **`joint_states`.** 관절 이름 여섯은 6장 28차시의 SO-101 표와 같습니다.<br />`position`은 rad, `velocity`는 rad/s, `effort`는 구동기의 토크(N·m)입니다. 코어는 `effort`에 MuJoCo의 `data.actuator_force`를 넣습니다.<br />머리말의 시각은 시뮬레이션 시각입니다.
- **`joint_command`.** 관절 이름, 목표 각도, 시각이 한 메시지에 들어 있어서 `joint_states`와 같은 타입을 골랐습니다.<br />`simulator`는 관절 이름 여섯 개가 한 번씩 있고 목표각도 여섯 개인지 확인해 이름 순서에 맞춰 적용합니다. 누락이나 중복이 있으면 오류를 기록하고 그 명령을 쓰지 않습니다.<br />궤적을 보내는 표준 타입은 `trajectory_msgs/msg/JointTrajectory`입니다. 수업 저장소의 `ros/Dockerfile.sys`는 "팔 제어 메시지"로 `control_msgs` 패키지를 깝니다. 그 안의 `control_msgs/msg/JointCommand`도 joint 커맨드에 맞는 꼴이지만 기본 이미지에는 없습니다. `MoveArm`을 만들 때 다시 봅니다.
- **`objects`.** 물건마다 추적 이름, 종류, 포즈, 크기가 필요합니다. 탐지한 물건이 없으면 빈 목록을 보냅니다. 물건을 찾았지만 이전 관측과의 대응이 모호하면 해당 물건의 [`Detection3D.id`](https://docs.ros.org/en/lyrical/p/vision_msgs/msg/Detection3D.html)를 빈 문자열로 보냅니다(잠정). `task`는 추적 이름이 비어 있으면 [전이표 15행 또는 20행](behavior.md#전이표)에 따라 정지합니다.<br />수업 저장소의 `ros/Dockerfile`(커밋 `df29467`)은 `vision_msgs`와 `cv_bridge`를 깝니다. 종류별 `geometry_msgs/msg/PoseArray`만 쓰면 같은 색 두 개의 이름과 크기를 보낼 수 없어 W07에서 `vision_msgs`를 먼저 확인합니다.
- **`capture`.** `Trigger` 응답에는 촬영 시각이 없습니다. ②의 시각이 요청 직전의 시뮬레이션 시각 이상이고 직전 촬영보다 뒤인지 확인합니다. 첫 촬영에는 이전 촬영과의 비교를 생략합니다. 처리 실패나 잘못된 시각을 받으면 즉시, 유효한 목록을 받지 못하면 상태 제한을 넘겼을 때 `task`가 [D08 S-04](risk.md)에 따라 정지합니다.
- **`move_arm`.** 수업의 `MoveTo` 액션은 목표가 x와 y뿐입니다. 같은 세 부분(목표, 결과, 중간 알림)에 칸을 더한 타입을 만듭니다.

| 부분 | 칸 | 타입 | 뜻 |
| --- | --- | --- | --- |
| 목표(goal) | `standby` | bool | 참이면 촬영 대기 자세로 복귀합니다. 거짓이면 아래 작업 목표를 사용합니다 |
| 목표 | `x`, `y`, `z` | float64 | `gripperframe`이 갈 곳. `world` 기준, m |
| 목표 | `yaw` | float64 | 턱이 벌어지는 방향, rad.<br />작업 목표에서는 손끝이 아래를 봅니다 |
| 목표 | `place_x`, `place_y`, `place_z`, `place_yaw` | float64 | 선택한 빈자리에 놓을 때의 손끝 위치(m)와 턱 방향(rad). `world` 기준, 잠정 |
| 목표 | `gripper` | float64 | 그리퍼 joint의 목표 각도, rad.<br />-0.1745부터 1.7453까지 |
| 목표 | `objects`, `target_id` | vision_msgs/Detection3DArray, string | ②의 물건 목록과 고른 물건의 추적 이름. 파랑 등 주변 물건과의 간섭을 확인합니다 |
| 결과(result) | `error` | float64 | 끝났을 때 목표까지 남은 거리, m |
| 결과 | `holding_known`, `holding` | bool 둘 | 첫 값이 참인 경우에만 둘째 값으로 쥠과 빈손을 구별합니다 |
| 결과 | `stop_reason` | string | 정상 도착은 빈 문자열입니다. 영역 이탈은 `out_of_bounds`, 운반 중 놓침은 `lost_grip`, 취소는 `canceled`로 구분합니다 |
| 중간 알림(feedback) | `remaining` | float64 | 지금 남은 거리, m |

`.action` 파일 안의 순서는 목표, 결과, 중간 알림입니다(5장 22차시). ④에서 액션이 성공해야 도착한 것으로 봅니다.

**이동 취소.** `task`는 목표가 수락되면 그 목표의 핸들(goal handle)을 보관합니다. 정지할 때는 이 핸들의 `cancel_goal_async()`를 호출합니다. ROS 2가 해당 Goal UUID로 `CancelGoal` 서비스에 취소를 요청합니다. UUID는 위 `MoveArm` 목표 메시지에 넣지 않습니다. 취소 요청과 실제 정지 결과를 따로 확인합니다. `arm`은 취소 시 경로 진행을 멈추고 현재 자세와 집게 상태를 유지합니다. `holding_known=false`이거나 결과를 받지 못하면 집기 상태는 불명입니다. 이때 `holding`의 기본값으로 빈손을 추정하지 않고 정지합니다.

운반 중에 물건을 놓친 순간 손끝이 영역 밖에 있으면 `arm`은 즉시 멈추고 ④에 `out_of_bounds`를 보냅니다. `task`는 [전이표](behavior.md#전이표)의 정지 조건을 먼저 적용합니다. `lost_grip`만 확인했고 중단 조건이 없을 때 재시도를 검토합니다.

`task`는 접근을 요청할 때 지금 갈 곳과 수납장에 놓을 자세를 함께 보냅니다. `arm`은 집기 전에 운반·놓기·후퇴 경로까지 확인합니다. 작업 목표가 영역 밖에 있거나 역기구학(Inverse Kinematics)의 답이 없거나 [두 방향의 경로](behavior.md#어느-변을-잡을까)가 모두 막히면 거절합니다. 수업의 `이동서버.py`가 5 m보다 먼 목표를 거절하는 자리입니다.

재촬영할 때는 빈손으로 `standby=true`를 보냅니다. `arm`은 Scene의 `standby` 키프레임에서 관절 목표 여섯 개만 읽어 집게가 위를 보는 자세로 이동합니다. 복귀를 포함한 모든 이동에서 매 제어 주기마다 손끝의 월드 좌표를 기록하고 [R-05](requirements.md)의 높이·반경·상판 경계를 검사합니다(T-06). `task`는 도착을 확인한 뒤 `capture`를 요청합니다. 에피소드 도중에 Scene 전체를 키프레임으로 초기화하면 옮겨 놓은 블록까지 원위치로 돌아갑니다.

SO-101은 집게를 제외한 팔 관절이 5개라서 손끝이 아래를 보는 자세에서는 위치와 yaw만 정할 수 있습니다. `wrist_roll`이 한 바퀴를 다 돌지 못하므로 `arm`은 ③의 턱 방향과 여기서 π rad 돌린 방향 중 가능한 쪽을 고릅니다.

### 시뮬레이션과 시간

- **시간을 진행하는 것은 `simulator` 노드 하나입니다.** MuJoCo의 데이터(`MjData`)는 이 노드만 가지고, `mj_step`도 이 노드만 부릅니다.<br />`arm`은 역기구학에 필요한 팔의 치수와 `standby` 관절 목표를 모델에서 읽습니다.
- **물리 스텝과 제어 주기.** `simulator`는 초기 상태와 이후 `mj_step`을 한 번 부를 때마다 ⑧을 보냅니다. 제어 주기 0.02초(잠정)에 물리 스텝 0.005초가 네 번 들어갑니다. 주기 끝에만 보내면 그 사이의 낙하를 놓칠 수 있습니다. 주기가 물리 스텝의 정수배가 아니면 코어가 오류를 냅니다.
- **시각은 스텝 수로 셉니다.** 물리 스텝 번호에 5,000,000ns를 곱한 정수로 시각을 맞춥니다. MuJoCo의 `data.time`은 실수를 더해 가는 값이라 두 노드의 시각이 같은지 비교할 때는 쓰지 않습니다.
- **록스텝(lockstep).** 5장 23차시의 `시뮬레이터노드.py`와 같은 약속입니다. `simulator`가 시각 t의 `joint_states`를 보내면 `arm`이 같은 시각의 `joint_command`를 보냅니다. 새 목표가 없으면 기존 목표를 유지합니다. `simulator`는 현재 시각에 맞는 명령 한 건만 적용해 한 제어 주기를 진행하고 `/clock`과 다음 `joint_states`를 보냅니다. 시각이 다른 명령은 버리고 경고를 남깁니다. 재전송을 받은 `arm`은 같은 관측으로 제어 상태를 두 번 갱신하지 않고, 그 시각의 명령을 다시 보냅니다.
- **재현 확인.** 명령이 오는 대로 진행하므로 벽시계보다 빠르거나 느릴 수 있습니다. 같은 시각의 명령을 쓰더라도 촬영 요청이나 액션이 처리된 스텝이 달라질 수 있습니다. 같은 커밋·초기 배치에서 촬영, 선택, 명령 시각과 결과를 대조합니다([C-01](tests.md)).
- **명령 단절(D08 S-03).** `시뮬레이터노드.py`의 `멈췄으면_다시_알리기`처럼, 진행이 없으면 벽시계로 0.5초마다 관절 상태와 `/clock`을 다시 보냅니다. 마지막 진행 시점(처음이면 에피소드 시작)부터 2초 동안 유효한 명령이 없으면 그 에피소드에서 더는 명령을 받지 않습니다. 재전송으로 시간을 초기화하지 않습니다. 두 시간은 잠정값입니다. `simulator`가 에피소드 번호·마지막 시뮬레이션 시각·사유를 `episode_stop`에 보내면 `task`는 다음 `/clock`을 기다리지 않고 `STOP`에서 `FINISH`로 갑니다. 중단 시 집기 상태를 확인할 수 없으면 불명으로 보냅니다.
- **시뮬레이션 시각.** 다른 노드는 `use_sim_time`을 켜고 `/clock`을 따릅니다(5장 22차시의 `b16_sim_time.py`). 시계가 멎으면 시뮬레이션 타이머도 멎습니다. [상태별 제한](behavior.md#상태별-시간)과 한 에피소드의 120초는 재시도와 재촬영을 포함한 시뮬레이션 경과 시간입니다. 정확히 120초에 확인을 마치면 시간 조건을 만족합니다. 그때 작업이 남았으면 현재 자세에서 정지하고 집게를 그대로 둡니다. 실제 종료 시각을 기록하고, 120초를 넘겼으면 시간 조건은 실패입니다.
- **액션 서버의 스레드.** `arm` 노드는 액션을 실행하는 동안에도 `joint_states`를 받아야 합니다.<br />수업의 `이동서버.py`는 `MultiThreadedExecutor`로 돌고, 5장 22차시는 콜백 그룹을 나누지 않으면 효과가 없다고 적습니다.
- **좌표계.** `robot_state_publisher`(6장 26차시)는 URDF가 있어야 합니다. Menagerie의 SO-101 폴더에는 MJCF만 있습니다.<br />1단계에서는 띄우지 않고, `world`와 `camera_top`과 `truth/<블록 이름>`만 tf2로 알립니다. 받침이 움직이는 2단계에서 다시 봅니다.

### 판정과 기록이 듣는 법

- **판정.** `simulator`는 블록 다섯 개의 진짜 위치를 tf2로 알립니다. 좌표계 이름은 `truth/block_red_0`처럼 `truth/`로 시작합니다.<br />`episode_judge`만 이 이름을 봅니다. `perception`과 `task`는 보지 않기로 합니다. 수업의 점 로봇에서 판단 노드가 `true_position`을 듣지 않는 것과 같은 약속입니다.
- **낙하(T-03).** `episode_judge`는 처음 위치를 저장하고 물리 스텝마다 블록 5개의 위치를 확인합니다. 책상 밖으로 떨어져 중심이 상판 높이 0.40 m 아래로 내려간 블록의 이름을 집합에 넣습니다. 다시 올려놓아도 이름을 유지하며 같은 블록은 한 번만 셉니다. 새 에피소드를 시작할 때 집합을 비웁니다.
- **판정 표본(T-01–T-04).** ⑧에서는 매 시각의 원본 변환을 모읍니다. 최신 위치만 읽거나 두 표본 사이를 보간하면 빠진 스텝을 알아낼 수 없습니다. 초기 상태부터 `end_stamp`까지 매 물리 스텝에 블록 다섯 개의 표본이 있는지 확인합니다. 한 에피소드를 끝낼 때까지 표본을 다 받지 못하면 판정 불가 사유를 남깁니다.
- **안착(T-01, T-02).** 한 시각의 중심이 수납장 안에 있어도 벽에 걸쳤거나 떨어지는 중일 수 있습니다. 종료 직전의 연속된 위치와 회전, 블록과 수납장의 치수로 안쪽에 놓여 멈췄는지 확인합니다. 걸쳤거나 움직이는 블록은 배치에서 뺍니다. 관측이 부족해 구별할 수 없으면 판정 불가로 남깁니다.
- **선택과 재시도(T-05, T-08).** `task`는 선택한 추적 이름과 색, 시도 순서와 실패 사유를 ⑨에 남깁니다. ⑧ 종료 요청에는 접근이 거절되거나 집기에 실패한 시도까지 **모든 선택**의 촬영 시각·추정 중심·추적 이름·추정 색을 담습니다. `episode_judge`는 해당 촬영 시각에 실제로 있던 다섯 블록의 중심과 각 선택을 대조합니다. 인식한 색으로 후보를 미리 거르지 않습니다. 허용 거리 안에 하나만 있으면 그 블록의 실제 이름으로 세고, 없거나 여럿이면 해당 선택은 판정 불가입니다. 선택 이력이 빠지거나 모호하면 T-08을 통과시킬 수 없습니다. 파랑을 빨강으로 잘못 알아보고 골랐다면 집기에 실패해 파랑이 움직이지 않았어도 T-08에 실패합니다. 처음·끝 3차원 변위 5mm 이하는 따로 확인합니다.
- **기록(T-07).** `episode_judge`는 에피소드 번호와 결과를 `episode_result`에 JSON 한 줄로 보냅니다. `logger`는 이를 `logs/results.csv`의 한 행으로 씁니다. 노드마다 `get_logger()`로 남긴 사건은 `/rosout`으로 모아 `logs/`에 JSON 한 줄씩 씁니다.

#### ⑧ 집게에 남은 블록을 어떻게 구분할까

빨간 블록 두 개를 발견한 순서가 바뀌어도 재시도는 같은 물건에 해야 합니다. ②의 추적 이름은 한 에피소드 안에서 유지합니다. 같은 색의 이전 관측과 현재 관측을 일대일로 연결할 수 없으면 [동작 설계](behavior.md)에 따라 정지합니다. 추적 이름 `red_1`이 [Scene](scene.md)의 `block_red_1`이라는 보장은 없습니다.

1. `task`는 집기를 시도할 때마다 선택에 쓴 **촬영 시각·색·추정 중심**을 추적 이름과 함께 저장합니다. 재시도하면 새 관측을 씁니다. 쥔 물건이 있으면 ⑧의 `JudgeEpisode` 요청에 이 세 값과 추적 이름(`held_object`)을 담습니다. 빈손으로 확인한 경우에만 빈 문자열을 씁니다. ④의 두 값 `holding_known`과 `holding`을 ⑧에도 두고, 쥔 상태나 물건 이름이 불명이면 `holding_known=false`로 보냅니다. 이때 이름 칸은 판정에 쓰지 않습니다.
2. `episode_judge`는 쥔 물건이 있으면 **그 사진을 찍은 시각**의 실제 중심과 추정 중심을 대조합니다. 앞의 선택 이력 대조와 같은 방법으로 다섯 블록에서 해당 Scene 이름을 구합니다. 실제로 쥔 물건이 선택한 대상과 일치하는지도 판정용 관측으로 확인해야 합니다. 허용 거리는 I-01·I-03에서 정합니다. D03의 인식 오차 5mm는 잠정 목표입니다. 후보가 없거나 여럿일 때, 실제로 쥔 물건을 특정할 수 없을 때, 집기 상태가 불명일 때, 표본이 빠졌을 때는 판정 불가로 기록합니다. 대응표는 제어 쪽에 보내지 않습니다.
3. `targets`와 `placed`의 키는 모두 Scene 이름입니다. 대상 네 개의 목적지를 `targets`에, 종료 시 안착한 수납장을 `placed`에 적습니다. 집게에 남은 대상은 `placed`에서 뺍니다. 낙하한 서로 다른 블록 수와 시작부터 종료까지의 경과 시간(s)을 구해, 필요한 값이 모두 있을 때만 기존 `judge_episode(targets, placed, dropped, elapsed_s)`를 부릅니다. 반환값은 R-01–R-03의 결과입니다. R-05의 안전 위반은 따로 기록합니다.
4. ⑧ 서비스의 `success`는 요청 처리 여부입니다. 실패한 에피소드도 판정을 마치면 처리에 성공한 것입니다. 판정 불가 사유까지 확정해 결과를 보낸 경우에도 `success=true`입니다. `success=false`는 처리하지 못한 요청에만 씁니다.
5. `task`가 `FINISH`에서 만든 종료 요청은 하나입니다. `success=false`이거나 벽시계 기준으로 응답 대기 시간을 넘기면 같은 에피소드 번호와 같은 내용으로 한 번만 다시 보냅니다(잠정). 다시 실패하면 에피소드 번호와 처리 오류를 ⑨에 남기고 끝냅니다. 로봇을 다시 움직이거나 성공·실패를 임의로 기록하지 않습니다.
6. `episode_judge`는 에피소드 번호별로 한 번에 한 요청만 처리합니다. 이미 완료한 번호로 같은 요청이 오면 저장한 결과를 ⑨로 다시 보내고 기존 처리 결과를 응답합니다. `logger`는 같은 에피소드의 결과를 다시 받아도 행을 추가하지 않습니다. ⑧의 처리 응답만으로 CSV 저장을 확인할 수 없으므로 [I-04와 T-07](tests.md)에서 실제 행을 대조합니다.

### 정하지 못한 것

- 최종 촬영 크기와 인코딩, `Detection3DArray`에 추적 이름과 색을 넣는 방법.
- ⑧에서 안착을 확인할 관측 시간과 이동·회전 허용 오차, 접촉 정보가 더 필요한지 여부.
- ⑧에서 선택한 물건과 실제로 집은 물건이 일치하는지 확인하는 방법, ⑧ 응답과 늦게 도착한 판정 표본을 각각 기다릴 시간과 `episode_stop` 알림 자체가 빠지는 경우의 처리 방법.
- 잡았는지 판별할 문턱값(threshold). 그리퍼 관절각과 구동기 토크를 함께 봅니다.
- joint 커맨드의 속도 한계(D08 S-02).
- 무작위 배치를 누가 하는지. 지금은 `simulator`가 씨앗을 받아 하는 것으로 잡았습니다.
- 여러 에피소드를 잇달아 돌리는 방법. 에피소드마다 launch를 다시 띄우는 것이 가장 단순합니다.
- 록스텝을 실제 시간에 맞출지.

## D08 안전 개념

[S-01–S-05의 감시와 중단 기준](risk.md)은 8일차에 분리했습니다. [4일차 안전 개념 v0.1](https://github.com/Kwangseok-Won/robo-cleaner/blob/0c6a30f74662e916e2e1a6865e8c7f9fb84ea61f/docs/architecture.md#d08-안전-개념)에서 정한 내용 중 S-04의 정지 위치와 S-05의 파랑 보호 방법은 개정판에서 바뀌었습니다. 초판은 S-01·S-02를 예시문 A에서, S-03을 예시문 B에서, S-04를 [교재 원고 21.1절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#211-요구사항과-설계)에서 가져왔습니다.

## 뒤 단계를 막지 않으려고 고른 것

- 물건 위치는 월드 좌표계 기준으로 주고받습니다.<br />바퀴를 달면 팔 받침이 움직이므로, 받침 기준 위치는 tf2로 바꿉니다(6장 27차시).
- 상태 머신은 작업 목표와 대기 자세 복귀를 요청하고, 팔 관절 각도 계산은 `arm`에 맡깁니다.<br />[교재 원고 21.8절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기)도 인지와 판단은 그대로 쓴다고 적습니다.
- 이동 바닥의 자리는 속도 명령 `cmd_vel`(`geometry_msgs/msg/TwistStamped`, v m/s, ω rad/s)로 남겨 두었습니다.<br />5장 23차시의 점 로봇이 쓰는 토픽이고, 예시문 B의 인터페이스 표와 같은 형식입니다.
- 바퀴를 달면 안전 개념에 예시문 C의 줄을 더합니다. 팔을 편 채 이동하지 않고, 이동 명령 전에 팔이 접혔는지 확인합니다.
- 실물 SO-101로 옮길 때는 `simulator` 자리에 서보 드라이버 노드를 끼우고 `use_sim_time`을 끕니다.<br />[교재 원고 21.8절](https://github.com/Kwangseok-Won/python-book/blob/main/manuscript-vol3/chapters/21-desk-tidy-robot.md#218-so-101로-옮기기)은 관절 각도의 영점과 방향을 보정으로 맞춰야 한다고 적습니다.
