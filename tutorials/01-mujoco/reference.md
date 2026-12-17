# 세 모델로 읽는 MJCF 태그와 속성

[1장 목차](README.md) · [직접 작성하는 실습](mjcf.md) · [MuJoCo 4.1 XML 전체 사전](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html)

[진자](pendulum.xml), [책상](../../scenes/desk_v0.xml), [SO-101 로봇팔](https://github.com/google-deepmind/mujoco_menagerie/blob/79a68d43c43bf2a2b281495be4c0fe7759506db2/robotstudio_so101/so101.xml)에 나오는 태그 31종을 정리했습니다. 같은 속성도 태그에 따라 뜻이 달라집니다. 예를 들어 `<joint>`의 `range`는 관절의 운동 범위이고 `<motor>`의 `ctrlrange`는 입력 신호의 범위입니다.

세 예제에서 길이는 m, 시간은 s, 질량은 kg입니다. `pos="0 0 -0.1"`처럼 숫자 여러 개를 공백으로 구분합니다. `5e-3`은 0.005입니다. `name`은 같은 종류 안에서 구별되는 이름입니다. 예를 들어 `model.joint("gripper")`와 `model.actuator("gripper")`는 다른 대상을 찾습니다.

## 1. 문서 구조와 시간

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<mujoco>` | `model` | 문서의 루트입니다. `model="pendulum"`은 이 모델에 붙인 이름입니다. |
| `<compiler>` | `angle`, `meshdir`, `autolimits` | XML의 관절 각도와 오일러각 단위는 기본 `degree`입니다. 진자와 팔은 `radian`을 지정합니다. `meshdir="assets"`는 메시 파일을 찾을 폴더입니다. `autolimits="true"`이면 범위 지정으로 제한 활성화를 추론합니다. |
| `<option>` | `timestep`, `gravity`, `integrator` | 한 스텝의 시간, 중력 가속도 벡터(m/s²), 시간 적분 방식입니다. 진자는 0.002초, 책상은 0.005초입니다. 팔과 책상의 `implicitfast`는 속도를 암시적으로 갱신하는 적분 방식입니다. |
| `<option>` | `cone`, `impratio`, `iterations`, `ls_iterations` | `elliptic`은 타원형 마찰 원뿔을 사용합니다. `impratio="10"`은 수직 방향에 비해 마찰 방향 제약을 더 강하게 적용합니다. 마찰계수 자체는 그대로입니다. 뒤 두 값은 제약 풀이와 그 안의 선 탐색 반복 상한입니다. |
| `<default>` | `class` | 그 안의 태그에 공통 기본값을 적습니다. 이름을 붙인 하위 클래스는 바깥 클래스의 값을 물려받습니다. |
| `<worldbody>` | — | 움직이지 않는 월드 좌표계입니다. 이 안에 책상, 팔, 블록, 조명 등을 배치합니다. |

**생략된 값을 찾는 순서** · 파란 블록의 `geom`에는 `type`과 `mass`가 없습니다. 부모 `body`의 `childclass="block"`을 따라 `<default class="block">`을 찾으면 `type="box"`, `mass="0.1"`을 확인할 수 있습니다. 개별 요소에 직접 적은 값이 기본값을 덮어씁니다.

## 2. 좌표계, 관절, 관성

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<body>` | `name`, `pos`, `quat`, `childclass` | 강체입니다. 부모에 대한 위치와 방향을 지정합니다. 관절이 없으면 부모에 고정됩니다. `childclass`는 하위 요소의 기본 클래스를 선택합니다. |
| `<frame>` | `name`, `pos` | 자식들을 함께 배치하는 좌표계입니다. `arm_mount`는 팔을 z축으로 0.4 m 올립니다. 컴파일할 때 변환이 자식에 반영되며 별도 강체가 생기지 않습니다. |
| `<joint>` | `name`, `class`, `type`, `axis`, `limited`, `range` | 두 강체 사이의 움직임을 정합니다. `hinge`는 현재 강체 좌표계의 `axis` 주위로 회전합니다. `limited`는 제한 사용 여부이고, 진자의 `range="-1 1"`은 −1–1 rad입니다. |
| `<joint>` | `damping`, `frictionloss`, `armature` | 회전 관절에서 각각 속도에 비례하는 저항 계수(N·m·s/rad), 건마찰 토크 한도(N·m), 회전자 등으로 인한 추가 관성(kg·m²)입니다. |
| `<freejoint>` | — | 블록이 세 방향으로 이동하고 자유롭게 회전합니다. 위치 3개와 쿼터니언 4개를 저장하지만 속도는 선속도 3개와 각속도 3개입니다. |
| `<inertial>` | `pos`, `mass`, `fullinertia` | 강체 좌표계에서 본 질량중심, 질량, 질량중심 기준 관성행렬(kg·m²)입니다. 대칭행렬의 여섯 값을 `Ixx Iyy Izz Ixy Ixz Iyz` 순서로 씁니다. |
| `<site>` | `name`, `pos`, `quat`, `size`, `group` | 좌표를 읽을 표식입니다. 위치와 방향, 표시 크기와 표시 그룹을 지정합니다. 질량이나 충돌을 추가하지 않습니다. 진자의 `tip`과 집게의 `gripperframe`이 예입니다. |

**회전 표기** · `quat`는 `w x y z` 순서이며 `1 0 0 0`이 회전 없는 자세입니다. 컴파일러가 길이를 1로 정규화합니다. `euler`는 기본적으로 물체와 함께 회전하는 x, y, z축 순서입니다. 한 요소에 방향 표현은 하나만 쓰세요. [컴파일러의 각도 설정](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#compiler)과 [관절 속성](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#body-joint)을 함께 확인하세요.

## 3. 모양과 접촉

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<geom>` | `name`, `class`, `type`, `size`, `mesh` | 강체에 붙이는 형상입니다. `class`로 기본값을 선택하고 `type`으로 모양을 고릅니다. `type="mesh"`일 때 `mesh`는 등록한 메시 이름입니다. |
| `<geom>` | `pos`, `quat`, `euler` | 소속 강체에 대한 형상의 위치와 방향입니다. 진자의 막대 중심은 회전축에서 아래쪽으로 0.1 m 떨어져 있습니다. |
| `<geom>` | `mass`, `material`, `rgba`, `group` | `mass`는 강체 관성을 형상에서 추정할 때 쓰입니다. `material`은 재질 이름, `rgba`는 빨강·초록·파랑·불투명도(0–1)입니다. `group`은 표시 분류와 관성 추정 시 형상 선택에 쓰입니다. |
| `<geom>` | `contype`, `conaffinity` | 자동 충돌 후보를 거르는 비트 마스크입니다. 한쪽의 `contype`과 다른 쪽의 `conaffinity`에 공통 비트가 있으면 이 필터를 통과합니다. 반대 방향도 검사합니다. 팔의 외형용 `visual` 클래스는 둘 다 0입니다. |
| `<geom>` | `condim`, `friction` | 접촉 차원과 마찰값입니다. `condim` 1은 법선 힘만, 3은 미끄럼 마찰까지, 4는 비틀림까지, 6은 구름 마찰까지 다룹니다. `friction`의 세 값은 미끄럼, 비틀림, 구름 순서입니다. |
| `<geom>` | `priority`, `solref` | 접촉하는 두 형상에서 물성값을 결합할 때의 우선순위와 제약 반응 설정입니다. 집게의 양수 표기 `solref="0.01 1"`은 시간상수 0.01초와 감쇠비 1을 뜻합니다. |

[형상별 size](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#body-geom-size)를 읽는 요령입니다.

| 형상 | `size`의 순서 | 예제 계산 |
| --- | --- | --- |
| `box` | x, y, z 방향 반길이 | `0.03 0.02 0.02`이면 6 × 4 × 4 cm입니다. |
| `sphere` | 반지름 | `0.00075`이면 반지름 0.75 mm입니다. |
| `cylinder`, `capsule` | 반지름, 원통 부분의 반길이 | 캡슐 `0.0011 0.002`의 전체 길이는 양끝 반구를 더해 6.2 mm입니다. |
| `plane` | 표시할 x와 y 반길이, 렌더링 격자 간격 | `2 2 0.1`은 4 × 4 m로 그리며 충돌 평면은 무한합니다. 마지막 값은 두께가 아닙니다. |

## 4. 외부 파일과 재질

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<asset>` | — | 모델, 메시, 텍스처, 재질을 등록합니다. |
| `<model>` | `name`, `file` | 다른 MJCF를 이름으로 등록합니다. 책상의 `so101`은 [다운로드 스크립트](../../scripts/fetch_model.py)가 만든 `.menagerie/` 아래 XML을 가리킵니다. |
| `<attach>` | `model`, `body`, `prefix` | 등록한 모델의 특정 강체부터 하위 구조를 붙입니다. `model="so101" body="base"`가 예입니다. 이름 앞에 붙는 `prefix`가 비어 있어 기존 이름을 유지하며 저장 경고가 납니다. 두 팔을 붙일 때는 서로 다른 접두어를 쓰세요. |
| `<mesh>` | `file`, `maxhullvert` | STL 등 형상 파일을 읽습니다. 이름을 생략하면 확장자와 경로를 뺀 파일명이 됩니다. `maxhullvert`는 충돌 계산에 쓰는 볼록 껍질의 꼭짓점 수 상한입니다. |
| `<texture>` | `name`, `type`, `builtin`, `rgb1`, `rgb2`, `width`, `height` | `skybox`는 배경, `2d`는 표면에 쓸 그림입니다. `gradient`는 두 색을 이어 주고 `checker`는 번갈아 놓습니다. 너비와 높이는 픽셀 단위입니다. 생성형 `skybox`에서는 높이가 너비의 6배로 결정됩니다. |
| `<material>` | `name`, `texture`, `texrepeat`, `rgba` | 여러 형상이 공유할 재질입니다. 등록된 텍스처 이름과 두 축의 반복 횟수 또는 색상과 불투명도를 지정합니다. |

책상의 바닥을 거꾸로 따라가 보세요. `geom`의 `material="floor_material"` → `material`의 `texture="grid"` → `texture`의 `builtin="checker"` 순서로 무늬의 출처를 찾을 수 있습니다.

## 5. 카메라와 조명

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<visual>` | — | Scene 전체의 렌더링 설정을 묶습니다. 팔의 `class="visual"`은 별도로 정의한 클래스 이름입니다. |
| `<global>` | `offwidth`, `offheight` | 화면 밖에서 그림을 그릴 OpenGL 버퍼의 폭과 높이입니다. 책상은 960 × 720 픽셀입니다. |
| `<headlight>` | `ambient`, `diffuse`, `specular` | 카메라를 따라다니는 빛의 주변광, 확산광, 반사광 성분입니다. 각 값은 RGB 세 수입니다. |
| `<light>` | `pos`, `dir`, `specular` | Scene에 배치한 광원의 위치, 빛을 비출 방향, 반사광 색상입니다. |
| `<camera>` | `name`, `mode`, `pos`, `quat`, `xyaxes`, `fovy` | `fixed`는 부모 강체에 고정됩니다. 손목이 움직이면 `wrist_cam`도 따라갑니다. 방향은 쿼터니언 또는 오른쪽과 위쪽 축 벡터 두 개로 지정하며 카메라는 로컬 −z축을 봅니다. 예제의 원근 카메라에서 수직 화각 `fovy`는 항상 도(°)입니다. |
| `<scale>` | `contactwidth`, `contactheight`, `forcewidth` | 접촉점 표시 원기둥의 반지름과 높이, 힘 화살표 반지름을 정합니다. 평균 강체 크기에 곱할 표시 배율입니다. |
| `<scale>` | `framelength`, `framewidth`, `camera` | 좌표축의 길이와 반지름, 카메라 모형의 표시 배율입니다. 카메라 화각이나 충돌 크기는 바뀌지 않습니다. |

## 6. 제어, 관측, 저장한 자세

| 태그 | 속성 | 읽는 법 |
| --- | --- | --- |
| `<actuator>` | — | 구동기를 선언합니다. 순서가 제어 입력 배열 `data.ctrl`의 순서입니다. |
| `<motor>` | `name`, `joint`, `gear`, `ctrlrange`, `forcerange` | 지정한 관절을 직접 구동합니다. `gear`는 전달 비율입니다. 입력과 구동기 출력의 범위를 따로 제한하며 진자는 비율 1이므로 입력 0.1이 관절 토크 0.1 N·m로 전달됩니다. |
| `<position>` | `name`, `joint`, `class`, `kp`, `kv`, `ctrlrange`, `forcerange` | 목표 위치를 추종합니다. `kp`는 오차에 대한 이득, `kv`는 속도에 대한 감쇠입니다. 팔의 `sts3215` 클래스에서 출력 범위는 ±2.94 N·m이고 각 관절의 입력은 목표 각도(rad)입니다. |
| `<sensor>` | — | 센서 목록입니다. 측정값은 `data.sensordata`에 모입니다. |
| `<jointpos>` | `name`, `joint` | 관절 좌표 하나를 읽습니다. 진자는 `joint="pivot"`의 각도를 `data.sensor("angle").data[0]`에서 읽습니다. |
| `<keyframe>` | — | 다시 불러올 상태를 모아 둡니다. |
| `<key>` | `name`, `qpos`, `ctrl` | 상태의 이름, 관절 위치와 자세 배열, 제어 입력 배열입니다. 두 배열의 길이는 각각 `model.nq`, `model.nu`와 같아야 합니다. |

**손으로 검산하기** · 책상의 `ready`에서 `qpos`는 팔과 집게의 6개 값에 자유 블록 5개의 값 7개씩을 더해 41개입니다. 속도는 6 + 5 × 6 = 36개, 구동기 입력은 6개입니다. 진자에서는 세 길이가 모두 1입니다. [관절과 구동기](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#actuator-position)와 [키프레임](https://mujoco.readthedocs.io/en/4.1.0/XMLreference.html#keyframe)을 바꿀 때 이 차이를 확인하세요.
