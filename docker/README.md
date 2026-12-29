# Docker로 ROS 2와 MuJoCo 실행하기

저장소를 받은 사람이 자기 컴퓨터에서 실행하는 환경입니다. 호스트에는 Git과 Docker만 준비하세요. 처음 빌드할 때 ROS 2, Python, uv, MuJoCo와 SO-101 모델을 내려받습니다. 원본 WSL이나 개인 이미지 `python-book-ros:lyrical-sys`에 접근할 필요가 없습니다.

## 1. 준비

- **Windows**에서 [WSL 2](https://learn.microsoft.com/windows/wsl/install)와 [Docker Desktop](https://docs.docker.com/desktop/features/wsl/)을 설치합니다. Linux 컨테이너 모드에서 Settings → Resources → WSL Integration으로 들어가 사용하는 Ubuntu 배포판을 켭니다. 이후 명령은 Ubuntu 터미널에서 실행하세요. 저장소는 WSL 홈 디렉터리 아래에 두는 편이 빠릅니다.
- **Linux**에서는 [Docker Engine](https://docs.docker.com/engine/install/)과 BuildKit을 사용합니다. 일반 사용자 권한으로 Docker를 실행할 수 있어야 합니다.
- `docker version`에서 Client와 Server가 모두 표시되는지 확인하세요. 검증한 플랫폼은 Linux x86-64입니다. GUI와 GPU는 필요 없습니다.

## 2. 처음 실행

### 방법 A · 미리 빌드된 이미지로 시작하기

Linux x86-64용 [v1 릴리스](https://github.com/Kwangseok-Won/robo-cleaner/releases/tag/docker-lyrical-v1)에서 `robo-cleaner-lyrical.tar.gz`와 `robo-cleaner-lyrical.tar.gz.sha256`을 같은 폴더에 저장합니다. 압축 파일은 약 585 MiB입니다. 아래 명령을 그 폴더에서 순서대로 실행하세요. 해시가 일치해야 다음 단계로 넘어갑니다. `docker load`는 기존에 같은 이름과 태그가 있으면 새 이미지에 태그를 연결합니다.

```bash
sha256sum -c robo-cleaner-lyrical.tar.gz.sha256 &&
docker load -i robo-cleaner-lyrical.tar.gz &&
docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
```

위 검사는 소스 저장소가 없어도 동작합니다. 이어서 코드를 수정하려면 아래 명령으로 같은 버전의 저장소를 받으세요. 이미 설치한 이미지를 재사용합니다. v1 이미지에는 자습서(tutorial) 환경이 없습니다. 자습서는 [4절](#4-자습서-실행)의 순서로 실행합니다.

### 방법 B · 저장소 코드로 시작하기

이미 배포 태그 `docker-lyrical-v1`을 받았다면 저장소 루트에서 마지막 명령만 실행하세요. 아래 명령은 배포 태그를 새로 받습니다. 작업 내용을 커밋할 때는 먼저 작업 브랜치를 만드세요.

```bash
git clone --branch docker-lyrical-v1 https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
bash scripts/docker.sh check
```

로컬에 `robo-cleaner:lyrical` 이미지가 없으면 먼저 빌드합니다. 네트워크 연결과 디스크 여유 공간이 필요합니다. 검사는 컨테이너의 외부 네트워크를 끈 상태에서 진행합니다.

**마지막 줄에 `PASS ROS 2 + MuJoCo`가 나오면 준비가 끝났습니다.** 검사에서는 ROS 2 패키지 5개를 찾고 임시 노드를 생성합니다. 이어서 프로젝트 CLI, 판정 테스트 9개, Ruff, SO-101 파일 검증, Scene 검사(`5 0.5` 및 PASS 31개), 화면 없는 PNG 렌더링을 실행합니다. `empty prefix` 경고는 현재 Scene의 알려진 경고입니다. 실제 물건 정리 테스트와 CUDA 가속은 검증 범위에 포함되지 않습니다.

현재 `main`에서 6–7일차 검사까지 실행하려면 배포 태그 대신 `main`의 저장소 루트에서 아래 명령을 실행하세요. 기존 로컬 이미지의 같은 태그를 새 빌드에 연결합니다. [도달 거리와 한 블록 집기](../docs/mechanism.md), [구동](../docs/drive.md), [카메라](../docs/sensors.md) 검사도 네트워크 없이 실행됩니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
```

## 3. 코드 작업과 그림 저장

```bash
bash scripts/docker.sh
```

컨테이너의 `/src`에서 아래 예를 실행합니다. `exit`를 입력하면 셸이 닫히고 컨테이너는 삭제됩니다.

```bash
python3 -c "import rclpy; print(rclpy.__file__)"
ros2 pkg prefix robot_state_publisher
uv run --locked python -V
uv run --locked pytest -q tests
uv run --locked python scripts/render_scene.py --out logs/desk.png
exit
```

- `python3`는 Ubuntu의 Python 3.14와 ROS 2 Lyrical을 사용합니다. NumPy와 SciPy도 설치합니다.
- `uv run --locked`는 프로젝트의 Python 3.15와 MuJoCo 4.1.0을 사용합니다. [uv 실행 파일](uv)이 ROS용 `PYTHONPATH`를 제거해 서로 다른 Python의 패키지가 섞이지 않게 합니다.
- 저장소가 `/src`에 **읽기·쓰기**로 연결됩니다. `logs/desk.png`와 코드 수정은 호스트에 남습니다. `/tmp`와 컨테이너 내부의 패키지 변경은 사라집니다.
- 프로젝트 가상 환경은 이미지의 `/opt/robo-cleaner` 아래에 있습니다. `/src/.menagerie`는 이미지에서 채운 임시 볼륨입니다. 호스트의 가상 환경과 모델을 설치하거나 덮어쓸 필요가 없습니다.
- 컨테이너 안에서 외부 네트워크나 다른 컴퓨터의 ROS 노드에 연결할 수 없습니다. 호스트의 포트, GPU, Docker 소켓을 컨테이너에 전달하지 않습니다.

셸을 열지 않고 호스트에서 명령 하나만 실행할 수도 있습니다.

```bash
bash scripts/docker.sh uv run --locked python scripts/check_scene.py
```

## 4. 자습서 실행

[MuJoCo 자습서](../tutorials/README.md)의 CPU 실습을 컨테이너에서 실행합니다. 배포 태그 `docker-lyrical-v1`의 저장소에는 자습서 파일이 없습니다. v1 이미지에도 자습서 환경이 없습니다. 방법 B로 배포 태그를 받았다면 [자습서 브랜치](../tutorials/README.md#자습서-브랜치-받기)를 별도 폴더에 받아 그 폴더로 이동합니다. 그다음 아래 명령으로 이미지를 새로 빌드하고 검사합니다. 자습서 환경이 추가되어 이미지는 v1보다 약 1 GB 커집니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
bash scripts/docker.sh sh tutorials/check.sh
```

**`PASS 00`, `PASS 01`, `PASS model`, `PASS control`, `PASS 02`, `PASS 03`, `PASS 04`, `PASS 05`, `PASS camera`가 모두 나오면 통과입니다.** 출력되는 수치는 같은 컴퓨터의 호스트에서 실행한 결과와 같습니다. 2장의 `world_steps/s`는 측정값이라 실행할 때마다 달라집니다.

- 호스트에서 쓰는 명령 앞에 `bash scripts/docker.sh`를 붙입니다. 한 장만 확인할 때는 `bash scripts/docker.sh sh tutorials/check.sh 03`처럼 번호를 붙입니다. `bash scripts/docker.sh`로 연 셸에서는 [자습서](../tutorials/README.md)의 `uv run` 명령을 그대로 입력합니다.
- `<<'PY'`로 코드를 넘기는 명령은 `bash scripts/docker.sh`로 연 셸에서 입력합니다. `bash scripts/docker.sh`를 앞에 붙이면 코드가 컨테이너에 전달되지 않아 아무것도 출력되지 않습니다.
- `MUJOCO_GL=egl`은 이미지에 설정되어 있으므로 명령에서 뺍니다. 그림은 `--out logs/robo-cleaner.png`처럼 저장소 안에 저장합니다. 컨테이너의 `/tmp`는 컨테이너와 함께 사라집니다.
- 컨테이너에는 화면이 연결되지 않습니다. `mujoco.viewer`처럼 창을 여는 명령은 Docker 밖에서 실행합니다.
- 이미지에는 uv 프로젝트 세 개의 가상 환경이 따로 들어 있습니다. 프로젝트와 버전은 [자습서의 표](../tutorials/README.md#다음-장-준비)와 같습니다. [uv 실행 파일](uv)이 `--project`와 `--directory` 값 또는 현재 디렉터리에서 가장 가까운 `pyproject.toml`을 보고 환경을 고릅니다. `uv run tutorials/02-warp/batch.py`처럼 스크립트 경로로 실행하면 스크립트가 있는 디렉터리부터 찾습니다. 프로젝트 밖에서는 uv의 기본 동작을 그대로 둡니다. 환경은 이미지에 준비되어 있으므로 자습서 준비 단계의 `uv sync`는 건너뜁니다.
- `tutorials/` 환경의 Python 3.14는 uv가 따로 내려받은 것입니다. ROS가 쓰는 Ubuntu의 Python 3.14와 섞이지 않습니다.
- 전체 검사는 4코어 가상 머신에서 1분에서 1분 30초쯤 걸렸습니다. 대부분은 2장에서 Warp가 CPU용 커널(kernel)을 컴파일하는 시간입니다. 컴파일 결과는 컨테이너의 홈 디렉터리에 저장되고 컨테이너와 함께 사라집니다. 2장을 여러 번 실행할 때는 셸을 열어 둔 채 반복합니다. 같은 셸에서 2장을 다시 실행하면 약 4초가 걸렸습니다.
- [ROS 2 입문 과정](../tutorials/00-ros2/README.md)은 5단원의 액션과 7단원의 RViz2 창을 빼고 컨테이너에서 실행할 수 있습니다. `bash scripts/docker.sh bash tutorials/00-ros2/run.sh --check`의 마지막 줄이 `PASS nodes`이면 통과입니다.
- Gazebo와 RViz2는 이미지에 없습니다. [RViz2 입문 과정](../tutorials/00-rviz/README.md), [Gazebo 입문 과정](../tutorials/00-gazebo/README.md)과 6–8장은 [ROS 2 환경 준비](../tutorials/ros2.md)에 따라 Ubuntu에 설치해 실습합니다. [세 프로그램을 함께 쓰는 과정](../tutorials/00-together/README.md)도 마찬가지입니다.
- GPU와 CUDA는 검증 범위에 포함되지 않습니다. 실행 스크립트가 GPU를 컨테이너에 전달하지 않으므로 `sh tutorials/check.sh cuda`는 오류로 끝납니다. GPU 실습은 [2장의 안내](../tutorials/02-warp/README.md)대로 Docker 밖에서 진행합니다.
- 저장소를 연결하지 않고 이미지에 포함된 코드로 확인하려면 `docker run --rm --network none robo-cleaner:lyrical sh tutorials/check.sh`를 실행합니다.

## 5. 업데이트와 오프라인 전달

코드 변경은 다음 실행에 반영됩니다. 저장소 루트, `tutorials/`, `tutorials/04-robotics/` 중 한 곳의 `uv.lock`, `pyproject.toml`, `.python-version`이나 모델 버전 또는 Docker 설정을 바꾼 뒤에는 인터넷에 연결해 다시 빌드합니다. 실행 중에는 uv 자동 동기화와 네트워크를 끕니다.

```bash
bash scripts/docker.sh build
bash scripts/docker.sh check
```

같은 CPU 아키텍처의 다른 컴퓨터에 이미지를 전달하려면 빌드한 쪽에서 다음을 실행하세요. 압축 파일은 Git 저장소 밖에 둡니다.

```bash
docker image save robo-cleaner:lyrical | gzip > ../robo-cleaner-lyrical.tar.gz
(cd .. && sha256sum robo-cleaner-lyrical.tar.gz > robo-cleaner-lyrical.tar.gz.sha256)
```

받는 쪽에서는 신뢰할 수 있는 배포처의 압축 파일과 체크섬을 같은 폴더에 두고 실행합니다. `docker load`는 같은 태그가 있다면 해당 태그를 불러온 이미지로 바꿉니다.

```bash
sha256sum -c robo-cleaner-lyrical.tar.gz.sha256
docker load -i robo-cleaner-lyrical.tar.gz
docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
```

위 마지막 명령은 저장소를 연결하지 않고 이미지에 포함된 코드로 검사합니다. 직접 수정할 때는 같은 버전의 저장소에서 `bash scripts/docker.sh`를 실행하세요.

## 문제 해결

| 증상 | 확인할 내용 |
| --- | --- |
| Docker 데몬에 연결할 수 없음 | Docker Desktop 또는 Docker Engine이 실행 중인지, 현재 배포판의 WSL Integration이 켜졌는지 확인합니다. |
| 빌드 중 인증서 오류 | 조직에서 배포한 신뢰 가능한 PEM 인증서 묶음 경로를 `SSL_CERT_FILE`로 지정하고 다시 빌드합니다. 스크립트는 Python 설치 단계에 이 파일을 BuildKit secret으로 전달합니다. 이미지 가져오기 오류는 Docker 데몬의 인증서 설정을 확인하세요. |
| 검사가 해시 목록과 `Run scripts/docker.sh build on the host.`를 출력하고 끝남 | 이미지를 만든 파일과 체크아웃의 파일이 다릅니다. 비교하는 파일은 [목록](inputs.list)에 있습니다. uv 설정 파일과 Docker 파일입니다. v1 이미지를 이 버전의 저장소에 쓸 때도 나타납니다. `bash scripts/docker.sh build` 후 다시 검사합니다. |
| 자습서에서 `Using incompatible environment` 경고와 `ModuleNotFoundError` | 자습서 환경이 없는 v1 이미지입니다. `bash scripts/docker.sh build`로 이 버전의 이미지를 빌드합니다. |
| `uv: the image has no environment for the project` | 이미지를 빌드할 때 준비하지 않은 uv 프로젝트입니다. 새 프로젝트는 [빌드 허용 목록](Dockerfile.dockerignore), [준비 스크립트](prepare.sh), [비교 목록](inputs.list)에 추가한 뒤 다시 빌드합니다. 저장소를 `/src` 밖의 경로에 연결했을 때도 나타납니다. 이때는 [실행 스크립트](../scripts/docker.sh)를 사용합니다. |
| 모델이 안 보임 | 저장소를 직접 `/src`에 연결하면 이미지 안의 모델이 가려집니다. 전용 볼륨을 연결하는 [실행 스크립트](../scripts/docker.sh)를 사용하세요. |
| `rclpy` 또는 `mujoco` 가져오기 실패 | ROS 코드는 `python3`, 시뮬레이션 코드는 `uv run --locked python`으로 실행하는지 확인하세요. |

## 구성 출처

[교재의 ROS 예제](https://github.com/Kwangseok-Won/python-book/blob/ef89393f254f7315fe31dcdd8f7fc12eabe488b8/examples/vol3/ros/Dockerfile)와 [이 저장소의 잠금 파일](../uv.lock)을 기준으로 재구성했습니다. [교재 코드 라이선스](LICENSE.python-book)를 동봉합니다. [Dockerfile](Dockerfile)은 ROS와 uv의 기반 이미지를 다이제스트로 고정합니다. Ubuntu와 ROS의 추가 패키지는 빌드 시점의 저장소에서 받으므로 동일한 바이너리가 필요하면 이미지를 저장해 전달하세요.
