# 용어 사전

[입문 과정 목차](README.md) · [실험실](lab.html)

단원에서 설명한 말을 한곳에 모았습니다. 모르는 말은 브라우저나 편집기의 찾기(`Ctrl+F`)로 찾으세요. 오른쪽 끝의 숫자를 누르면 그 말을 예와 함께 설명한 단원이 열립니다.

- [우리말로 찾기](#우리말로-찾기)
- [파일과 코드에 나오는 이름으로 찾기](#파일과-코드에-나오는-이름으로-찾기)
- [뜻이 두 가지인 말](#뜻이-두-가지인-말)
- [단위](#단위)
- [ROS 2 과정에서 배우는 말](#ros-2-과정에서-배우는-말)
- [RViz2 과정에서 배우는 말](#rviz2-과정에서-배우는-말)
- [Gazebo 과정에서 배우는 말](#gazebo-과정에서-배우는-말)
- [함께 쓰기 과정에서 배우는 말](#함께-쓰기-과정에서-배우는-말)

## 우리말로 찾기

### ㄱ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 가반하중(payload) | 로봇의 설명서에 적힌, 움직이면서 들어도 되는 무게(kg). 한 자세로 버티는 한계보다 작음 | [13](13-robot-arm.md) |
| 가속도 | 속도가 1초마다 바뀌는 양(m/s²). 서로 반대인 힘을 빼고 남은 힘을 질량으로 나눈 값 | [2](02-time-step.md), [8](08-force.md) |
| 가속도 센서(`accelerometer`) | 중력을 제외한 힘을 질량으로 나눈 값을 x, y, z 방향으로 가리키는 센서(m/s²). 가만히 놓여 있으면 위쪽이 9.81이고 떨어지는 동안에는 0 | [12](12-sensors.md) |
| 각속도 | 도는 속도(rad/s) | [7](07-state.md) |
| 감쇠(`damping`) | 관절의 움직임을 늦추는 정도. 빠를수록 세게 막음. 기본값은 0 | [5](05-joints.md), [8](08-force.md) |
| 겹침(penetration) | 닿은 두 물체가 조금 겹치는 일 | [9](09-contact.md) |
| 계산 오차 | 계산한 값과 정확한 값의 차이. 시간 간격이 짧을수록 작아짐 | [2](02-time-step.md) |
| 관성 | 지금의 속도를 그대로 이어 가는 성질. 질량이 클수록 큼 | [8](08-force.md) |
| 관절(`joint`) | 부모에 고정된 몸체가 움직일 수 있게 하는 것 | [5](05-joints.md) |
| 관절값(`qpos`) | 관절이 파일에 적은 자세에서 움직인 양. 회전 관절은 각도(rad), 직선 관절은 거리(m), 자유 관절은 월드 좌표와 방향 | [7](07-state.md) |
| 관절 속도(`qvel`) | 관절이 움직이는 속도 | [7](07-state.md) |
| 구동기, 액추에이터(`actuator`) | 관절을 움직이는 장치 | [8](08-force.md) |
| 기본값 | 적지 않아도 정해져 있는 값 | [1](01-first-scene.md) |
| 기어비(`gear`) | 구동기가 낸 토크나 힘에 곱해 관절로 보내는 수 | [10](10-torque.md) |
| 끝점 | 관절의 반대쪽에 있는 막대의 끝 | [6](06-angle.md) |

### ㄴ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 남는 오차 | 멈춘 뒤에도 없어지지 않는 오차. 버티는 토크를 비례 이득으로 나눈 값 | [11](11-goal.md) |
| 노이즈(noise) | 실제 센서가 가만히 있어도 값이 조금씩 흔들리는 일 | [12](12-sensors.md) |

### ㄷ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 데이터(`MjData`) | 스텝마다 바뀌는 값. 상태와, 마지막으로 계산한 파생값이 함께 들어 있음 | [2](02-time-step.md), [7](07-state.md) |
| 돌림힘 | 토크를 고등학교 물리에서 부르는 이름 | [10](10-torque.md) |
| 들 수 있는 무게 | 정한 자세에서 팔이 가만히 버틸 수 있는 가장 큰 무게. 일상에서처럼 kg으로 적음 | [13](13-robot-arm.md) |

### ㄹ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 라디안(rad) | 각도의 단위. 끝점이 지나간 길을 막대의 길이로 나눈 수. 180도는 3.1416rad | [6](06-angle.md) |
| 로컬 좌표 | 부모의 좌표계에서 잰 위치. 파일의 `pos`에 적는 값 | [4](04-bodies.md) |

### ㅁ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 마찰계수(`friction`) | 상자가 미끄러지지 않고 버틸 수 있는 가장 가파른 비탈. 옆으로 1m 갈 때 올라가는 높이(m)와 같은 수 | [9](09-contact.md) |
| 마찰력 | 닿은 두 면이 서로 미끄러지는 것을 막는 힘 | [9](09-contact.md) |
| 메시(`mesh`) | 작은 삼각형을 이어 붙여 만든 모양 | [13](13-robot-arm.md) |
| 모델(`MjModel`) | 파일에서 불러온 값. 시간이 흘러도 그대로임 | [2](02-time-step.md) |
| 모터(`motor`) | 정해 준 힘이나 토크로 관절을 미는 구동기 | [8](08-force.md), [10](10-torque.md) |
| 목표 | 보내려는 각도 | [11](11-goal.md) |
| 몸체(`body`) | 형상을 한 덩어리로 묶은 것. 다른 몸체를 담을 수 있음 | [1](01-first-scene.md), [4](04-bodies.md) |
| 무게 | 중력이 물체를 당기는 힘(N). 질량에 9.81을 곱한 값 | [8](08-force.md) |
| 밀도(`density`) | 1m³에 들어 있는 질량. 기본값은 물의 1000kg/m³ | [3](03-shapes.md) |

### ㅂ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 반길이(half size) | 가운데에서 겉면까지의 거리. 전체 길이의 절반 | [3](03-shapes.md) |
| 배열(array) | 여러 수를 한 묶음으로 담은 값 | [4](04-bodies.md) |
| 버티는 토크(`qfrc_bias`) | 멈춰 있는 관절을 그 자세에 두는 데 필요한 토크. 무게만 버틸 때 `qfrc_bias`와 같음 | [10](10-torque.md) |
| 부모, 자식 | 다른 몸체를 담은 몸체, 그 안에 든 몸체 | [4](04-bodies.md) |
| 부피 | 물체가 차지하는 공간의 크기(m³) | [3](03-shapes.md) |
| 뷰어 | Scene을 보여 주고 시간을 진행하는 창 | [1](01-first-scene.md) |
| 비례 이득(`kp`) | 오차 1rad마다 미는 토크 | [11](11-goal.md) |
| 비례 제어(P) | 오차에 비례해 미는 규칙 | [11](11-goal.md) |

### ㅅ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 사인(sin) | 0도일 때의 방향에서 벗어난 길이가 막대 길이의 몇 배인지. 늘어진 막대에서는 옆으로 간 길이. 30도에서 0.5 | [6](06-angle.md) |
| 상태(state) | 시간, 관절값, 관절 속도. 이것만 저장해 두면 그 순간의 위치와 속도를 되살릴 수 있음. 구동기에 넣은 `ctrl`은 따로 저장해야 함 | [7](07-state.md), [8](08-force.md) |
| 센서(`sensor`) | 관절의 각도나 가속도처럼 정한 값을 재는 장치 | [10](10-torque.md), [12](12-sensors.md) |
| 속도 | 1초에 움직이는 거리(m/s). 축의 반대쪽으로 가면 음수 | [2](02-time-step.md), [8](08-force.md) |
| 속력 | 속도의 크기. 방향을 나타내는 −가 붙지 않음 | [2](02-time-step.md) |
| 속성 | 태그 안에 `이름="값"`으로 적는 것 | [1](01-first-scene.md) |
| 손끝(end effector) | 집게처럼 물건을 다루는 팔의 끝 | [13](13-robot-arm.md) |
| 수직항력 | 닿은 면이 물체를 면에 수직인 쪽으로 미는 힘 | [9](09-contact.md) |
| 수평 거리 | 회전축에서 옆으로만 잰 거리. 회전축이 누워 있으면 무게에 곱한 값이 토크 | [10](10-torque.md) |
| 스텝(step) | 계산하려고 나눈 시간 한 조각 | [2](02-time-step.md) |
| 시간 간격(`timestep`) | 한 스텝의 길이. 적지 않으면 0.002초 | [2](02-time-step.md) |
| 시뮬레이션 | 현실의 움직임을 컴퓨터로 계산해 보는 일 | [1](01-first-scene.md) |
| 시뮬레이션 시간 | Scene 안에서 흐른 시간 | [2](02-time-step.md) |

### ㅇ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 오른손 법칙 | 엄지를 축에 맞추면 나머지 손가락이 감긴 방향이 + | [5](05-joints.md) |
| 오버슈트(overshoot) | 목표를 지나치는 일 | [11](11-goal.md) |
| 오차 | 목표에서 지금 각도를 뺀 값 | [11](11-goal.md) |
| 운동 범위(`range`) | 관절이 움직일 수 있는 처음과 끝. 회전 관절은 각도(`<compiler>`에 정한 단위, 적지 않으면 도), 직선 관절은 m | [5](05-joints.md), [6](06-angle.md) |
| 원점 | 위치를 재기 시작하는 점 | [4](04-bodies.md) |
| 월드(`worldbody`) | 움직이지 않는 기준. 물체를 모두 이 안에 넣음 | [1](01-first-scene.md) |
| 월드 좌표(`xpos`) | 월드 좌표계에서 잰 위치 | [4](04-bodies.md) |
| 위치(`pos`) | x, y, z 세 좌표(m). 몸체 안에서는 부모의 좌표계에서 잼 | [1](01-first-scene.md), [4](04-bodies.md) |
| 위치 서보(`position`) | 목표 각도를 넣으면 비례 제어와 제동 토크로 관절을 보내는 구동기 | [11](11-goal.md) |
| 입력 한계(`ctrlrange`) | 제어 입력의 가장 작은 값과 가장 큰 값. 벗어난 값은 오류 없이 잘림 | [10](10-torque.md) |

### ㅈ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 자유 관절(`freejoint`) | 모든 움직임을 허용하는 관절 | [5](05-joints.md) |
| 자유도 | 몸체가 부모에 대해 움직일 수 있는 방법의 수. 회전 관절은 1, 자유 관절은 6 | [5](05-joints.md) |
| 접촉(contact) | 두 물체가 닿는 일 | [9](09-contact.md) |
| 제동 토크(D) | 속도에 비례해 움직임을 막는 토크 | [11](11-goal.md) |
| 제어 입력(`ctrl`) | 구동기에 넣는 값. 모터에서는 힘(N)이나 토크(N·m), 위치 서보에서는 목표 각도(rad) | [8](08-force.md), [10](10-torque.md), [11](11-goal.md) |
| 좌표계(frame) | 원점과 x, y, z 방향. 몸체마다 하나씩 있음 | [4](04-bodies.md) |
| 중력 | 물체를 아래로 당기는 힘. 그 크기가 무게(N)이고, 파일의 `gravity`에는 이 힘이 만드는 가속도(m/s²)를 적음 | [1](01-first-scene.md), [2](02-time-step.md), [8](08-force.md) |
| 직선 관절(`slide`) | 축을 따라 오가는 것만 허용하는 관절 | [5](05-joints.md) |
| 진자 | 매달려 흔들리는 물체 | [10](10-torque.md) |
| 질량(`mass`) | 물체를 이루는 물질의 양(kg) | [3](03-shapes.md) |
| 질량 중심 | 무게가 모두 모여 있다고 보아도 토크가 같은 점 | [10](10-torque.md) |

### ㅊ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 초기화(reset) | 상태를 모두 처음 값으로 되돌리는 일 | [7](07-state.md) |
| 축(`axis`) | 직선 관절이 움직이는 방향, 회전 관절이 도는 중심선 | [5](05-joints.md) |
| 출력 한계(`forcerange`) | 모터가 낼 수 있는 토크의 가장 작은 값과 가장 큰 값 | [10](10-torque.md) |

### ㅋ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 캡슐(`capsule`) | 원기둥의 양 끝에 반구를 붙인 모양 | [3](03-shapes.md) |
| 코사인(cos) | 0도일 때의 방향으로 남은 길이가 막대 길이의 몇 배인지. 늘어진 막대에서는 아래로 남은 길이. 30도에서 0.866 | [6](06-angle.md) |
| 쿼터니언(`quat`) | 방향을 나타내는 네 수 | [4](04-bodies.md) |
| 클래스(`class`) | 여러 줄이 함께 쓸 기본값의 묶음에 붙인 이름 | [13](13-robot-arm.md) |
| 키프레임(`keyframe`) | 이름을 붙여 저장한 상태 | [7](07-state.md) |

### ㅌ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 태그 | `<geom .../>`처럼 꺾쇠로 묶어 적는 것. 첫 단어가 태그의 이름이고 무엇을 정하는지 나타냄 | [1](01-first-scene.md) |
| 토크(torque) | 힘이 물체를 회전축 둘레로 돌리려는 세기(N·m) | [10](10-torque.md) |

### ㅍ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 파생값 | 상태와 `ctrl`로부터 계산한 값. 다시 계산하기 전까지 그대로임 | [7](07-state.md), [8](08-force.md) |
| 평면(`plane`) | 끝없이 이어지는 평평한 면 | [3](03-shapes.md) |
| 포화(saturation) | 모터가 내는 토크가 한계에 걸린 상태 | [11](11-goal.md) |
| 표식(`site`) | 좌표를 읽거나 센서를 달려고 찍는 점. 질량이 없고 부딪히지 않음 | [4](04-bodies.md), [12](12-sensors.md) |
| 피드백(feedback) | 지금 상태를 보고 입력을 다시 정하는 일 | [11](11-goal.md) |

### ㅎ

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 형상(`geom`) | 물체의 모양과 크기 | [1](01-first-scene.md) |
| 회전 관절(`hinge`) | 축을 중심으로 도는 것만 허용하는 관절 | [5](05-joints.md) |
| 회전축 | 회전 관절의 축. 물체가 도는 중심선 | [10](10-torque.md) |
| 힘(force) | 밀거나 당기는 작용. 단위는 N(뉴턴) | [8](08-force.md) |

### A–Z

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| CSV | 값을 쉼표로 나눈 텍스트 파일 | [12](12-sensors.md) |
| MJCF | XML로 Scene을 적는 형식 | [1](01-first-scene.md) |
| Scene | 계산할 물체와 환경 전체 | [1](01-first-scene.md) |
| XML | 꺾쇠로 묶어 적는 표기법 | [1](01-first-scene.md) |

## 파일과 코드에 나오는 이름으로 찾기

태그와 속성은 Scene 파일에 적는 이름입니다. `data`의 값과 `model`의 값은 `data.joint("pivot").qpos`나 `model.nq`처럼 파이썬에서 읽는 이름입니다.

| 이름 | 종류 | 뜻 | 단원 |
| --- | --- | --- | --- |
| `accelerometer` | 태그 | 가속도 센서. `<sensor>` 안에 넣음 | [12](12-sensors.md) |
| `actuator` | 태그 | 구동기를 모아 넣는 곳 | [8](08-force.md) |
| `angle` | 속성 | 파일에 적는 각도의 단위. `<compiler>`에 적고 기본값은 도 | [6](06-angle.md) |
| `attach` | 태그 | 다른 파일의 몸체를 가져와 붙임 | [13](13-robot-arm.md) |
| `axis` | 속성 | 관절의 축 | [5](05-joints.md) |
| `body` | 태그 | 몸체 | [1](01-first-scene.md) |
| `box` | `type`의 값 | 상자 | [3](03-shapes.md) |
| `capsule` | `type`의 값 | 캡슐 | [3](03-shapes.md) |
| `childclass` | 속성 | 몸체 안에서 `class`가 없는 줄이 쓸 묶음 | [13](13-robot-arm.md) |
| `class` | 속성 | 기본값을 가져올 묶음의 이름 | [13](13-robot-arm.md) |
| `compiler` | 태그 | 파일을 불러오는 방법 | [6](06-angle.md) |
| `copy()` | 파이썬 | 배열에 지금 든 값을 복사하는 함수 | [12](12-sensors.md) |
| `ctrl` | `data`의 값 | 구동기에 넣는 제어 입력 | [8](08-force.md) |
| `ctrlrange` | 속성 | 제어 입력의 가장 작은 값과 가장 큰 값 | [10](10-torque.md) |
| `cylinder` | `type`의 값 | 원기둥 | [3](03-shapes.md) |
| `damping` | 속성 | 관절의 감쇠 | [5](05-joints.md) |
| `data.time` | `data`의 값 | 시뮬레이션 시간(초) | [2](02-time-step.md) |
| `default` | 태그 | 여러 줄이 함께 쓸 기본값 | [13](13-robot-arm.md) |
| `density` | 속성 | 밀도(kg/m³) | [3](03-shapes.md) |
| `euler` | 속성 | 몸체를 돌리는 세 각도 | [4](04-bodies.md) |
| `force` | `data`의 값 | 구동기가 실제로 낸 토크나 힘 | [11](11-goal.md) |
| `forcerange` | 속성 | 구동기가 낼 수 있는 토크나 힘의 가장 작은 값과 가장 큰 값 | [10](10-torque.md) |
| `frame` | 태그 | 안에 든 것을 통째로 옮김 | [13](13-robot-arm.md) |
| `freejoint` | 태그 | 자유 관절 | [1](01-first-scene.md) |
| `friction` | 속성 | 마찰계수. 따로 정하지 않으면 닿은 두 물체의 값 가운데 큰 쪽을 쓰고 기본값은 1 | [9](09-contact.md) |
| `fromto` | 속성 | 캡슐이나 원기둥이 잇는 두 점 | [3](03-shapes.md) |
| `gear` | 속성 | 기어비 | [10](10-torque.md) |
| `geom` | 태그 | 형상 | [1](01-first-scene.md) |
| `gravity` | 속성 | x, y, z 방향의 중력 가속도(m/s²). `<option>`에 적고 기본값은 `0 0 -9.81` | [11](11-goal.md) |
| `group` | 속성 | 뷰어에서 한꺼번에 켜고 끄는 번호 | [13](13-robot-arm.md) |
| `hinge` | `type`의 값 | 회전 관절 | [5](05-joints.md) |
| `import` | 파이썬 | MuJoCo나 `math` 같은 모음을 프로그램에서 쓰게 함 | [2](02-time-step.md) |
| `include` | 태그 | 다른 파일의 내용을 그 자리에 넣음 | [13](13-robot-arm.md) |
| `inertial` | 태그 | 몸체의 질량을 직접 적음. 있으면 형상의 질량은 세지 않음 | [13](13-robot-arm.md) |
| `joint` | 태그 | 관절. `<motor>`에서는 밀 관절의 이름을 적는 속성 | [5](05-joints.md), [8](08-force.md) |
| `jointpos` | 태그 | 관절의 `qpos`를 재는 센서. `<sensor>` 안에 넣음 | [10](10-torque.md) |
| `key`, `keyframe` | 태그 | 저장한 상태 하나, 저장한 상태를 모아 적는 곳 | [7](07-state.md) |
| `kp` | 속성 | 비례 이득(N·m/rad) | [11](11-goal.md) |
| `kv` | 속성 | 제동 토크를 정하려고 속도에 곱하는 수 | [11](11-goal.md) |
| `mass` | 속성 | 질량(kg) | [3](03-shapes.md) |
| `material` | 속성 | 형상에 입히는 무늬 | [3](03-shapes.md) |
| `math.degrees`, `math.radians` | 파이썬 | 라디안을 도로, 도를 라디안으로 바꾸는 함수 | [6](06-angle.md) |
| `math.hypot` | 파이썬 | 옆으로 간 거리와 위아래로 간 거리에서 비스듬한 거리를 구하는 함수 | [9](09-contact.md) |
| `math.sin`, `math.cos` | 파이썬 | 라디안으로 적은 각도의 사인과 코사인 | [6](06-angle.md) |
| `mesh` | 태그, 속성, `type`의 값 | 메시 파일을 불러옴, 쓸 메시의 이름, 메시 모양 | [13](13-robot-arm.md) |
| `mj_forward` | 함수 | 시간을 진행하지 않고 파생값을 지금 상태에 맞춤 | [7](07-state.md) |
| `mj_resetData` | 함수 | 상태를 처음 값으로 되돌림 | [7](07-state.md) |
| `mj_resetDataKeyframe` | 함수 | 키프레임에 적은 상태를 불러옴 | [7](07-state.md) |
| `mj_step` | 함수 | 시간을 한 스텝 진행함 | [2](02-time-step.md) |
| `MjData` | 파이썬 | 데이터 | [2](02-time-step.md) |
| `MjModel` | 파이썬 | 모델 | [2](02-time-step.md) |
| `model` | 태그 | 다른 파일에 이름을 붙임 | [13](13-robot-arm.md) |
| `motor` | 태그 | 모터 | [8](08-force.md) |
| `nq`, `nv` | `model`의 값 | `qpos`와 `qvel`에 든 숫자의 개수 | [7](07-state.md) |
| `nstep` | 파이썬 | `mj_step`이 한 번에 진행할 스텝의 수 | [2](02-time-step.md) |
| `open` | 파이썬 | 파일을 여는 함수. `"w"`를 적으면 새로 씀 | [12](12-sensors.md) |
| `option` | 태그 | 시간 간격과 중력처럼 계산에 쓸 값 | [2](02-time-step.md) |
| `plane` | `type`의 값 | 평면 | [3](03-shapes.md) |
| `pos` | 속성 | 위치 | [1](01-first-scene.md) |
| `position` | 태그 | 위치 서보 | [11](11-goal.md) |
| `print` | 파이썬 | 화면에 한 줄을 출력하는 함수. `file=`을 적으면 화면 대신 그 파일에 적음 | [12](12-sensors.md) |
| `qfrc_applied` | `data`의 값 | 구동기가 아닌 다른 것이 관절에 주는 토크나 힘 | [13](13-robot-arm.md) |
| `qfrc_bias` | `data`의 값 | 멈춰 있는 관절이 무게를 버티는 데 필요한 토크 | [10](10-torque.md) |
| `qfrc_constraint` | `data`의 값 | 바닥이나 운동 범위의 끝처럼 움직임을 막는 것이 주는 힘 | [9](09-contact.md) |
| `qpos` | `data`의 값 | 관절값 | [6](06-angle.md), [7](07-state.md) |
| `quat` | 속성 | 방향을 나타내는 네 수 | [4](04-bodies.md) |
| `qvel` | `data`의 값 | 관절 속도 | [7](07-state.md) |
| `range` | 속성 | 관절의 운동 범위 | [5](05-joints.md) |
| `rgba` | 속성 | 빨강, 초록, 파랑의 세기와 불투명한 정도(0–1) | [3](03-shapes.md) |
| `round` | 파이썬 | 정한 자리까지 반올림하는 함수 | [4](04-bodies.md) |
| `sensor` | 태그 | 센서를 모아 넣는 곳 | [10](10-torque.md) |
| `site` | 태그 | 표식 | [4](04-bodies.md) |
| `size` | 속성 | 형상의 크기. 상자에서는 반길이 | [1](01-first-scene.md), [3](03-shapes.md) |
| `slide` | `type`의 값 | 직선 관절 | [5](05-joints.md) |
| `solref` | 속성 | 바닥이 물체를 밀어내는 방법. 둘째 수가 1이면 튀지 않고, 0.5보다 작게 줄일수록 높이 튐 | [9](09-contact.md) |
| `sphere` | `type`의 값 | 구 | [3](03-shapes.md) |
| `timestep` | 속성 | 한 스텝의 길이(초) | [2](02-time-step.md) |
| `type` | 속성 | 형상의 모양이나 관절의 종류. 적지 않으면 형상은 구, 관절은 회전 관절 | [3](03-shapes.md), [5](05-joints.md) |
| `with` | 파이썬 | 들여 쓴 줄이 끝나면 연 파일을 닫음 | [12](12-sensors.md) |
| `worldbody` | 태그 | 월드 | [1](01-first-scene.md) |
| `xpos` | `data`의 값 | 월드 좌표 | [2](02-time-step.md), [4](04-bodies.md) |
| `zaxis` | 속성 | 형상이나 몸체의 z 방향이 가리킬 쪽 | [9](09-contact.md) |

## 뜻이 두 가지인 말

| 말 | 한 가지 뜻 | 다른 뜻 |
| --- | --- | --- |
| **Topic** | RViz2의 **Status** 바로 아래에서는 지금까지 받은 메시지의 수 | 그보다 아래에서는 표시 항목이 듣는 토픽의 이름 |
| 각도의 단위 | 파일의 `euler`와 관절의 `range`는 `<compiler>`의 `angle`을 따르고, 적지 않으면 도 | `qpos`, `ctrl`, 센서값, 파이썬의 함수는 언제나 라디안. 파일에 적는 키프레임의 값과 `ctrlrange`도 라디안 |
| 매개변수 | 노드가 내놓은 설정. 대부분 실행 중에 다른 터미널에서 바꿀 수 있음 | 파이썬에서 함수의 괄호 안에 적는 이름 |
| 명령 | 터미널에 입력하는 줄 | 시뮬레이터에 토크를 부탁하는 메시지 |
| 모델 | `MjModel`. 파일에서 불러온 값 전체 | 로봇이나 물체 하나. '로봇팔 모델'과 [Gazebo](../00-gazebo/01-first-world.md)에서 쓰는 뜻. 함께 쓰기 과정에서는 앞의 것을 MuJoCo 모델이라고 적음 |
| 모터 | `motor` 태그. 정해 준 힘이나 토크를 내는 구동기 | 로봇에 달린 부품. `position` 태그로 적을 때도 많음. Gazebo 과정에서는 토크로 관절을 미는 플러그인 |
| 목표 | 제어기가 막대를 보내려는 각도 | 액션으로 맡기는 일 |
| 무게 | 중력이 물체를 당기는 힘. 단위는 N | 일상에서는 질량. 13단원의 '들 수 있는 무게'처럼 kg으로 적음 |
| 속도 | `qvel`. 물체가 움직이는 속도 | 재생 속도. 뷰어에서 시간이 얼마나 빨리 흐르는지를 나타내며, 바꿔도 계산 결과는 같음 |
| 오차 | 계산 오차. 정확한 값과의 차이 | 목표와 지금 각도의 차이 |
| 월드 | 움직이지 않는 기준. MJCF의 `<worldbody>`, SDF의 `<parent>world</parent>` | [Gazebo](../00-gazebo/01-first-world.md)에서는 Scene에 해당하는 전체, [2장](../02-warp/README.md)에서는 시뮬레이션 하나 |
| 위치 | `pos`는 부모의 좌표계에서, `xpos`는 월드 좌표계에서 잰 자리 | `qpos`는 관절이 움직인 양, `position`은 목표 각도로 보내는 구동기 |
| 제어기 | 상태를 보고 명령을 정하는 노드. 터미널 하나를 차지함 | [Gazebo](../00-gazebo/07-goal.md)에서는 서버 안에서 일하는 플러그인일 수도 있음 |
| 카메라 | `<camera>`. Scene에 놓고 사진을 찍는 것 | RViz2의 표시 항목 **Camera**는 사진 위에 그림을 겹쳐 그림. 다른 글에서는 창의 시점을 카메라라고 부르기도 함 |
| 패키지 | ROS 2의 프로그램과 메시지 형식을 묶은 것. `ros2 run` 뒤의 첫 이름 | apt나 uv로 설치하는 것 |
| 프레임 | 좌표계(frame) | 키프레임은 저장한 상태. 영상에서는 그림 한 장 |
| 피드백 | 지금 상태를 보고 입력을 다시 정하는 일 | 액션의 중간 알림(feedback) |
| `data` | MuJoCo의 데이터(`MjData`) | ROS 2의 `Float64`와 Gazebo의 `Double` 메시지에서 값이 든 필드. `gz service`의 `data: true`는 부탁을 받아들였다는 답 |
| `size` | MJCF에서는 상자의 반길이 | SDF와 URDF에서는 상자의 전체 길이 |

## 단위

| 기호 | 뜻 | 단원 |
| --- | --- | --- |
| m, cm, mm | 길이. 1m는 100cm이고 1000mm | [1](01-first-scene.md) |
| kg | 질량 | [3](03-shapes.md) |
| s | 초 | [2](02-time-step.md) |
| m/s | 속도. 1초에 움직이는 거리 | [2](02-time-step.md) |
| m/s² | 가속도. 1초마다 속도가 바뀌는 양. 출력에서는 `m/s2` | [2](02-time-step.md) |
| kg/m³ | 밀도. 1m³의 질량 | [3](03-shapes.md) |
| °, deg | 각도(도). 한 바퀴는 360도 | [4](04-bodies.md) |
| rad | 각도(라디안). 한 바퀴는 6.2832rad | [6](06-angle.md) |
| rad/s | 각속도. 1초에 도는 각도 | [7](07-state.md) |
| N | 힘. 100g짜리 귤의 무게가 1N쯤 | [8](08-force.md) |
| N·m | 토크. 출력에서는 `N m` | [10](10-torque.md) |

## ROS 2 과정에서 배우는 말

[ROS 2 처음부터](../00-ros2/README.md)의 단원에서 설명한 말입니다. 마지막 칸의 숫자는 그 과정의 단원입니다.

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 결과(result) | 액션으로 맡긴 일이 끝났을 때 한 번 오는 답 | [5](../00-ros2/05-service-action.md) |
| 구독(subscribe) | 토픽을 듣는 일 | [1](../00-ros2/01-topic.md) |
| 노드(node) | ROS 2에서 이름을 가지고 말하거나 듣는 참가자. 프로그램을 실행하면 생김 | [2](../00-ros2/02-node.md) |
| 대기열(queue) | 메시지가 차례를 기다리는 곳. 길이는 기다릴 수 있는 메시지의 수 | [2](../00-ros2/02-node.md), [4](../00-ros2/04-controller-node.md) |
| 도메인 번호(`ROS_DOMAIN_ID`) | 서로를 찾아야 하는 프로그램끼리 똑같이 맞추는 번호 | [1](../00-ros2/01-topic.md) |
| 링크(link) | 로봇의 부품 하나. MuJoCo의 몸체에 해당함 | [6](../00-ros2/06-frames.md) |
| 매개변수(parameter) | 노드가 이름을 붙여 내놓은 설정. 대부분 실행 중에도 바꿀 수 있음 | [4](../00-ros2/04-controller-node.md) |
| 메시지(message) | 토픽으로 한 번에 보내는 것 | [1](../00-ros2/01-topic.md) |
| 메시지 형식(type) | 메시지에 무엇이 들어가는지 정한 것 | [1](../00-ros2/01-topic.md) |
| 명령(`/joint_command`) | 시뮬레이터에 토크를 부탁하는 메시지 | [3](../00-ros2/03-simulator-node.md) |
| 목표(goal) | 액션으로 맡기는 일 | [5](../00-ros2/05-service-action.md) |
| 발행(publish) | 토픽으로 말하는 일 | [1](../00-ros2/01-topic.md) |
| 배포판 | 여러 프로그램을 한데 묶어 이름을 붙인 ROS 2 한 벌 | [1](../00-ros2/01-topic.md) |
| 서비스(service) | 한 번 묻고 답을 한 번 듣는 방법 | [5](../00-ros2/05-service-action.md) |
| 시간 제한(time limit) | 명령을 기다리는 시간의 한계 | [4](../00-ros2/04-controller-node.md) |
| 시뮬레이터(simulator) | 막대의 데이터를 혼자 가지고 시간을 진행하는 프로그램 | [3](../00-ros2/03-simulator-node.md) |
| 액션(action) | 시간이 걸리는 일을 맡기고 중간 알림과 결과를 듣는 방법 | [5](../00-ros2/05-service-action.md) |
| 요청(request) | 서비스에 보내는 물음 | [5](../00-ros2/05-service-action.md) |
| 응답(response) | 서비스에서 돌아오는 답 | [5](../00-ros2/05-service-action.md) |
| 이미지(image) | Docker가 컨테이너를 켤 때 쓰는 파일 묶음 | [준비](../00-ros2/README.md#준비) |
| 제어기(controller) | 상태를 보고 명령을 정하는 쪽 | [4](../00-ros2/04-controller-node.md) |
| 주기 | 되풀이하는 간격. 0.02초이면 50Hz | [3](../00-ros2/03-simulator-node.md) |
| 중간 알림(feedback) | 액션으로 맡긴 일이 끝날 때까지 되풀이해 오는 소식 | [5](../00-ros2/05-service-action.md) |
| 지연(delay) | 받은 값이 얼마나 오래됐는지 나타내는 시간 | [4](../00-ros2/04-controller-node.md) |
| 취소(cancel) | 액션으로 맡긴 일을 도중에 그만두게 하기 | [5](../00-ros2/05-service-action.md) |
| 컨테이너(container) | Docker가 이미지로 켜 둔 Ubuntu. 첫 터미널을 닫으면 사라짐 | [준비](../00-ros2/README.md#준비) |
| 콜백(callback) | 맡겨 두면 메시지가 왔을 때 불리는 함수 | [2](../00-ros2/02-node.md) |
| 클래스(class) | 파이썬에서 함께 쓰는 값과 함수를 묶어 이름을 붙인 것 | [7](../00-ros2/07-rviz-launch.md) |
| 타이머(timer) | 정해 둔 시간마다 함수를 불러 주는 것 | [3](../00-ros2/03-simulator-node.md) |
| 토픽(topic) | 말하는 쪽과 듣는 쪽이 함께 쓰는 이름 | [1](../00-ros2/01-topic.md) |
| 패키지(package) | ROS 2의 프로그램과 메시지 형식을 묶어 이름을 붙인 것 | [6](../00-ros2/06-frames.md) |
| 프레임(frame) | 이름을 붙인 좌표계. 링크마다 하나씩 있고 링크와 함께 움직임 | [6](../00-ros2/06-frames.md) |
| 필드(field) | 메시지 안의 이름 붙은 칸 | [2](../00-ros2/02-node.md) |
| 환경 변수 | 터미널에 적어 두고 그 터미널에서 실행한 프로그램이 읽는 값 | [1](../00-ros2/01-topic.md) |
| Hz(헤르츠) | 1초에 되풀이하는 횟수 | [3](../00-ros2/03-simulator-node.md) |
| launch 파일 | 함께 실행할 프로그램과 설정을 적어 둔 파일 | [7](../00-ros2/07-rviz-launch.md) |
| QoS | 메시지를 어떻게 전할지 정하는 설정 | [7](../00-ros2/07-rviz-launch.md) |
| ROS 2 | 따로 실행한 프로그램들이 값을 주고받게 해 주는 프로그램 모음 | [1](../00-ros2/01-topic.md) |
| RViz2 | ROS 2의 메시지를 창에 그림으로 보여 주는 프로그램 | [7](../00-ros2/07-rviz-launch.md) |
| SDF | 시뮬레이터 Gazebo의 파일 형식 | [7](../00-ros2/07-rviz-launch.md) |
| TF(transform) | 한 프레임에서 잰 다른 프레임의 위치와 방향 | [6](../00-ros2/06-frames.md) |
| URDF | 로봇의 링크와 관절을 XML로 적는 ROS 2의 형식 | [6](../00-ros2/06-frames.md) |
| YAML | `이름: 값`과 들여쓰기로 적는 표기법 | [7](../00-ros2/07-rviz-launch.md) |

| 이름 | 종류 | 뜻 | 단원 |
| --- | --- | --- | --- |
| `/clock` | 토픽 | 시뮬레이터의 시계를 알림 | [6](../00-ros2/06-frames.md) |
| `/joint_command` | 토픽 | 시뮬레이터에 토크를 부탁함 | [3](../00-ros2/03-simulator-node.md) |
| `/joint_states` | 토픽 | 시뮬레이터가 막대의 상태를 알림 | [3](../00-ros2/03-simulator-node.md) |
| `/robot_description` | 토픽 | 로봇의 모양을 적은 URDF를 알림. 늦게 들어도 마지막 메시지를 받음 | [7](../00-ros2/07-rviz-launch.md) |
| `/tf`, `/tf_static` | 토픽 | 바뀌는 TF와 바뀌지 않는 TF를 알림 | [6](../00-ros2/06-frames.md) |
| `-p` | 명령 뒤에 적는 것 | 매개변수의 값을 정하고 시작함. `--ros-args` 뒤에 적음 | [4](../00-ros2/04-controller-node.md) |
| `-r __node:=` | 명령 뒤에 적는 것 | 노드의 이름을 바꿔 실행함. `--ros-args` 뒤에 적음 | [2](../00-ros2/02-node.md) |
| `diff` | 터미널 명령 | 두 파일에서 다른 줄만 보여 줌 | [4](../00-ros2/04-controller-node.md) |
| `from ... import ...` | 파이썬 | 모음에 든 것 가운데 하나만 꺼내 씀 | [2](../00-ros2/02-node.md) |
| `header.stamp` | 메시지의 필드 | 그 상태가 언제의 것인지 나타내는 시각 | [3](../00-ros2/03-simulator-node.md) |
| `JointState` | 메시지 형식 | 관절의 이름, 각도, 각속도, 토크를 담음 | [3](../00-ros2/03-simulator-node.md) |
| `pkill -INT -f` | 터미널 명령 | 실행 중인 프로그램을 찾아 `Ctrl+C`처럼 끝냄 | [7](../00-ros2/07-rviz-launch.md) |
| `rclpy` | 파이썬 | ROS 2를 쓰게 해 주는 함수 모음 | [2](../00-ros2/02-node.md) |
| `return` | 파이썬 | 함수를 끝내면서 값을 돌려줌 | [5](../00-ros2/05-service-action.md) |
| `robot_state_publisher` | 노드 | 각도와 URDF로 부모와 자식 사이의 TF를 계산해 알림 | [6](../00-ros2/06-frames.md) |
| `source` | 터미널 명령 | 파일에 적힌 명령을 지금 이 터미널에서 실행함 | [1](../00-ros2/01-topic.md) |
| `spin` | 파이썬 | 기다리면서 콜백을 불러 주는 함수 | [2](../00-ros2/02-node.md) |
| `tf2_echo` | 프로그램 | 두 프레임 사이의 TF를 1초마다 적음 | [6](../00-ros2/06-frames.md) |
| `try`, `except KeyboardInterrupt` | 파이썬 | 실행하다가 `Ctrl+C`를 누르면 건너갈 곳을 정함 | [2](../00-ros2/02-node.md) |
| `use_sim_time` | 매개변수 | 시뮬레이터의 시계로 지금 시각을 읽게 함 | [6](../00-ros2/06-frames.md) |

## RViz2 과정에서 배우는 말

[RViz2 처음부터](../00-rviz/README.md)의 단원에서 설명한 말입니다. 마지막 칸의 숫자는 그 과정의 단원입니다.

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 격자(Grid) | 크기가 같은 칸을 늘어놓은 그림. 따로 옮기지 않으면 높이 0에 있음. 아무것도 막지 않음 | [1](../00-rviz/01-first-ball.md) |
| 기준 프레임(Fixed Frame) | 화면에 붙박아 두고 모든 자리를 재는 프레임. 창에서 고름 | [3](../00-rviz/03-fixed-frame.md) |
| 깊이(depth) | 카메라가 보는 방향으로 잰 거리(m) | [10](../00-rviz/10-points.md) |
| 도형(Marker) | 모양, 크기, 색, 자리를 메시지에 적어 RViz2에 그리게 하는 것 | [2](../00-rviz/02-not-visible.md) |
| 도형의 이름(`ns`) | 도형마다 붙이는 이름. 이름과 번호(`id`)가 모두 같은 도형이 오면 새것이 옛것을 대신함 | [5](../00-rviz/05-torque-arrow.md) |
| 목표 막대 | 목표 각도에 그린 흐린 막대. 시뮬레이터에는 없음 | [7](../00-rviz/07-goal-bar.md) |
| 불투명한 정도(`a`) | 1이면 뒤가 비치지 않고 0이면 보이지 않음. 적지 않으면 0 | [2](../00-rviz/02-not-visible.md) |
| 사진(**Image**) | 픽셀마다 적은 수를 담은 메시지. 창에서는 이 메시지를 보여 주는 표시 항목 | [8](../00-rviz/08-picture.md) |
| 설정 저장(**Save Config**) | 창의 표시 항목과 시점을 설정 파일에 적기. 들은 메시지는 적지 않음 | [4](../00-rviz/04-robot-model.md) |
| 시선 | 카메라가 픽셀 하나로 보는 방향 | [10](../00-rviz/10-points.md) |
| 시점(view) | 그림을 보는 위치와 방향 | [1](../00-rviz/01-first-ball.md) |
| 안 보일 때 보는 순서 | 그림이 나오지 않는 까닭을 찾는 네 단계. 줄, 수, 메시지, 길 | [2](../00-rviz/02-not-visible.md) |
| 자리를 모르는 부품 | 흰색으로 그려지는 부품. 자리를 들은 적이 없으면 기준 프레임의 원점에, 들은 적이 있으면 마지막 자리에 있음 | [4](../00-rviz/04-robot-model.md) |
| 지나간 길 | 끝점이 있던 자리를 차례로 이은 선 | [5](../00-rviz/05-torque-arrow.md) |
| 초점 거리(focal length) | 1m 앞의 1m가 사진에서 차지하는 픽셀 수 | [9](../00-rviz/09-camera-place.md) |
| 카메라의 프레임(optical frame) | 사진에 적는 프레임. x는 사진의 오른쪽, y는 아래쪽, z는 보는 쪽 | [9](../00-rviz/09-camera-place.md) |
| 카메라 정보(`camera_info`) | 사진의 크기, 초점 거리, 가운데를 알리는 메시지 | [9](../00-rviz/09-camera-place.md) |
| 클릭한 점(`/clicked_point`) | 창에서 클릭한 자리. RViz2가 이 토픽으로 알림 | [6](../00-rviz/06-click.md) |
| 표시 항목(display) | 창에 그릴 것 하나. 무엇을 듣고 어떻게 그릴지 정함 | [1](../00-rviz/01-first-ball.md) |
| 픽셀(pixel) | 사진을 이루는 칸 하나. 빨강, 초록, 파랑의 세기를 수 세 개로 적음 | [8](../00-rviz/08-picture.md) |
| Point Cloud | 픽셀마다 깊이를 재서 얻은 점의 묶음 | [10](../00-rviz/10-points.md) |

| 이름 | 종류 | 뜻 | 단원 |
| --- | --- | --- | --- |
| `--field` | `ros2 topic echo` 뒤에 적는 것 | 메시지에서 필드 하나만 보여 줌 | [2](../00-rviz/02-not-visible.md) |
| `--no-arr` | `ros2 topic echo` 뒤에 적는 것 | 배열의 내용 대신 길이만 보여 줌 | [8](../00-rviz/08-picture.md) |
| `--roll` | `static_transform_publisher` 뒤에 적는 것 | x축을 중심으로 돌린 각도(rad) | [9](../00-rviz/09-camera-place.md) |
| `<camera>`, `<include>` | 태그 | 사진을 찍을 자리와 방향을 Scene에 적음, 다른 파일의 내용을 그 자리에 넣음 | [8](../00-rviz/08-picture.md) |
| `<visual>` | 태그 | URDF에서 부품을 그릴 모양을 적는 곳 | [4](../00-rviz/04-robot-model.md) |
| `append`, `len`, `pop(0)` | 파이썬 | 목록의 끝에 더하기, 든 것의 수 세기, 맨 앞의 것 빼기 | [5](../00-rviz/05-torque-arrow.md) |
| `ARROW`, `LINE_STRIP` | `type`의 값 | 화살표, 점들을 차례로 잇는 선 | [5](../00-rviz/05-torque-arrow.md) |
| **Camera** | 표시 항목 | 사진 위에, 알려 준 자리에서 보일 모습을 겹쳐 그림 | [9](../00-rviz/09-camera-place.md) |
| **CameraInfo** | 표시 항목 | 카메라가 보는 곳을 피라미드로 그림 | [9](../00-rviz/09-camera-place.md) |
| **Displays** | 창의 칸 | 창에 그릴 것의 목록 | [1](../00-rviz/01-first-ball.md) |
| `enable_depth_rendering` | 함수 | 사진의 색 대신 깊이를 재게 함 | [10](../00-rviz/10-points.md) |
| `fovy` | 속성 | 카메라가 위에서 아래까지 보는 각도(도) | [9](../00-rviz/09-camera-place.md) |
| `frame_id` | 메시지의 필드 | 메시지에 적은 자리를 어느 프레임에서 잴지 정하는 이름 | [1](../00-rviz/01-first-ball.md), [3](../00-rviz/03-fixed-frame.md) |
| `frame_locked` | 메시지의 필드 | 도형을 프레임에 묶어 계속 따라가게 함 | [3](../00-rviz/03-fixed-frame.md) |
| `frame_prefix` | 매개변수 | `robot_state_publisher`가 알리는 프레임의 이름 앞에 붙이는 말. 빗금까지 적음 | [7](../00-rviz/07-goal-bar.md) |
| `grep` | 터미널 명령 | 적은 말이 든 줄만 남김. 앞 명령의 출력을 넘겨받으려면 사이에 `\|`를 적음 | [8](../00-rviz/08-picture.md) |
| **History Length** | 창의 줄 | 클릭한 자리에 남겨 두는 공의 수 | [6](../00-rviz/06-click.md) |
| `if` | 파이썬 | 조건이 맞을 때만 아래에 들여 쓴 줄을 실행함 | [5](../00-rviz/05-torque-arrow.md) |
| `include` | launch 파일 | 다른 launch 파일에 적힌 것을 그대로 실행함 | [7](../00-rviz/07-goal-bar.md) |
| `joint_state_publisher_gui` | 프로그램 | 각도를 손으로 알려 주는 창 | [4](../00-rviz/04-robot-model.md) |
| `map` | 프레임의 이름 | 처음 두 단원에서 창과 메시지가 함께 쓴 이름. 여기서는 지도와 관계없음 | [1](../00-rviz/01-first-ball.md) |
| **MarkerArray** | 메시지 형식, 표시 항목 | 도형의 목록을 담는 메시지와 그것을 그리는 표시 항목 | [5](../00-rviz/05-torque-arrow.md) |
| `math.atan2` | 파이썬 | 두 길이로 각도(rad)를 구함 | [6](../00-rviz/06-click.md) |
| `min`, `max` | 파이썬 | 두 수 가운데 작은 쪽, 큰 쪽을 고름 | [6](../00-rviz/06-click.md) |
| `mujoco.Renderer` | 파이썬 | 뷰어를 열지 않고 Scene을 사진으로 그림 | [8](../00-rviz/08-picture.md) |
| `namespace` | launch 파일 | 노드와 토픽의 이름 앞에 붙이는 말. 같은 프로그램을 두 개 실행해도 이름이 겹치지 않게 함 | [7](../00-rviz/07-goal-bar.md) |
| **PointCloud2** | 메시지 형식, 표시 항목 | Point Cloud를 담는 메시지와 그것을 그리는 표시 항목. 점의 높이를 색으로 나타낼 수 있음 | [10](../00-rviz/10-points.md) |
| `points`, `Point` | 메시지의 필드와 형식 | 도형을 이루는 점의 목록, 그 안의 점 하나 | [5](../00-rviz/05-torque-arrow.md) |
| `PointStamped` | 메시지 형식 | 점 하나의 자리와 그 자리를 잰 프레임을 담음 | [1](../00-rviz/01-first-ball.md) |
| **Publish Point** | 창의 도구 | 클릭한 자리를 메시지로 보냄 | [6](../00-rviz/06-click.md) |
| `python3 -c` | 터미널 명령 | 따옴표 안에 적은 파이썬을 실행함 | [6](../00-rviz/06-click.md) |
| **reliable**, **best effort** | QoS의 값 | 잃어버린 메시지를 다시 보내는 약속, 한 번만 보내는 약속. 듣는 쪽은 같은 말로 요구함 | [8](../00-rviz/08-picture.md) |
| **RobotModel** | 표시 항목 | URDF에 적힌 모양을 TF가 알려 준 자리에 그림 | [4](../00-rviz/04-robot-model.md) |
| `ros2 param get` | 터미널 명령 | 매개변수의 지금 값을 물음 | [6](../00-rviz/06-click.md) |
| `ros2 topic info -v` | 터미널 명령 | 토픽의 양쪽이 정한 QoS까지 보여 줌 | [8](../00-rviz/08-picture.md) |
| `scale` | 메시지의 필드 | 도형의 크기(m). 공에서는 지름 | [2](../00-rviz/02-not-visible.md) |
| `static_transform_publisher` | 프로그램 | 부모에서 잰 자리가 바뀌지 않는 프레임 하나를 알림 | [3](../00-rviz/03-fixed-frame.md) |
| **Status** | 창의 줄 | 표시 항목이 스스로 점검한 결과. 알아챈 잘못이 있으면 주황이나 빨강이 되고 까닭이 나옴 | [2](../00-rviz/02-not-visible.md) |
| **Status → Topic** | 창의 줄 | 지금까지 받은 메시지의 수. **Marker**는 쓸 수 있는 것만 셈. `OK`뿐이면 하나도 없음 | [2](../00-rviz/02-not-visible.md) |
| **TF Prefix** | 창의 줄 | **RobotModel**이 찾을 프레임의 이름 앞에 붙이는 말. 빗금 없이 적음 | [7](../00-rviz/07-goal-bar.md) |
| `world` | 프레임의 이름 | 모든 것이 놓인 곳을 부를 때 흔히 쓰는 이름 | [3](../00-rviz/03-fixed-frame.md) |

## Gazebo 과정에서 배우는 말

[Gazebo 처음부터](../00-gazebo/README.md)의 단원에서 설명한 말입니다. 마지막 칸의 숫자는 그 과정의 단원입니다.

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 고정(static) | 놓은 자리에서 모델이 움직이지 않게 하는 것. 적지 않은 모델은 떨어짐 | [1](../00-gazebo/01-first-world.md) |
| 관성 모멘트(moment of inertia) | 돌리기 어려운 정도(kg·m²). 질량이 회전축에서 멀리 있을수록 큼 | [3](../00-gazebo/03-three-parts.md) |
| 모델(model) | 월드에 놓은 물건 하나. 로봇도 통째로 모델 하나 | [1](../00-gazebo/01-first-world.md) |
| 모은 오차 | 스텝마다 오차에 시간 간격을 곱해 더한 값(rad·s) | [7](../00-gazebo/07-goal.md) |
| 모터 끄기 | 토크 0을 보내 막대를 내려놓는 일 | [5](../00-gazebo/05-torque.md) |
| 물리 엔진(physics engine) | 움직임을 계산하는 부분. Gazebo는 보통 DART를 씀 | [2](../00-gazebo/02-server-time.md) |
| 보이는 모양(`visual`) | 창이 그리고 카메라 센서가 찍는 모양. 움직임은 바꾸지 않음 | [3](../00-gazebo/03-three-parts.md) |
| 부딪히는 모양(`collision`) | 다른 모델에 닿았는지 서버가 계산할 때 쓰는 모양. 충돌체라고도 함 | [3](../00-gazebo/03-three-parts.md) |
| 살펴보는 순서 | 움직이지 않거나 조용한 월드에서 까닭을 찾는 네 단계. 터미널 1, 시간, 토픽, 모델 | [6](../00-gazebo/06-topics.md) |
| 서버(server) | 월드를 불러와 움직임을 계산하는 프로그램. ROS 2 과정의 시뮬레이터에 해당함 | [1](../00-gazebo/01-first-world.md) |
| 센서 플러그인 | 월드에 적힌 센서를 읽어 토픽으로 알리는 플러그인. 센서의 종류마다 하나씩 적음 | [8](../00-gazebo/08-sensor.md) |
| 실시간 비율(real time factor) | 실제 1초 동안 시뮬레이션 시간이 몇 초 흐르는지 나타낸 수. 창 오른쪽 아래의 % | [2](../00-gazebo/02-server-time.md) |
| 월드(world) | 함께 움직임을 계산할 모델을 모두 담은 전체. MuJoCo의 Scene에 해당함 | [1](../00-gazebo/01-first-world.md) |
| 적분 이득(`i_gain`) | 모은 오차에 곱해 더 밀 토크를 정하는 수 | [7](../00-gazebo/07-goal.md) |
| 창 | 서버가 알려 주는 것을 그리고, 단추와 마우스로 한 부탁을 서버에 보내는 프로그램 | [1](../00-gazebo/01-first-world.md) |
| 토크 센서(`force_torque`) | 관절이 전하는 힘과 토크를 재는 센서 | [8](../00-gazebo/08-sensor.md) |
| 플러그인(plugin) | 서버나 창에 기능을 더하는 부품. 월드 파일에 `<plugin>`으로 적음 | [5](../00-gazebo/05-torque.md) |
| Gazebo | 움직임을 계산하는 서버와 그것을 그리는 창으로 나뉜 시뮬레이터 | [1](../00-gazebo/01-first-world.md) |
| SDF | 월드와 모델을 XML로 적는 형식 | [1](../00-gazebo/01-first-world.md) |

| 이름 | 종류 | 뜻 | 단원 |
| --- | --- | --- | --- |
| `/stats` | 토픽 | 서버가 시간을 알림. `iterations`는 지금까지 진행한 스텝의 수 | [2](../00-gazebo/02-server-time.md) |
| `auto="true"` | 속성 | 질량과 부딪히는 모양으로 관성 모멘트를 계산하게 함 | [3](../00-gazebo/03-three-parts.md) |
| `<effort>` | 태그 | 모터가 관절에 양쪽으로 줄 수 있는 가장 큰 토크(N·m). 넘는 토크는 말없이 잘림 | [5](../00-gazebo/05-torque.md) |
| `<gravity>`, `<max_step_size>` | 태그 | 중력이 주는 가속도(m/s²), 시간 간격(초) | [2](../00-gazebo/02-server-time.md) |
| `<inertial>`, `<mass>` | 태그 | 질량과 관성 모멘트를 적는 곳, 질량(kg) | [3](../00-gazebo/03-three-parts.md) |
| `<limit>` | 태그 | 관절의 운동 범위. 회전 관절은 rad, 직선 관절은 m | [4](../00-gazebo/04-joints.md) |
| `<pose>` | 태그 | 위치(m)와 방향(rad)의 여섯 수. 관절에서는 자식 링크의 원점에서 잰 위치 | [1](../00-gazebo/01-first-world.md), [4](../00-gazebo/04-joints.md) |
| `<size>` | 태그 | 상자의 전체 길이(m). MuJoCo의 `size`는 반길이 | [3](../00-gazebo/03-three-parts.md) |
| `<static>` | 태그 | 모델을 고정함 | [1](../00-gazebo/01-first-world.md) |
| `ApplyJointForce` | 플러그인 | 토픽으로 받은 마지막 토크로 스텝마다 관절을 밂 | [5](../00-gazebo/05-torque.md) |
| **Joints** | 창의 메뉴 | 관절의 위치와 축을 화살표로 그리게 함 | [4](../00-gazebo/04-joints.md) |
| **Sensor Topic** | 창의 줄 | 고른 센서가 말하는 토픽. 센서 플러그인이 없으면 나오지 않음 | [8](../00-gazebo/08-sensor.md) |
| **System Plugin Info** | 창의 줄 | 고른 모델에 붙은 플러그인 | [6](../00-gazebo/06-topics.md) |
| `cmd_pos` | 토픽의 끝부분 | 목표 각도(rad)를 보냄. 그 앞의 `0`은 관절의 첫째 축 | [7](../00-gazebo/07-goal.md) |
| **Entity Tree** | 창의 목록 | 월드에 있는 모델과 빛. 이름을 마우스 오른쪽 버튼으로 클릭해 무엇을 그릴지 고름 | [3](../00-gazebo/03-three-parts.md) |
| `cmd_vel` | 토픽의 끝부분 | 속도를 명령함 | [8](../00-gazebo/08-sensor.md) |
| `data: true` | 답 | 서버가 부탁을 받아들임. 다 했다는 뜻은 아님 | [2](../00-gazebo/02-server-time.md) |
| `gz model` | 터미널 명령 | 모델의 이름(`--list`), 위치(`-p`), 링크의 값(`-l`), 관절(`-j`)을 물음 | [1](../00-gazebo/01-first-world.md), [3](../00-gazebo/03-three-parts.md), [4](../00-gazebo/04-joints.md) |
| `gz msg --info=` | 터미널 명령 | 메시지 형식에 어떤 필드가 있는지 보여 줌 | [8](../00-gazebo/08-sensor.md) |
| `gz param` | 터미널 명령 | 서버가 지금 쓰는 설정을 물음. 파일에 적지 않은 값도 답함 | [7](../00-gazebo/07-goal.md) |
| `gz sdf -k` | 터미널 명령 | 파일이 SDF의 규칙에 맞는지 검사함. `Warning` 없이 `Valid.`만 나와야 함 | [6](../00-gazebo/06-topics.md) |
| `gz service` | 터미널 명령 | 서버에 한 번 부탁하고 답을 들음 | [2](../00-gazebo/02-server-time.md) |
| `gz sim -s`, `gz sim -g` | 터미널 명령 | 서버만 실행함, 창만 엶 | [1](../00-gazebo/01-first-world.md) |
| `gz topic` | 터미널 명령 | 이름 보기(`-l`), 말하고 듣는 쪽 보기(`-i`), 듣기(`-e`), 듣고 끝낼 메시지의 수(`-n`), 보내기(`-p`) | [5](../00-gazebo/05-torque.md), [6](../00-gazebo/06-topics.md) |
| `i_max` | 태그 | `i_gain` × 모은 오차의 한계(N·m) | [7](../00-gazebo/07-goal.md) |
| `joint_state` | 토픽의 끝부분 | 관절의 각도와 각속도를 알림 | [6](../00-gazebo/06-topics.md) |
| `JointPositionController` | 플러그인 | 목표 각도를 듣고 스텝마다 토크를 정해 관절을 밂 | [7](../00-gazebo/07-goal.md) |
| `JointStatePublisher` | 플러그인 | 관절의 상태를 토픽으로 알림 | [6](../00-gazebo/06-topics.md) |
| `multi_step` | 부탁할 일 | 지금부터 정한 수만큼 스텝을 더 진행함 | [2](../00-gazebo/02-server-time.md) |
| `p_gain`, `d_gain` | 태그 | 비례 이득 `kp`, 제동 토크를 정하는 `kd` | [7](../00-gazebo/07-goal.md) |
| `Physics`, `SceneBroadcaster`, `UserCommands` | 플러그인 | 적지 않아도 Gazebo가 모든 월드에 더함 | [6](../00-gazebo/06-topics.md) |
| `revolute`, `prismatic`, `fixed` | `type`의 값 | 회전 관절, 직선 관절, 움직이지 않게 잇는 관절 | [4](../00-gazebo/04-joints.md) |
| `Twist` | 메시지 형식 | 곧게 가는 속도와 각속도를 담음 | [8](../00-gazebo/08-sensor.md) |
| `world` | 부모의 이름 | 관절의 부모로 적는 움직이지 않는 땅 | [4](../00-gazebo/04-joints.md) |

## 함께 쓰기 과정에서 배우는 말

[MuJoCo, ROS 2, Gazebo 함께 쓰기](../00-together/README.md)의 단원에서 설명한 말입니다. 마지막 칸의 숫자는 그 과정의 단원입니다.

| 말 | 뜻 | 단원 |
| --- | --- | --- |
| 남은 흔들림(`still swings`) | 마지막 1초 동안 가장 높은 각도와 가장 낮은 각도의 차이 | [4](../00-together/04-try-gains.md) |
| 네 숫자 | 메시지가 지나는 차례대로 센 말하는 쪽과 듣는 쪽의 수. 0이 처음 나오는 자리가 끊긴 곳 | [1](../00-together/01-bridge.md) |
| 답하는 간격 | 제어기가 한 번 답하고 다음에 답할 때까지의 시간. 그동안 모터는 같은 토크로 밂 | [4](../00-together/04-try-gains.md) |
| 드라이버(driver) | 실제 모터를 움직이는 프로그램 | [6](../00-together/06-one-command.md) |
| 로봇의 자리 | 각도를 말하고 토크를 듣는 쪽. 시뮬레이터나 실제 로봇이 들어감 | [6](../00-together/06-one-command.md) |
| 록스텝(lockstep) | 답을 받은 다음에만 시간을 진행하는 방법 | [6](../00-together/06-one-command.md) |
| 모델의 오차 | MuJoCo 모델에 적은 것과 실제 막대의 차이 | [5](../00-together/05-unknown-load.md) |
| 모터 노드(`motor.py`) | 제어기의 명령에서 토크를 꺼내 Gazebo의 모터에 보내고, 명령이 끊기면 0을 보내는 노드 | [2](../00-together/02-same-controller.md) |
| 브리지(bridge) | 한쪽의 토픽에서 들은 메시지를 다른 쪽의 형식으로 바꿔, 그쪽의 토픽으로 말해 주는 프로그램 | [1](../00-together/01-bridge.md) |
| 약속 | 말하는 쪽과 듣는 쪽이 똑같이 정해 둔 이름, 형식, 단위, 부호, 0rad인 자세 | [2](../00-together/02-same-controller.md) |
| 옛 답 | 다음 답이 올 때까지 이어지는, 조금 전 각도에 맞춘 토크 | [4](../00-together/04-try-gains.md) |
| 진한 막대, 흐린 막대 | 7단원의 창에 그린 Gazebo의 막대와 MuJoCo의 막대 | [7](../00-together/07-one-window.md) |
| 짐(load) | 로봇이 든 물건 | [5](../00-together/05-unknown-load.md) |

| 이름 | 종류 | 뜻 | 단원 |
| --- | --- | --- | --- |
| `@`, `[`, `]` | 브리지에 적는 표시 | `@` 뒤는 ROS 2의 형식. `[`는 ROS 2로, `]`는 Gazebo로 옮김 | [1](../00-together/01-bridge.md) |
| `-r 원래 이름:=새 이름` | 명령 뒤에 적는 것 | 토픽의 이름을 바꿔 실행함. `--ros-args` 뒤에 적음 | [3](../00-together/03-two-bars.md) |
| `--field` | `ros2 topic echo` 뒤에 적는 것 | 메시지에서 필드 하나만 보여 줌 | [6](../00-together/06-one-command.md) |
| `$(equals ...)` | launch 파일 | 두 값이 같은지 봄. `if`와 함께 써서 같을 때만 실행함 | [6](../00-together/06-one-command.md) |
| `asked` | `motor.py`의 출력 | Gazebo에 부탁한 토크. 모터가 실제로 낸 토크와 다를 수 있음 | [2](../00-together/02-same-controller.md) |
| `choice` | launch 파일 | `:=` 뒤에 적을 수 있는 값의 목록 | [6](../00-together/06-one-command.md) |
| `config_file` | 브리지의 매개변수 | 옮길 토픽을 적은 파일 | [1](../00-together/01-bridge.md) |
| `direction` | `bridge.yaml` | 옮기는 방향. `GZ_TO_ROS`나 `ROS_TO_GZ` | [1](../00-together/01-bridge.md) |
| `file` | `model_controller.py`의 매개변수 | 제어기가 불러올 MuJoCo 파일. 시작할 때 한 번만 불러옴 | [5](../00-together/05-unknown-load.md) |
| `gz sim -r` | 터미널 명령 | 시간이 흐르는 채로 시작함 | [1](../00-together/01-bridge.md) |
| `HOLD` | `try_gains.py` | 토크 하나로 진행하는 스텝의 수 | [4](../00-together/04-try-gains.md) |
| `if`, `len`, `!=` | 파이썬 | 조건이 맞을 때만 실행함, 목록에 든 값의 개수, 같지 않다는 조건 | [2](../00-together/02-same-controller.md) |
| `include` | launch 파일 | 다른 launch 파일을 통째로 불러옴 | [3](../00-together/03-two-bars.md) |
| `MAGNIFY` | `slow_motion.py` | 두 막대의 차이를 몇 배로 키워 그릴지 정하는 수 | [7](../00-together/07-one-window.md) |
| `on_exit: shutdown` | launch 파일 | 이 프로그램이 끝나면 나머지도 모두 끝냄 | [2](../00-together/02-same-controller.md) |
| `sim:=`, `model:=` | launch 명령 뒤에 적는 것 | 로봇의 자리에 넣을 시뮬레이터, 제어기가 불러올 MuJoCo 모델 | [6](../00-together/06-one-command.md) |
| `world:=` | launch 명령 뒤에 적는 것 | Gazebo가 불러올 월드 | [2](../00-together/02-same-controller.md) |
