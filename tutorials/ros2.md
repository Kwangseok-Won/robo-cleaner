# ROS 2 준비 · Ubuntu에서 ROS 2, Gazebo, RViz2 실행하기

[자습서 목차](README.md) · [ROS 2 처음부터](00-ros2/README.md) · [RViz2 처음부터](00-rviz/README.md) · [Gazebo 처음부터](00-gazebo/README.md) · [06 Gazebo](06-gazebo/README.md) · [07 RViz2](07-rviz/README.md) · [08 두 도구 연결](08-bridge/README.md)

**진자가 움직일 때 누가 무엇을 계산할까요?** Gazebo 서버가 관절각을 계산합니다.
ROS 2의 `robot_state_publisher`가 로봇의 치수와 관절각을 받아 각 부품의 위치와 방향을 구합니다.
RViz2가 이 좌표와 로봇 모양을 화면에 그립니다. 6장과 7장에서는 한쪽씩 실행하고 8장에서 연결합니다.

| 하고 싶은 일 | 필요한 환경 |
| --- | --- |
| 진자의 중력과 토크를 직접 계산하기 | [5장](05-dynamics/README.md)의 uv와 MuJoCo만 있으면 됩니다. |
| Gazebo 서버 실행, 관절각과 좌표 측정 | Ubuntu 26.04, ROS 2 Lyrical, Gazebo Jetty. 터미널만으로 가능합니다. |
| Gazebo의 3D 화면이나 RViz2 보기 | 같은 환경에 데스크톱과 OpenGL이 필요합니다. Windows에서는 WSL 2의 WSLg를 쓸 수 있습니다. |

## 1. 내 환경 확인하기

모든 명령은 **같은 Ubuntu 안에서** 실행합니다. Windows에서는 WSL의 Ubuntu 터미널을 엽니다.
[저장소의 기본 Docker 이미지](../docker/README.md)는 MuJoCo와 ROS 2 기본 패키지를 제공합니다.
`ros_gz`와 RViz2를 쓰는 아래 실습은 별도로 준비합니다. NVIDIA GPU나 CUDA는 필요 없습니다.

```bash
grep -E '^(VERSION_ID|VERSION_CODENAME)=' /etc/os-release
locale charmap
ls /opt/ros
```

