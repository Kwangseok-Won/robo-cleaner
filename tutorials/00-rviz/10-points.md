# 10 · 점으로만 그린 책상에서 블록의 높이를 읽을 수 있을까요?

[입문 과정 목차](README.md) · [앞 단원 · 카메라의 자리](09-camera-place.md) · [다음 과정 · Gazebo](../00-gazebo/README.md) · [용어 사전](../00-mujoco/words.md)

손바닥에 해를 올려놓은 것처럼 보이는 사진이 있습니다. 해는 손보다 훨씬 멀리 있지만 카메라에서 보면 같은 방향에 있습니다. 사진에는 방향만 남고 거리는 남지 않습니다. 그러면 카메라로 블록의 높이를 알아낼 수는 없을까요? 이 단원에서는 픽셀마다 거리를 함께 재서 책상을 점으로만 그리고, 창에서 블록의 높이를 읽어 봅니다. 그다음 카메라의 높이를 1cm 틀리게 알려 주면 무엇이 달라지는지 봅니다.

| 이 단원의 파일 | 하는 일 |
| --- | --- |
| [pixel.html](pixel.html) | 픽셀을 골라 그 자리를 찾아보는 페이지입니다. |
| [depth.py](depth.py) | 카메라에서 책상과 두 블록까지의 거리를 잽니다. |
| [points.py](points.py) | 픽셀마다 거리를 재고, 점으로 바꿔 보냅니다. |
| [points.rviz](points.rviz) | 점을 높이에 따라 색칠하는 창의 설정 파일입니다. |

앞 단원의 프로그램을 모두 끝내고, 터미널 네 개를 열어 터미널마다 `source tutorials/00-ros2/ros.sh`를 실행하세요. Scene은 8–9단원에서 쓴 [desk.xml](desk.xml)입니다.

## 1. 픽셀 하나로 자리 찾기

[pixel.html](pixel.html)을 웹 브라우저로 여세요. 작은 사진은 카메라 `top`이 위에서 찍은 책상이고, 큰 그림은 그 책상을 옆에서 본 모습입니다. 그림 아래의 슬라이더로 사진의 83번 줄에서 픽셀을 고르면, 카메라가 그 픽셀로 보는 방향이 선으로 나타납니다. 9단원 끝에서 적은 예상을 다시 보고, **해 볼 일** 여섯 가지를 차례로 해 보세요.

카메라가 픽셀 하나로 보는 이 방향이 **시선**입니다. 같은 시선 위에 있으면 책상에 놓여 있어도, 공중에 떠 있어도 같은 픽셀에 찍힙니다. **픽셀 하나로는 방향만 알고 높이는 모릅니다. 자리를 정하려면 수가 하나 더 있어야 합니다.** 페이지에서는 두 가지 수를 썼습니다.

- **깊이**(depth)는 카메라가 보는 방향, 즉 9단원에서 본 z축을 따라 잰 거리입니다. 카메라 `top`은 곧장 아래를 보므로, 시선이 비스듬해도 깊이는 곧게 아래로 잽니다. 3번에서는 깊이를 재서 자리를 찾았습니다.
- 물체의 **높이**를 미리 알면 재지 않고도 깊이를 계산할 수 있습니다. 5번에서 한 일입니다.

이 단원에서는 깊이를 재는 방법을 씁니다.

## 2. 책상과 블록의 깊이 재기

페이지는 `desk.xml`에 적힌 크기로 깊이를 계산했습니다. 카메라로 재도 같은 수가 나올까요? [depth.py](depth.py)는 8단원의 `camera.py`처럼 MuJoCo로 사진을 찍되, 한 줄을 더해 색 대신 깊이를 잽니다.

```python
renderer.enable_depth_rendering()  # distances in metres instead of colours
renderer.update_scene(data, "top")
depth = renderer.render()
```

더한 것은 첫 줄입니다. 이 줄이 있으면 `render`가 픽셀마다 빨강, 초록, 파랑의 세 수 대신 깊이(m) 하나를 돌려줍니다. `depth[83][103]`은 83번 줄의 103번 픽셀, 즉 페이지에서 고른 그 픽셀의 깊이입니다.

