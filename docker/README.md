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

위 검사는 소스 저장소가 없어도 동작합니다. 이어서 코드를 수정하려면 아래 명령으로 같은 버전의 저장소를 받으세요. 이미 설치한 이미지를 재사용합니다.

### 방법 B · 저장소 코드로 시작하기

이미 이 버전을 받았다면 저장소 루트에서 마지막 명령만 실행하세요. 아래 명령은 배포 태그를 새로 받습니다. 작업 내용을 커밋할 때는 먼저 작업 브랜치를 만드세요.

```bash
git clone --branch docker-lyrical-v1 https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
bash scripts/docker.sh check
```

로컬에 `robo-cleaner:lyrical` 이미지가 없으면 먼저 빌드합니다. 네트워크 연결과 디스크 여유 공간이 필요합니다. 검사는 컨테이너의 외부 네트워크를 끈 상태에서 진행합니다.

**마지막 줄에 `PASS ROS 2 + MuJoCo`가 나오면 준비가 끝났습니다.** 검사에서는 ROS 2 패키지 5개를 찾고 임시 노드를 생성합니다. 이어서 프로젝트 CLI, 판정 테스트 9개, Ruff, SO-101 파일 검증, 장면 검사(`5 0.5` 및 PASS 31개), 화면 없는 PNG 렌더링을 실행합니다. `empty prefix` 경고는 현재 장면의 알려진 경고입니다. 실제 물건 정리 시험과 CUDA 가속은 검증 범위에 포함되지 않습니다.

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

## 4. 업데이트와 오프라인 전달

코드 변경은 다음 실행에 반영됩니다. `uv.lock`, `pyproject.toml`, `.python-version`, 모델 버전 또는 Docker 설정을 바꾼 뒤에는 인터넷에 연결해 다시 빌드하세요. 실행 중에는 uv 자동 동기화와 네트워크를 끕니다.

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
| `inputs.sha256` 또는 해시 불일치 | 체크아웃과 이미지의 Python 설치 파일이 다릅니다. `bash scripts/docker.sh build` 후 다시 검사하세요. |
| 모델이 안 보임 | 저장소를 직접 `/src`에 연결하면 이미지 안의 모델이 가려집니다. 전용 볼륨을 연결하는 [실행 스크립트](../scripts/docker.sh)를 사용하세요. |
| `rclpy` 또는 `mujoco` 가져오기 실패 | ROS 코드는 `python3`, 시뮬레이션 코드는 `uv run --locked python`으로 실행하는지 확인하세요. |

## 구성 출처

[교재의 ROS 예제](https://github.com/playideas/python-book/blob/ef89393f254f7315fe31dcdd8f7fc12eabe488b8/examples/vol3/ros/Dockerfile)와 [이 저장소의 잠금 파일](../uv.lock)을 기준으로 재구성했습니다. [교재 코드 라이선스](LICENSE.python-book)를 동봉합니다. [Dockerfile](Dockerfile)은 ROS와 uv의 기반 이미지를 다이제스트로 고정합니다. Ubuntu와 ROS의 추가 패키지는 빌드 시점의 저장소에서 받으므로 동일한 바이너리가 필요하면 이미지를 저장해 전달하세요.
