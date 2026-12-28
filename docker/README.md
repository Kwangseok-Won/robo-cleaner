# Docker로 ROS 2와 MuJoCo 실행하기

저장소를 받은 사람이 자기 컴퓨터에서 실행하는 환경입니다. 호스트에는 Git과 Docker만 준비하세요. 처음 빌드할 때 ROS 2, Python, uv와 MuJoCo를 내려받습니다. 원본 WSL이나 개인 이미지 `python-book-ros:lyrical-sys`에 접근할 필요가 없습니다.

## 1. 준비

- **Windows**에서 [WSL 2](https://learn.microsoft.com/windows/wsl/install)와 [Docker Desktop](https://docs.docker.com/desktop/features/wsl/)을 설치합니다. Linux 컨테이너 모드에서 Settings → Resources → WSL Integration으로 들어가 사용하는 Ubuntu 배포판을 켭니다. 이후 명령은 Ubuntu 터미널에서 실행하세요. 저장소는 WSL 홈 디렉터리 아래에 두는 편이 빠릅니다.
- **Linux**에서는 [Docker Engine](https://docs.docker.com/engine/install/)과 BuildKit을 사용합니다. 일반 사용자 권한으로 Docker를 실행할 수 있어야 합니다.
- `docker version`에서 Client와 Server가 모두 표시되는지 확인하세요. 검증한 플랫폼은 Linux x86-64입니다. GUI와 GPU는 필요 없습니다.

## 2. 처음 실행

### 10일차까지의 코드로 실행하기

이미 `main`을 받았다면 저장소 루트에서 마지막 두 명령만 실행하세요. 처음 빌드할 때는 네트워크 연결과 디스크 여유 공간이 필요합니다.

```bash
git clone --branch main https://github.com/Kwangseok-Won/robo-cleaner.git
cd robo-cleaner
bash scripts/docker.sh build
bash scripts/docker.sh check
```

빌드하면 `robo-cleaner:lyrical` 태그가 새 이미지를 가리킵니다. 다른 버전의 이미지가 같은 태그를 쓰고 있었다면 다시 빌드하세요. 검사할 때는 컨테이너의 외부 네트워크를 끕니다.

**마지막 줄에 `PASS ROS 2 + MuJoCo`가 나오면 준비가 끝났습니다.** 검사에서는 ROS 2 패키지 5개를 찾고 임시 노드를 생성합니다. 이어서 [수납장에 넣기](../docs/pick_place.md), [두 상자 쌓기](../docs/stack_boxes.md), [손목 회전](../docs/wrist_place.md), [뒤집어 쌓기와 역굴리기](../docs/roll_stack.md), 통합 테스트를 실행합니다. 프로젝트 CLI, 단위 테스트, Ruff, Scene v0 검사(`5 0.5` 및 PASS 31개), 화면 없는 PNG 렌더링을 실행합니다. [도달 거리와 한 블록 집기](../docs/mechanism.md), [구동](../docs/drive.md), [카메라의 시야](../docs/sensors.md), [카메라로 찾아 집기](../docs/vision.md)도 검사합니다. `empty prefix` 경고는 현재 Scene의 알려진 경고입니다. 실제 물건 정리 테스트와 CUDA 가속은 검증 범위에 포함되지 않습니다.

### 배포 이미지 검증 · v3부터

[배포 목록](https://github.com/Kwangseok-Won/robo-cleaner/releases)에서 같은 태그의 파일 6개를 한 폴더에 받습니다. Linux x86-64 또는 WSL 2의 Bash에서 최신 GitHub CLI와 Docker를 사용합니다.

| 파일 | 확인할 내용 |
| --- | --- |
| `robo-cleaner-lyrical.tar.gz`와 `.tar.gz.sha256` | 이미지와 전송 중 파일 손상 여부 |
| `robo-cleaner-lyrical.cdx.json` | CycloneDX 소프트웨어 구성 명세서(SBOM) |
| `robo-cleaner-lyrical.trivy.json` | 검사 시점의 HIGH·CRITICAL 취약점과 해당 패키지 |
| `provenance.sigstore.json` | 압축 파일과 두 보고서를 빌드한 워크플로의 출처 증명 |
| `sbom.sigstore.json` | 같은 압축 파일에 연결한 SBOM 증명 |

`tag`를 내려받은 버전에 맞춥니다. 아래 검증에 성공하면 이미지를 불러와 네트워크 없이 실행합니다.

```bash
(
  set -e
  repo=Kwangseok-Won/robo-cleaner
  tag=docker-lyrical-v3
  policy=(--repo "$repo" --source-ref "refs/tags/$tag" --signer-workflow "$repo/.github/workflows/docker-release.yml")
  sha256sum -c robo-cleaner-lyrical.tar.gz.sha256
  for file in robo-cleaner-lyrical.{tar.gz,cdx.json,trivy.json}; do
    gh attestation verify "$file" "${policy[@]}" --bundle provenance.sigstore.json
  done
  gh attestation verify robo-cleaner-lyrical.tar.gz "${policy[@]}" \
    --bundle sbom.sigstore.json --predicate-type https://cyclonedx.org/bom
  docker load -i robo-cleaner-lyrical.tar.gz
  docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
)
```

- [GitHub CLI](https://cli.github.com/manual/gh_attestation_verify)는 신뢰 자료를 받을 때 네트워크를 사용할 수 있습니다. 오프라인 PC로 옮기기 전에 검증하세요.
- [배포 워크플로](../.github/workflows/docker-release.yml)는 테스트한 로컬 이미지에 [Trivy 검사](release_scan.sh)와 SBOM 생성을 따로 실행합니다. 검사 오류, 필수 구성 요소 누락, 서명 또는 검증 실패 시 게시하지 않습니다.
- 빌드할 때 기존 검사에서 수정 버전이 확인된 Ubuntu 패키지를 [갱신](Dockerfile)합니다. ROS와 Python 의존성은 따로 관리합니다.
- 취약점은 패키지별로 세며 건수만으로 배포를 막지 않습니다. 실행 전에 보고서의 영향과 수정 버전을 확인하세요. 출처 증명은 취약점이 없음을 보장하지 않습니다.
- 구성 목록은 이미지에서 탐지한 패키지 기준입니다. [로봇 모델](../models/README.md)의 출처와 라이선스는 별도로 확인합니다. v1과 v2에는 보고서와 증명이 없습니다.

### 배포 버전 v1만 실행하기

Linux x86-64용 [v1 릴리스](https://github.com/Kwangseok-Won/robo-cleaner/releases/tag/docker-lyrical-v1)에서 `robo-cleaner-lyrical.tar.gz`와 `robo-cleaner-lyrical.tar.gz.sha256`을 같은 폴더에 저장합니다. 압축 파일은 약 585 MiB입니다. 아래 명령을 그 폴더에서 순서대로 실행하세요. 해시가 일치해야 다음 단계로 넘어갑니다. `docker load`는 기존에 같은 이름과 태그가 있으면 새 이미지에 태그를 연결합니다.

```bash
sha256sum -c robo-cleaner-lyrical.tar.gz.sha256 &&
docker load -i robo-cleaner-lyrical.tar.gz &&
docker run --rm --network none robo-cleaner:lyrical bash docker/check.sh
```

위 검사는 소스 저장소가 없어도 동작합니다. v1의 검사 범위는 ROS 2 준비, 프로젝트 CLI, 판정 테스트, Ruff, SO-101 모델, Scene과 렌더링까지입니다. 6·7·10일차의 부분 실험과 단색 상자 실험은 위의 `main` 빌드로 확인합니다.

v1 코드를 수정하려면 이미지와 같은 배포 태그를 별도 폴더에 받으세요. 작업 내용을 커밋할 때는 먼저 작업 브랜치를 만드세요.

```bash
git clone --branch docker-lyrical-v1 https://github.com/Kwangseok-Won/robo-cleaner.git robo-cleaner-v1
cd robo-cleaner-v1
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
- 프로젝트 가상 환경은 이미지의 `/opt/robo-cleaner/venv`에 있습니다. 호스트의 가상 환경을 설치하거나 덮어쓸 필요가 없습니다. 로봇 모델은 저장소의 [`models/`](../models/README.md)에서 읽습니다.
- 컨테이너 안에서 외부 네트워크나 다른 컴퓨터의 ROS 노드에 연결할 수 없습니다. 호스트의 포트, GPU, Docker 소켓을 컨테이너에 전달하지 않습니다.

셸을 열지 않고 호스트에서 명령 하나만 실행할 수도 있습니다.

```bash
bash scripts/docker.sh uv run --locked python scripts/check_scene.py
```

### ROS 2로 시연 사진 한 장 받기

[시연 자료](../docs/monitoring.md#rviz-2에서-첫-사진-확인하기)가 있는 저장소 루트에서 실행합니다. MCAP은 저장소를 연결해야 보입니다. 배포 이미지 자체에는 이 파일이 없습니다. 파일이 없으면 [외부 검토 가이드](../docs/review.md#한-번-준비하기)에서 시연 브랜치를 확인하세요.

`scripts/docker.sh`는 호출할 때마다 네트워크가 분리된 컨테이너를 만듭니다. 같은 컨테이너에서 먼저 이미지 구독자를 시작하고 재생합니다.

```bash
bash scripts/docker.sh bash -c '
set -e
export ROS_DOMAIN_ID=42
ros2 bag info docs/demo/bin_top.mcap
ros2 topic echo /camera/top/image_raw sensor_msgs/msg/Image --qos-reliability reliable --field header --once --timeout 15 &
listener=$!
ros2 bag play docs/demo/bin_top.mcap --delay 2 --wait-for-all-acked 1000
wait "$listener"
'
```

`Messages: 4`와 수신한 헤더의 `frame_id: camera_top`을 확인합니다. 첫 사진만 있으므로 시뮬레이션 시각과 기록 길이는 0초입니다. 재생 명령이 정상 종료되어도 구독자가 사진을 놓칠 수 있습니다.

이 프로젝트의 `robo-cleaner:lyrical`과 교재 실습용 `python-book-ros:lyrical`에서 수신을 확인했습니다. 교재 이미지로 이미 셸을 열었다면 시연 저장소 루트에서 위 명령 중 `set -e` 다음 줄부터 `wait "$listener"`까지 실행합니다. 두 기본 이미지에는 RViz 2가 없습니다. 화면을 보려면 [RViz 2와 재생기를 같은 환경에서 실행](../docs/monitoring.md#rviz-2에서-첫-사진-확인하기)합니다.

## 4. 업데이트와 오프라인 전달

코드와 모델의 변경은 다음 실행에 반영됩니다. uv 환경이나 Docker 설정을 바꾼 뒤에는 인터넷에 연결해 `bash scripts/docker.sh build`로 다시 빌드합니다. 실행 중에는 uv 자동 동기화와 네트워크를 끕니다.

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
| WSL의 `/mnt/c`에서 Ruff `EXE002`가 여러 파일에 표시됨 | `git ls-files -s tests/unit/test_judge.py`가 `100644`인데 `stat -c %a tests/unit/test_judge.py`가 `777`인지 확인합니다. 이 경우 WSL의 홈 디렉터리에서 같은 버전을 새로 복제하고 그곳에서 빌드와 검사를 진행합니다. 원래 복제본의 권한은 유지합니다. |
| 빌드 중 인증서 오류 | 조직에서 배포한 신뢰 가능한 PEM 인증서 묶음 경로를 `SSL_CERT_FILE`로 지정하고 다시 빌드합니다. 스크립트는 Python 설치 단계에 이 파일을 BuildKit secret으로 전달합니다. 이미지 가져오기 오류는 Docker 데몬의 인증서 설정을 확인하세요. |
| 검사가 해시 목록과 `Run scripts/docker.sh build on the host.`를 출력하고 끝남 | [빌드에 쓰는 파일](inputs.list)이 이미지를 만들 때와 달라졌습니다. v1 이미지를 이 버전의 저장소에 쓸 때도 나타납니다. `bash scripts/docker.sh build` 후 다시 검사합니다. |
| [`rclpy`](https://index.ros.org/p/rclpy/#rolling) 또는 `mujoco` 가져오기 실패 | ROS 코드는 `python3`, 시뮬레이션 코드는 `uv run --locked python`으로 실행하는지 확인하세요. |

## 구성 출처

[교재의 ROS 예제](https://github.com/Kwangseok-Won/python-book/blob/main/examples/vol3/ros/Dockerfile)와 [이 저장소의 잠금 파일](../uv.lock)을 기준으로 재구성했습니다. [교재 코드 라이선스](LICENSE.python-book)를 동봉합니다. [Dockerfile](Dockerfile)은 ROS와 uv의 기반 이미지를 다이제스트로 고정합니다. Ubuntu와 ROS의 추가 패키지는 빌드 시점의 저장소에서 받으므로 동일한 바이너리가 필요하면 이미지를 저장해 전달하세요.