페이지에서 오른쪽 빨간 블록의 윗면까지는 깊이가 0.760m, 책상까지는 0.800m였습니다. 높이가 3cm인 왼쪽 파란 블록의 윗면까지는 깊이가 몇 m일까요?

**터미널 2**

```bash
python3 tutorials/00-rviz/depth.py
```

```text
row 83, column 56   blue block  0.770 m
row 83, column 80   table       0.800 m
row 83, column 103  red block   0.760 m
```

0.8 − 0.03 = 0.770m입니다. 카메라로 재도 계산한 수와 같습니다. 세 수가 위와 같으면 다음으로 넘어가세요.

깊이를 알았으니 자리도 구할 수 있습니다. 페이지에서는 103번 픽셀의 자리를 (103 − 79.5) ÷ 120 × 0.760 = 0.149m로 구했습니다. 79.5는 사진의 가운데이고 120은 초점 거리입니다. 9단원의 초점 거리는 240이었지만, 이 사진은 160 × 120픽셀로 가로세로가 9단원 사진의 절반이라서 1m 앞의 1m가 차지하는 픽셀도 절반입니다. **보는 각도(`fovy`)가 같으면 초점 거리는 사진의 픽셀 수를 따라갑니다.**

왼쪽 블록은 56번 픽셀에 찍혔습니다. x는 몇 m일까요? 계산한 뒤 `desk.xml`의 `name="blue"` 줄과 비교하세요.

(56 − 79.5) ÷ 120 × 0.770 = −0.151m입니다. 파일에 적힌 블록의 가운데는 −0.15m이니 1mm만 다릅니다. 픽셀 하나가 여기서 폭 6mm쯤을 보기 때문입니다.

## 3. 모든 픽셀을 점으로 바꾸기

픽셀 하나에서 자리 하나를 구했습니다. 같은 계산을 모든 픽셀에 되풀이하면 책상과 블록의 모양이 나타날까요? [points.py](points.py)에서 계산하는 곳은 여기입니다.

```python
    points = []
    for row in range(HEIGHT):
        for column in range(WIDTH):
            z = depth[row][column]  # m along the view
            x = (column - (WIDTH - 1) / 2) / FOCAL * z  # m to the right
            y = (row - (HEIGHT - 1) / 2) / FOCAL * z  # m down
            points.append([x, y, z])
    publisher.publish(create_cloud_xyz32(header, points))
```

`for` 안에 `for`가 있습니다. 줄을 하나 고를 때마다 그 줄의 픽셀 160개를 차례로 계산합니다. 줄은 120개입니다. 점은 모두 몇 개일까요? 적어 두었다가 4절에서 확인하세요.

