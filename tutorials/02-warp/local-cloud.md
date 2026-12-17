# 로컬 장치와 클라우드를 함께 쓰기

[자습서 목차](../README.md) · [MJWarp와 CUDA](README.md)

로컬 Windows에 있는 NVIDIA 드라이버는 그 컴퓨터의 GPU를 관리합니다. 클라우드의 Python은 클라우드에 연결된 장치만 볼 수 있습니다. 드라이버 파일을 복사하거나 Docker 이미지를 옮겨도 원격 GPU가 생기지는 않습니다. **계산을 어디서 수행할지** 먼저 정하세요.

| 필요한 것 | 권장 방법 | 주의할 점 |
| --- | --- | --- |
| 코드, 작은 공개 설정 | Git 브랜치로 전달하고 양쪽에서 `git rev-parse HEAD` 대조 | 공개 저장소에는 비밀값이나 사설 파일을 올리지 않습니다. |
| 데이터, 로그, 사진 | 필요한 파일만 채팅에 첨부하거나 SSH로 복사 | 민감한 항목을 제거합니다. 큰 파일은 권한이 제한된 저장소와 SHA-256을 사용합니다. |
| 라이브러리와 개발 환경 | 잠금 파일로 설치하거나 같은 아키텍처의 Docker 이미지를 전달 | 호스트 경로가 들어 있는 `.venv`는 새 환경에서 다시 만듭니다. |
| GPU, 카메라, USB 장치 | 장치가 연결된 PC에서 실행한 후 결과 파일만 공유 | 실시간 처리가 필요하면 허용된 작업만 제공하는 인증된 API를 둡니다. |
| 로컬 DB 또는 사내 API | 관리자가 승인한 사설망과 제한된 HTTPS API | 클라우드의 `localhost`는 클라우드 자신입니다. 접근할 호스트와 권한을 별도로 설정합니다. |
| 클라우드에서 직접 GPU 계산 | GPU가 할당된 실행 환경 선택 | 그 환경 안에서 드라이버, 장치 노출, Warp 인식을 다시 확인합니다. |

## 1. 로컬 GPU에서 결과 파일 만들기

로컬 WSL 2의 저장소 루트에서 실행하세요. [드라이버 요건](README.md)을 확인하고 컴퓨터에 설치된 uv를 사용합니다. 처음 실행할 때는 패키지와 모델을 내려받습니다. 이 예제에는 ROS나 Docker가 필요 없습니다.

```sh
git rev-parse HEAD
git status --short
nvidia-smi
uv run --locked python scripts/fetch_model.py
uv run --project tutorials --locked python tutorials/02-warp/batch.py \
  --device cuda:0 --worlds 2 --steps 20 --report logs/cuda.json
```

`PASS device=cuda:0 graph=True`와 종료 코드 0을 확인하세요. `logs/cuda.json`에는 장치 종류와 모델명, CUDA 드라이버 API 버전, 패키지 버전, 월드 수, 스텝 수, 처리량, 최대 위치 오차, 오버플로와 Scene XML의 SHA-256이 들어갑니다. `cuda_driver_api`는 CUDA API 버전이며 Windows의 드라이버 제품 버전은 `nvidia-smi`에서 확인합니다. Scene 해시는 외부 메시 파일을 포함하지 않으므로 모델 검증도 실행합니다.

같은 경로가 있으면 덮어쓰지 않습니다. 다음 실험에는 다른 파일명을 사용하세요. `logs/`는 Git에서 무시되므로 `git push`로 자동 공유되지 않습니다. 작업 트리에 수정 사항이 있으면 커밋 해시만으로 그 코드를 재현할 수 없습니다.

## 2. 필요한 결과만 클라우드에 전달하기

**한 번 비교할 때**는 JSON 내용을 확인한 뒤 채팅에 첨부하고 로컬 커밋 SHA를 알려 주세요. 클라우드에서 같은 커밋을 연 뒤 CPU 대조군을 만들 수 있습니다.

```sh
uv run --locked python scripts/fetch_model.py
uv run --project tutorials --locked python tutorials/02-warp/batch.py \
  --device cpu --worlds 2 --steps 20 --report logs/cpu.json
```

두 파일의 `scene_sha256`, `versions`, `worlds`, `steps`를 맞추고 양쪽의 `overflow`와 `max_block_error_mm`부터 확인합니다. `world_steps_per_second`는 각 컴퓨터에서 측정한 값입니다. 서로 다른 머신의 CPU와 GPU 결과에는 하드웨어와 운영체제 차이도 포함됩니다. 장치 차이만 보고 싶다면 같은 PC에서 두 명령을 실행하세요.

**파일을 반복해서 옮길 때**는 해당 작업에 SSH 접속이 제공되고 로컬 터미널에 인증된 Codex CLI와 OpenSSH가 있을 때만 다음 예를 사용하세요. 환경 ID, SSH 사용자, 서버 키 지문은 현재 대상 환경에서 확인합니다. 다른 채팅이나 예전 환경의 정보를 재사용하지 마세요.

```sh
# 로컬 WSL에서 두 자리표시자를 현재 접속 정보로 바꿉니다.
ssh -o 'ProxyCommand=codex tcp-tunnel --environment-id %n' USER@ENV_ID \
  'umask 077; set -C; cat > /workspace/robo-cleaner/logs/local-cuda.json' \
  < logs/cuda.json
```

첫 연결 때 서버 키 지문을 대조하세요. 위 명령은 기존 대상 파일이 있으면 중단합니다. 전송 뒤 로컬의 `sha256sum logs/cuda.json`과 클라우드의 `sha256sum logs/local-cuda.json`을 비교합니다. SSH 파일 복사는 GPU 연산을 전달하지 않습니다.

## 3. 연동을 자동화해야 한다면

- **반복 실험**에는 로컬에서 검토한 커밋을 실행하고 결과만 업로드하는 작업을 사용하세요. CI가 필요하면 별도의 비공개 저장소와 격리된 일회용 GPU 러너를 고려하세요. 외부 PR이 실행되는 공개 저장소에 개인 PC를 상시 self-hosted runner로 붙이면 신뢰하지 않는 코드가 PC에서 실행될 수 있습니다. [GitHub 러너 보안 지침](https://docs.github.com/en/actions/reference/security/secure-use#hardening-for-self-hosted-runners)을 참고하세요.
- **실시간 요청**에는 로컬 PC에서 필요한 기능만 제공하는 HTTPS 서비스를 실행하고 클라우드가 접근 가능한 사설망을 구성합니다. 예를 들어 환경에서 관리형 Tailscale 연결을 지원한다면 해당 설정과 접근 제어를 확인하세요. 연결이 승인된 경우에만 요청할 수 있습니다. API는 허용할 모델과 입력 크기, 실행 시간을 제한하고 기기 제어 권한은 최소화하세요.
- **인증 정보**는 환경 설정의 비밀값 기능에서 관리합니다. 개인 키, 토큰, `.env`, Docker 소켓 또는 임의 명령을 실행하는 셸을 외부에 공개하지 마세요.