`26.04`, `resolute`와 `UTF-8`을 확인합니다. ROS 2를 처음 설치할 때는 `/opt/ros`가 없어도 됩니다.
Ubuntu 24.04에서는 [Jazzy와 Harmonic](https://gazebosim.org/docs/jetty/ros_installation/)이 기본 조합입니다.
여기서는 Lyrical과 Jetty를 기준으로 합니다. 다른 Ubuntu 버전에 `resolute` 패키지 저장소를 등록하지 마세요.

## 2. 패키지 설치하기

이미 `/opt/ros/lyrical/setup.bash`가 있고 `apt-cache policy ros-lyrical-ros-base`에 설치 후보가 보이면
아래의 **실습 패키지 설치**로 넘어갑니다.

**처음 설치할 때**는 [ROS 2 공식 설치 안내](https://docs.ros.org/en/lyrical/Get-Started/Installation/Ubuntu-Install-Debs.html)에서
UTF-8과 Ubuntu 업데이트 상태를 확인합니다. 다음 명령은 Ubuntu 26.04에서 Universe를 켜고
ROS의 공식 저장소와 서명 키를 등록합니다. 한 줄씩 실행해 오류가 없을 때만 다음 줄로 넘어갑니다.

```bash
sudo apt update
sudo apt install software-properties-common curl
sudo add-apt-repository universe
releases=https://github.com/ros-infrastructure/ros-apt-source/releases
version=$(curl -fsSL -o /dev/null -w '%{url_effective}' "$releases/latest" | awk -F/ '{print $NF}')
echo "$version"
deb=$(mktemp --suffix=.deb)
curl -fL "$releases/download/$version/ros2-apt-source_${version}.resolute_all.deb" -o "$deb" && sudo dpkg -i "$deb"
```

**실습 패키지 설치** · `ros-lyrical-ros-gz`가 함께 동작하는 Gazebo 라이브러리와 브리지를 가져옵니다.
`tf2-ros`는 좌표 변환을 읽는 명령을, `tf2-ros-py`는 파이썬에서 사용할 모듈을 제공합니다.

```bash
sudo apt update
sudo apt install ros-lyrical-ros-base ros-lyrical-ros-gz ros-lyrical-rviz2 \
  ros-lyrical-robot-state-publisher ros-lyrical-joint-state-publisher-gui \
  ros-lyrical-tf2-ros ros-lyrical-tf2-ros-py
```

## 3. 새 터미널마다 준비하기

저장소 루트에서 새 Bash를 열고 아래 명령을 실행합니다. 모든 터미널에서 같은 값을 씁니다.
`source`는 현재 셸에 실행 파일과 라이브러리의 위치를 알려 줍니다. 도메인 번호를 42로 맞추고
ROS 2가 같은 컴퓨터 안에서 상대를 찾도록 설정합니다. 다른 실습과 번호가 겹치면 함께 바꿉니다.
입문 과정의 `source tutorials/00-ros2/ros.sh`와 `source tutorials/00-gazebo/gz.sh`는 아래의 처음 두 줄을
대신합니다. 한 터미널에는 하나만 실행하면 됩니다.

```bash
source /opt/ros/lyrical/setup.bash
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
echo "$ROS_DISTRO"
gz sim --versions
ros2 pkg prefix ros_gz_bridge
ros2 pkg prefix rviz2
/usr/bin/python3 -c "import rclpy, tf2_ros; print('ROS Python OK')"
```

순서대로 `lyrical`, Gazebo Sim `10` 계열 버전, 패키지 두 개의 설치 경로와 `ROS Python OK`를 확인합니다.
ROS 2의 파이썬 모듈은 Ubuntu의 `/usr/bin/python3`에 맞춰 빌드됩니다. 1–5장에서 쓴 가상 환경을
활성화했다면 새 터미널을 여세요. 6장에서 5장의 MuJoCo 코드를 다시 실행할 때만
별도 터미널에서 `uv run`을 사용합니다.

Gazebo Transport에는 별도의 통신 구역(`GZ_PARTITION`)이 있습니다. 기본값은 호스트와 사용자에 따라
정해집니다. 값을 직접 지정했다면 Gazebo 서버, `gz topic`, 브리지가 같은 값을 쓰는지 확인하세요.

## 4. 화면을 열 수 있는지 확인하기

```bash
echo "DISPLAY=$DISPLAY WAYLAND_DISPLAY=$WAYLAND_DISPLAY"
```

둘 다 비어 있으면 먼저 [6장의 서버 모드](06-gazebo/README.md)와 [8장의 자동 검사](08-bridge/README.md)를
실행해 보세요. WSL 2에서는 Windows PowerShell에서 `wsl --version`으로 WSLg를 확인합니다.
[Microsoft의 Linux GUI 앱 안내](https://learn.microsoft.com/windows/wsl/tutorials/gui-apps)를 따라
WSL을 업데이트한 뒤 새 터미널을 엽니다. 실행 중인 WSL을 종료하기 전에는 작업을 저장하세요.

WSL 2에서 RViz2가 `Unable to create the rendering window`로 끝나면 같은 터미널에서 `export QT_QPA_PLATFORM=xcb`를
실행하고 다시 여세요. RViz2는 창을 여는 두 방식 X11과 Wayland 가운데 X11로만 그리는데, WSL 2에서는 X11(`xcb`)을 쓰도록 정해 주어야 합니다. 입문 과정의 `ros.sh`와
`gz.sh`는 이 값을 미리 정해 두므로 따로 입력하지 않아도 됩니다.

창은 열리는데 OpenGL 오류가 난다면 같은 터미널에서 `export LIBGL_ALWAYS_SOFTWARE=1`을 실행하고
그 창을 다시 띄워 보세요. CPU로 그려 느릴 수 있습니다. `unset LIBGL_ALWAYS_SOFTWARE`로 되돌립니다.

**시작할 곳** · ROS 2가 처음이면 [ROS 2 처음부터](00-ros2/README.md), RViz2가 처음이면 [RViz2 처음부터](00-rviz/README.md), Gazebo가 처음이면 [Gazebo 처음부터](00-gazebo/README.md)로 가세요.
모두 써 보았다면 [6장](06-gazebo/README.md)에서 서버 하나만 켜고 진자를 움직여 보세요.
토픽과 좌표계를 알고 RViz2만 짧게 훑으려면 [7장](07-rviz/README.md)부터 시작해도 됩니다.
각 장을 마칠 때는 실행 중인 명령을 `Ctrl+C`로 끝내고 창을 닫으세요.