`z`는 그 픽셀의 깊이이고, `x`는 2절에서 한 계산입니다. `(WIDTH - 1) / 2`가 79.5, `FOCAL`이 120입니다. `y`는 같은 계산을 세로로 한 것입니다. 축은 9단원에서 본 카메라의 프레임대로 x는 오른쪽, y는 아래쪽, z는 카메라가 보는 쪽입니다. 이렇게 모은 점의 묶음을 **Point Cloud**라고 합니다. 마지막 줄은 이 점들을 형식이 `PointCloud2`인 메시지 하나에 담아 보냅니다. 거리를 재는 실제 카메라에서는 카메라에 딸린 프로그램이나 패키지 [depth_image_proc](https://docs.ros.org/en/lyrical/p/depth_image_proc/)이 이 계산을 맡습니다.

그런데 높이를 계산하는 줄은 없습니다. 곧장 아래를 보는 `top`에서는 0.8에서 깊이를 빼면 높이였지만, 이번에 쓰는 카메라 `front`는 비스듬히 봅니다. 그래서 깊이인 `z`만으로는 높이를 알 수 없습니다. 높이는 RViz2가 구합니다. 카메라가 어디에서 어느 쪽을 보는지 9단원처럼 알려 주면, 창은 카메라에서 잰 점을 `base`에서 잰 자리로 바꿉니다. `arm`에서 재어 보낸 5단원의 화살표를 창이 막대에 맞춰 돌린 것과 같습니다.

```mermaid
flowchart TB
    points["터미널 2<br />points.py"] -->|"/camera/front/points<br />카메라에서 잰 점"| rviz["터미널 1<br />RViz2"]
    place["터미널 3<br />static_transform_<br />publisher"] -->|"/tf_static<br />카메라의 자리와 방향"| rviz
```

## 4. 점의 색으로 높이 읽기

[points.rviz](points.rviz)로 연 창은 점마다 `base`에서 잰 높이에 따라 아래의 색을 칠합니다. 1.5cm라면 노랑과 초록 사이의 색입니다.

| 높이 | 점의 색 |
| --- | --- |
| 5cm 이상 | 분홍 |
| 4cm | 파랑 |
| 3cm | 하늘색 |
| 2cm | 초록 |
| 1cm | 노랑 |
| 0cm 이하 | 빨강 |

책상과 두 블록의 윗면은 각각 무슨 색일까요? 적은 뒤 막대부터 차례로 실행하세요.

**터미널 4**

```bash
ros2 launch tutorials/00-ros2/pendulum.launch.yaml
```

`angle=+0.5000 rad`가 되풀이되면 카메라의 자리를 알려 줍니다.

**터미널 3**

```bash
ros2 run tf2_ros static_transform_publisher --y -0.6 --z 0.6 --roll 3.927 --frame-id base --child-frame-id camera_front
```

**터미널 2**

```bash
python3 tutorials/00-rviz/points.py
```

`points ready`가 나오면 창을 엽니다.

**터미널 1**

```bash
cp tutorials/00-rviz/points.rviz logs/points.rviz
```

```bash
rviz2 -d logs/points.rviz --ros-args -p use_sim_time:=true
```

5초쯤 기다려 빨간 책상이 나타나면 맞습니다.

![RViz2의 창 전체. 점으로 그린 책상은 빨갛습니다. 왼쪽 블록의 윗면은 하늘색, 오른쪽 블록의 윗면은 파란색이고 앞면은 줄무늬입니다. 막대와 받침대의 앞쪽에는 분홍색 점이 있습니다.](img/points-window.png)

왼쪽 블록의 윗면은 하늘색, 오른쪽 블록의 윗면은 파랑입니다. 표에서 찾으면 3cm와 4cm이고, 실제 높이와 같습니다. 점의 색은 높이를 나타냅니다. 블록의 색과는 관계가 없습니다. 앞면이 줄무늬인 것은 픽셀의 줄마다 높이가 다르기 때문입니다. 막대와 받침대는 5cm보다 높아서 분홍입니다.

**읽을 수 있습니다. 카메라의 자리와 방향을 알고 픽셀마다 깊이를 재면 점의 자리가 모두 정해지고, 그 높이가 색으로 보입니다.**

3절에서 적어 둔 점의 수도 확인하세요. **PointCloud2**와 **Status**를 차례로 펼치면 **Points**에 `Showing [19200] points`로 시작하는 문장이 있습니다. 120 × 160 = 19,200입니다.

블록 뒤의 어두운 자국은 그림자일까요? 예상한 뒤, 그림 칸의 가운데에서 왼쪽 버튼을 누른 채 그림 칸 폭의 절반쯤 왼쪽으로 끌어 뒤쪽을 보세요.

![오른쪽 블록을 앞에서 본 그림과 뒤에서 본 그림. 뒤에서 보면 파란 윗면 밑으로 앞면과 한쪽 옆면의 점만 조금 있고, 그 아래의 책상에는 점이 없습니다.](img/points-hole.png)

그림자가 아닙니다. 블록에는 카메라를 향한 면만 있고, 그 뒤의 책상은 비어 있습니다. 블록에 가려 카메라가 보지 못한 곳이라 점이 없습니다. 막대 뒤의 긴 자국도 그렇습니다. Point Cloud에는 카메라가 본 겉면만 있습니다. **Start view**를 클릭해 돌아오세요.

여기까지 했다면 제목의 질문에는 답한 것입니다. 쉬더라도 창과 터미널은 그대로 두세요.

## 5. 카메라의 높이를 1cm 틀리게 알려 주기

창은 터미널 3에서 들은 카메라의 자리를 믿고 점의 높이를 구했습니다. 실제 카메라의 높이를 자로 재면 1cm쯤은 틀리기 쉽습니다. 카메라는 0.6m 높이에 그대로 있는데 0.61m라고 알려 주면 책상은 무슨 색이 될까요? 두 블록의 윗면은요?

터미널 3에서 `Ctrl+C`를 누르고, `↑`로 명령을 불러 `--z 0.6`을 `--z 0.61`로 고쳐 실행하세요.

**터미널 3**

```bash
ros2 run tf2_ros static_transform_publisher --y -0.6 --z 0.61 --roll 3.927 --frame-id base --child-frame-id camera_front
```

![카메라의 높이를 0.6m로 알려 준 그림과 0.61m로 알려 준 그림. 책상은 빨강에서 노랑으로, 왼쪽 윗면은 하늘색에서 파랑으로, 오른쪽 윗면은 파랑에서 분홍으로 바뀝니다.](img/points-1cm.png)

5초 안에 책상이 노란색이 됩니다. 모든 점이 1cm씩 올라가서 왼쪽 윗면은 파랑(4cm), 오른쪽 윗면은 분홍(5cm)입니다. 그래도 블록은 여전히 책상보다 3cm와 4cm 높습니다. **카메라의 높이가 틀리면 모든 높이가 똑같이 틀리지만, 높이의 차이는 맞습니다.**

이 카메라의 깊이는 MuJoCo가 계산해서 정확하고, 픽셀마다 하나씩 있습니다. 거리를 재는 실제 카메라의 깊이에는 오차와 빈 곳이 있습니다. 이 저장소의 로봇팔 [설계](https://github.com/Kwangseok-Won/robo-cleaner/blob/main/docs/architecture.md)에는 거리를 재는 카메라가 없습니다. 책상의 높이와 블록의 크기를 미리 재어 두고, 페이지의 5번처럼 시선과 높이로 자리를 구합니다. [05 선택 실습](../05-camera/README.md)에서 그 계산을 할 수 있습니다.

## 6. 위에서 잰 책상 그리기

이번에는 카메라 `top`으로 재서 책상을 그리세요. 위에서 재면 블록의 어느 면에 점이 생길까요? 터미널 2의 프로그램을 끝내고 복사본을 만듭니다.

**터미널 2**

```bash
cp tutorials/00-rviz/points.py logs/points.py
```

편집기에서 `logs/points.py`를 열어 `CAMERA`를 `"top"`으로 고치고 저장한 뒤 실행합니다.

```bash
python3 logs/points.py
```

터미널 3의 프로그램도 끝내고, 9단원의 마지막 절에서 쓴 명령으로 `camera_top`의 자리를 알려 줍니다.

**터미널 3**

```bash
ros2 run tf2_ros static_transform_publisher --z 0.8 --roll 3.1416 --frame-id base --child-frame-id camera_top
```

그런데 창은 노란 책상 그대로이고, **Displays** 칸에 빨강이나 주황인 줄도 없습니다. 한 곳을 더 고쳐야 합니다. 2단원의 **안 보일 때 보는 순서**로 찾아 고치세요. 책상이 다시 빨간색이 되면 맞습니다. 터미널 3에서 물어보려면 먼저 `Ctrl+C`를 누릅니다. 창은 들은 자리를 기억하므로 그림은 달라지지 않습니다. 물어본 뒤에는 `↑`로 `camera_top`이 든 명령을 찾아 다시 실행해 두세요.

<details>
<summary>풀이</summary>

**PointCloud2**의 **Status → Topic**을 보면 수가 멈춰 있습니다. 이 토픽의 말하는 쪽을 세어 봅니다.

**터미널 3**

```bash
ros2 topic info /camera/front/points
```

```text
Type: sensor_msgs/msg/PointCloud2
Publisher count: 0
Subscription count: 1
```

고친 프로그램은 `/camera/top/points`로 보내는데 창은 아직 `/camera/front/points`를 듣습니다. **PointCloud2** 아래에서 **Topic**의 값을 클릭하고, 오른쪽 끝의 화살표로 목록을 열어 `/camera/top/points`를 고릅니다.

![Topic이 /camera/top/points인 창. 빨간 책상 위에 하늘색 윗면과 파란 윗면이 떠 있고, 그 아래의 책상에는 같은 모양의 구멍이 있습니다.](img/points-top.png)

책상은 다시 빨강이고, 두 블록은 윗면만 뚜껑처럼 떠 있습니다. 위에서는 옆면이 거의 보이지 않기 때문입니다. 오른쪽 블록 옆의 초록 점은 카메라 쪽 옆면이 조금 찍힌 것이고, 두 블록보다 뒤쪽에 있는 큰 구멍은 받침대와 막대가 가린 곳입니다.

</details>

마쳤으면 네 터미널의 프로그램을 `Ctrl+C`로 끝내세요. **더 해 보기**까지 하려면 그대로 둡니다.

## 새로 배운 말

| 말 | 뜻 | 여기서 본 곳 |
| --- | --- | --- |
| 시선 | 카메라가 픽셀 하나로 보는 방향 | 페이지의 비스듬한 선 |
| 깊이(depth) | 카메라가 보는 방향으로 잰 거리(m) | 2절의 0.770 |
| <code>enable_<wbr>depth_<wbr>rendering</code> | 사진의 색 대신 깊이를 재게 하는 함수 | `depth.py` |
| Point Cloud | 픽셀마다 깊이를 재서 얻은 점의 묶음 | 19,200개의 점 |
| **PointCloud2** | Point Cloud를 담는 메시지. 창에서는 이 점들을 그리는 표시 항목이고, 높이를 색으로 나타낼 수 있음 | 빨간 책상 |

## 막혔을 때

| 보이는 것 | 원인과 해결 |
| --- | --- |
| 창에 막대와 격자만 있고 **Status → Topic**이 `OK`뿐입니다. | 창이 카메라의 자리를 모릅니다. 터미널 3의 프로그램이 실행 중인지, 명령 끝의 이름이 `CAMERA`와 맞는지 보세요. `front`이면 `camera_front`, `top`이면 `camera_top`입니다. 찾지 못한 이름은 터미널 1의 마지막 줄에 나옵니다. 그런 줄이 없으면 터미널 2의 프로그램이 실행 중인지 보세요. |
| 점이 없는데 **Status → Topic**의 수는 커집니다. | `--roll`을 빠뜨렸거나 반 바퀴를 더하지 않았습니다. 카메라가 위를 본다고 알려 주어서 점이 모두 그림 밖의 공중에 그려집니다. |
| 책상이 여러 가지 색이거나, 점이 파란 막대에서 크게 벗어나 있습니다. | 터미널 3의 명령에 적은 수가 다릅니다. `front`이면 `--y -0.6 --z 0.6 --roll 3.927`, `top`이면 `--z 0.8 --roll 3.1416`입니다. 방향이 틀리면 멀리 있는 점일수록 높이가 더 틀립니다. |
| 2절에서 계산한 x가 −0.075m입니다. | 9단원의 초점 거리 240으로 나눴습니다. 이 사진에서는 120입니다. |
| 5절에서 책상이 빨간색 그대로입니다. | 터미널 3의 프로그램을 `Ctrl+C`로 끝내지 않고 새 명령을 입력했습니다. 끝내고 다시 입력하세요. `translation` 줄이 새로 나왔다면 셋째 수가 0.610000인지 보세요. |
| 5절에서 책상이 격자보다 훨씬 아래로 내려갔습니다. | `--z 0,61`처럼 쉼표로 적으면 오류 없이 0으로 여깁니다. `0.61`로 적으세요. |
| 6절에서 **Status → Topic**의 수가 계속 커지고, **Topic**의 목록에 `/camera/top/points`가 없습니다. | `CAMERA`를 고치고 저장하지 않았거나, 저장소의 `points.py`를 실행했습니다. 저장한 뒤 `logs/points.py`를 실행하고 목록을 다시 여세요. |
| 6절에서 토픽의 이름을 직접 입력했더니 점이 모두 사라졌습니다. | 철자가 다릅니다. 틀려도 창은 **Ok**라고 합니다. 화살표로 여는 목록에서 <code>/camera/top/<wbr>points</code>를 고르세요. 목록에는 틀리게 적은 이름도 함께 나옵니다. |
| `NameError: name 'top' is not defined` | 따옴표가 빠졌습니다. `CAMERA = "top"`으로 적으세요. |
| `ValueError: The camera "tpo" does not exist.` | 이름의 철자가 다릅니다. `points ready`가 나온 뒤에 이 오류로 끝나므로, 창에는 옛 점이 남아 있습니다. |
| 막대를 다시 실행하거나 창의 **Reset**을 클릭했더니 점이 모두 사라졌습니다. | 창이 한 번만 들은 자리를 지웠습니다. 카메라의 자리도 그 가운데 하나입니다. **RobotModel**이 빨간색이 될 때도 많습니다. 4단원에서처럼 RViz2도 다시 실행하세요. 터미널 2와 3은 그대로 둡니다. 6절까지 했다면 **Topic**을 다시 고르세요. |
| 시점을 돌릴 때 창이 뚝뚝 끊깁니다. | 그릴 점이 많아서 컴퓨터가 바쁩니다. 창을 작게 줄이세요. 그래도 끊기면 `points.py`의 복사본에서 `PERIOD`를 `1.0`으로 고쳐, 점을 1초에 한 번만 보내게 하세요. |

## 확인하고 넘어가기

1. 카메라 `top`으로 83번 줄의 맨 왼쪽, 0번 픽셀에 찍힌 책상을 재면 깊이는 0.800m보다 클까요?
2. 친구가 `desk.xml`의 왼쪽 블록을 다른 높이의 블록으로 바꿔 책상에 놓았더니, 4절의 창에서 윗면이 초록색이 됐습니다. 블록의 높이는 몇 cm이고, `size`의 셋째 수는 얼마일까요? (MuJoCo 과정 3단원)
3. 카메라가 오른쪽으로 3cm 더 간 곳에 있다고 알려 주면(`--x 0.03`) 책상의 색도 바뀔까요? 점으로 그린 막대는 어디에 보일까요? (9단원)
4. 4절의 책상은 카메라에서 멀수록 점이 듬성듬성합니다. 까닭은 무엇일까요?

<details>
<summary>답</summary>

1. 같습니다. 깊이는 카메라가 보는 방향, 즉 곧게 아래로 잽니다. 비스듬한 시선의 길이는 더 길지만 깊이는 책상 어디에서나 0.800m입니다. `depth.py`의 복사본에서 `depth[83][56]`을 `depth[83][0]`으로 고쳐 확인할 수 있습니다.
2. 높이는 2cm이고 셋째 수는 반길이인 0.01입니다.
3. 색은 그대로입니다. 높이는 맞게 알려 주었기 때문입니다. 모든 점이 오른쪽으로 3cm 옮겨 가서, 분홍색 점의 막대가 파란 막대의 오른쪽에 떨어져 보입니다.
4. 시선은 부채처럼 벌어지므로, 멀리 갈수록 이웃한 시선의 사이가 넓어집니다. 먼 곳일수록 책상을 더 비스듬히 보아서 점의 사이는 더 벌어집니다.

</details>

이제 깊이를 Point Cloud로 바꾸고, 창에서 높이를 읽을 수 있습니다.

## 더 해 보기

건너뛰어도 됩니다. 6절을 마친 창과 터미널을 그대로 두고 시작합니다.

**높이를 숫자로 읽기** · 색을 가려내기 어렵거나 숫자가 필요할 때 씁니다. **Publish Point**를 클릭한 뒤, 그림 칸은 클릭하지 말고 포인터만 블록의 윗면에 올리세요. 창의 맨 아랫줄에서 셋째 수가 높이(m)입니다(6단원). 왼쪽 블록에서는 0.03쯤, 오른쪽 블록에서는 0.04쯤입니다. 실제보다 5mm쯤 크게 나올 때도 있습니다. 창은 점마다 폭 5mm의 작은 네모를 그리고, 포인터는 그 네모의 겉면을 재기 때문입니다. 다 봤으면 **Move Camera**를 클릭하세요.

**방향을 틀리게 알려 주기** · 자리 대신 방향이 3도쯤(0.05rad) 틀리면 책상은 이번에도 한 가지 색일까요? 예상한 뒤, 터미널 3의 명령에서 `3.1416`을 `3.1916`으로 고쳐 다시 실행하세요.

뒤쪽 끝으로 갈수록 노랑을 지나 초록이 됩니다. 자리가 틀리면 모든 높이가 똑같이 틀리지만, 방향이 틀리면 곳마다 다르게 틀립니다. 여기에서는 카메라 바로 밑에서 앞뒤로 멀어질수록 더 틀리고, 왼쪽과 오른쪽으로는 달라지지 않습니다. 앞쪽은 0cm보다 낮아졌지만 그런 점도 빨강이라 드러나지 않습니다. `3.1416`으로 되돌려 다시 실행하세요.

**PointCloud2를 손으로 더하기** · 내 로봇의 점을 처음 띄울 때는 `points.rviz`가 없습니다. 손으로 더하면 어떻게 보일까요? **Add** → **By topic**에서 `/points` 앞의 작은 삼각형을 클릭하고, 그 아래의 **PointCloud2** → **OK**를 클릭합니다. 그다음 먼저 있던 **PointCloud2**를 접고 체크를 끕니다.

책상이 흰 종이 한 장이 되어 블록을 가려낼 수 없습니다. 목록 맨 끝의 새 **PointCloud2**를 펼치면 까닭이 있습니다. 색을 정하는 **Color Transformer**가 `Intensity`, 즉 점마다 함께 온 빛의 세기를 색으로 나타내는 설정인데, 우리 점에는 그런 값이 없습니다. `Intensity`를 클릭하고 오른쪽 끝의 화살표로 목록을 열어 `AxisColor`를 고르세요. 높이에 따라 색이 생기지만 두 블록이 비슷한 주황색입니다. 책상부터 받침대의 윗면까지 색을 나누기 때문입니다. **Autocompute Value Bounds**의 체크를 끄고, 0.37쯤인 **Max Value**를 `0.05`로 고치면 4절의 색이 됩니다. 다 봤으면 네 터미널의 프로그램을 끝내세요.

## 이 과정과 이 저장소

이 저장소의 로봇팔 프로젝트에서는 지나간 에피소드(책상 정리 한 번)를 녹화해 두었다가 RViz2로 다시 봅니다. [로봇팔이 상자를 나르는 순간의 창](https://github.com/Kwangseok-Won/robo-cleaner/blob/4850ddfc19a79d37a41a5e6412e2616892f5fbd3/docs/img/rviz_bin8_carry.png)을 열어 보세요. 처음 보는 표시 항목은 없습니다. 목록에 적힌 이름은 7단원의 **Bar**처럼 새로 붙인 것입니다.

| 창에 보이는 것 | 표시 항목 | 단원 |
| --- | --- | --- |
| 왼쪽 위의 사진 | **Image** | 8 |
| 관절을 이은 노란 선, 손끝이 지나온 하늘색 길, 위쪽의 글자, 수납장의 네모와 번호 | **MarkerArray** | 5 |
| 책상 높이에 놓은 격자 | **Grid** | 1 |
| 카메라와 손끝의 축. 그림에서는 꺼 두었음 | **TF** | 3 |

기준 프레임은 `world`입니다(3단원).

이 창은 지금 쓰는 터미널에서 열 수 있습니다. 녹화한 파일과 창의 설정 파일은 자습서와 다른 브랜치인 `main`에 있습니다. 첫 명령은 그 브랜치의 기록을 내려받습니다. 지금 있는 파일은 바뀌지 않습니다. 나머지 두 명령은 그 기록에서 파일을 하나씩 꺼내 `logs/`에 둡니다. `4850ddf`는 두 파일이 저장소에 들어간 때를 가리키는 번호이고, `>`는 앞 명령의 출력을 파일에 적습니다.

**터미널 3**

```bash
git fetch origin main
```

```bash
git show 4850ddf:docker/demo/bin8.mcap > logs/bin8.mcap
```

```bash
git show 4850ddf:docker/demo/bin8.rviz > logs/bin8.rviz
```

**터미널 1**

```bash
rviz2 -d logs/bin8.rviz --ros-args -p use_sim_time:=true
```

창이 열리면 녹화한 메시지를 절반 속도로 다시 보냅니다.

**터미널 2**

```bash
ros2 bag play logs/bin8.mcap --rate 0.5
```

로봇팔이 17초쯤에 걸쳐 상자 하나를 수납장으로 나릅니다. 터미널 2에서 `Space`를 누르면 멈추고, 다시 누르면 이어집니다. 멈춘 동안 목록 맨 끝의 **Camera and gripper frames**를 켜고, 그림 칸에서 휠을 아래로 여섯 번쯤 굴려 보세요. 책상 위 높은 곳에 카메라의 축이, 노란 선의 끝에 손끝의 축이 보입니다. 이 창에서도 RViz2는 들은 것을 그리기만 합니다. 다 봤으면 터미널 1에서 `Ctrl+C`를 누르세요.

## 다음에 읽을 과정

RViz2 과정은 여기까지입니다. 다음은 [00 · Gazebo 처음부터](../00-gazebo/README.md)입니다. 지금까지 쓴 막대를 다른 시뮬레이터로 옮깁니다. 그다음 [00 · MuJoCo, ROS 2, Gazebo 함께 쓰기](../00-together/README.md)의 마지막 단원에서는 두 시뮬레이터의 막대를 RViz2의 창 하나에 겹쳐 그립니다. 7단원 다음에 이 두 과정을 먼저 마쳤다면 아래의 05 선택 실습으로 가세요.

[05 선택 실습 · 사진 속 파란 블록은 책상 어디에 있을까?](../05-camera/README.md)는 지금 읽어도 됩니다. 5절 끝에서 말한 계산을 이 저장소의 책상으로 합니다. 그 글에서는 시선을 광선, 카메라가 보는 방향을 광축, `fovy`에 적은 각도를 화각, 사진의 픽셀 수를 해상도라고도 합니다. 투영은 물체의 자리에서 픽셀을 구하는 계산이고, `uv`는 픽셀의 가로 번호와 세로 번호, `tan`은 사인을 코사인으로 나눈 값입니다.

**이 과정에서 다루지 않은 것** · 다음 과정에는 필요하지 않습니다. 하고 싶은 일이 생기면 읽으세요.

| 하고 싶은 일 | 읽을 곳 |
| --- | --- |
| 파일에 담긴 모양(메시)을 도형으로 그리기 | [Mesh Resource](https://docs.ros.org/en/lyrical/Developer-Tools/Visualization/RViz/Marker-Display-types/Marker-Display-types.html#mesh-resource-mesh-resource-10) |
| C++로 표시 항목 만들기 | [Building a Custom RViz Display](https://docs.ros.org/en/lyrical/Developer-Tools/Visualization/RViz/RViz-Custom-Display/RViz-Custom-Display.html) |
| 바퀴 로봇의 레이저 센서, 지도, 길을 그리기 | [Built-in Display Types](https://docs.ros.org/en/lyrical/Developer-Tools/Visualization/RViz/RViz-User-Guide/RViz-User-Guide.html#built-in-display-types)의 LaserScan, Map, Path, Odometry. **By topic**으로 똑같이 더합니다. |
| 다른 컴퓨터에서 RViz2로 보기 | [Improved Dynamic Discovery](https://docs.ros.org/en/lyrical/Developer-Tools/Launch/Improved-Dynamic-Discovery.html). `ros.sh`는 이 컴퓨터의 프로그램끼리만 듣게 해 두었습니다. |
| 내 프로그램의 토픽을 녹화하기 | [ros2 bag](https://docs.ros.org/en/lyrical/ROS-Framework/interfaces/Working-with-interfaces/Recording-And-Playing-Back-Data/Recording-And-Playing-Back-Data.html) |
| 값이 달라진 모습을 곡선으로 보기 | [PlotJuggler](https://plotjuggler.io/) |
| 지나간 일을 웹 브라우저에서 다시 보기 | [Foxglove](https://docs.ros.org/en/lyrical/Integrations-and-related/Related-Projects/Visualizing-ROS-2-Data-With-Foxglove.html) |

마지막으로 하나를 예상해 보세요. 다음 과정에서는 MuJoCo 과정 1단원에서 공중에 떠 있던 공을 Gazebo의 파일에 넣습니다. `<freejoint/>` 같은 줄은 이번에도 없습니다. 공은 떠 있을까요, 떨어질까요? 예상을 적어 두고 [Gazebo 처음부터](../00-gazebo/README.md)의 1단원에서 확인하세요.
