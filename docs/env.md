# 개발 환경 명세: 책상 정리 로봇팔

03 Design · 10일차 개정 · 15일차 · 개발 작성 · 개인 검토 · 상태 작성 · v0.23

양식은 5일차 교안 22쪽의 예시문을 따랐습니다.

![5일차 교안 22쪽의 예시문](../static/day5-page22.png "5일차 교안 22쪽의 예시문")

예시문의 머리말은 아래와 같습니다.

> 03 Design · 과정에서 정한 환경 · 모든 설계·개발은 이 환경을 기준으로 한다

교안은 이 문서에 과정에서 준 표를 그대로 넣으라고 합니다(5일차 교안 11쪽).

![5일차 교안 11쪽의 예시문](../static/day5-page11.png "5일차 교안 11쪽의 예시문")

| 항목 | 이 저장소 |
| --- | --- |
| 운영 체제 | v1.0은 Linux에서 [설치하고](../README.md#처음-한-번) 평가했습니다. Windows 11에서는 [11일차의 코드](integration.md#전체-테스트에서-재현된-문제)까지 돌려 보았습니다.<br />Linux에서는 `--locked`를 붙인 [AGENTS.md](../AGENTS.md)의 명령으로 검사합니다 |
| 파이썬 환경 | uv. Python 3.15입니다(`.python-version`).<br />`pyproject.toml`은 3.15 이상을 적습니다.<br />강의 예제(vol3)의 `pyproject.toml`과 다릅니다. |
| 시뮬레이터 | MuJoCo 4.1.0입니다(`uv.lock`).<br />ROS 2 Lyrical을 씁니다. |
| 주요 라이브러리 | numpy 2.5.5, opencv-python-headless 5.1.0.95입니다(`uv.lock`).<br />MuJoCo와 이 두 라이브러리는 `pyproject.toml`에도 정확한 버전으로 적습니다(10일차 교안 15쪽). 시뮬레이션의 수치가 버전에 따라 달라질 수 있습니다.<br />OpenCV는 10일차에 더했습니다. 마커를 읽고 사진에서 물건을 찾는 데 씁니다.<br />matplotlib과 scipy는 프로젝트의 uv 환경에 없습니다.<br />Docker 이미지에서 ROS 2가 쓰는 Python 3.14에는 numpy와 scipy가 들어 있습니다([docker/Dockerfile](../docker/Dockerfile), [docker/README.md](../docker/README.md)).<br />개발 도구는 pytest 9.2.0, ruff 0.17.8, [Playwright](https://playwright.dev/python/docs/intro) 1.66.1과 pytest-playwright 0.10.0입니다. 시뮬레이션에는 쓰지 않으므로 `dev` 그룹에 둡니다. Playwright는 [로봇과 실행 로그 화면을 함께 돌리는 테스트](../tests/integration/test_live_log.py)에 씁니다. 처음 한 번 `uv run --locked playwright install chromium`으로 브라우저를 받습니다. markdown-it-py 4.4.0은 [설치 가이드를 인쇄](../scripts/print_installation.py)할 때, openpyxl 3.1.5는 [카메라 조합표](bin_views.md#과제와-광량별-카메라-배치)를 읽고 쓸 때 씁니다 |
| 모델 파일 | MJCF. SO-101 모델은 [`models/robotstudio_so101/`](../models/README.md)에, [실험별 작업 환경](scene.md#실험별-배치)은 `scenes/`에 있습니다. [table.xml](../scenes/table.xml)은 공통 탁자와 바닥입니다.<br />둘을 합친 Scene은 MuJoCo 4.1.0에서 검사했습니다(`scripts/check_scene.py`) |
| 웹 비교 화면 | Node.js 20 이상입니다. 자동 검사는 24.22.3으로 합니다.<br />MuJoCo WebAssembly, Three.js, Observable Plot, D3와 Playwright는 [package.json](../web/compare/package.json)에 정확한 버전으로 적습니다 |
| [에피소드를 파일로 만드는 스크립트](monitoring.md#한-에피소드를-파일-하나로-만들기) | viser 1.1.1, mjviser 0.0.17과 MuJoCo 4.1.0입니다. 버전은 [스크립트](../scripts/draw_episode.py)의 첫머리에 적고, 받을 날짜도 12월 30일로 고정했습니다. uv가 실행할 때 환경을 따로 만듭니다. `uv.lock`에는 없습니다 |
| [웹 화면](web_pages.md) | Node.js 20.19 이상이나 22.12 이상입니다. 자동 검사는 24.22.3으로 합니다.<br />React, React Three Fiber, react-three-rapier, Three.js, Floating UI, D3, CodeMirror, Monaco Editor, xterm.js, Vite와 Playwright는 [package.json](../web/pages/package.json)에 정확한 버전으로 적습니다.<br />MuJoCo WebAssembly 4.1.0은 개발 서버에서만 쓰므로 `devDependencies`에 둡니다. 로봇의 MuJoCo와 버전이 같아야 저장한 모델을 읽습니다 |
| 코드 작성 | AI 코딩 에이전트. 작업 지침은 [AGENTS.md](../AGENTS.md)에 있습니다 |
| 저장소 | https://github.com/Kwangseok-Won/robo-cleaner |

## 실물까지 움직일 PC

**시뮬레이션에는 특별한 PC가 필요 없습니다.** 그래픽 카드가 없는 Linux(코어 4개)에서 에피소드 하나가 메모리 0.8GB와 4초를 썼습니다(12월 31일). 실물을 움직일 때는 계산보다 **USB 자리와 절전 설정**을 먼저 봅니다.

아래는 17인치 노트북 [MSI Cyborg 17 B2RWX](https://www.msi.com/Laptop/Cyborg-17-B2RWX/Specification)를 예로 본 것입니다. 다른 PC를 쓰면 같은 항목을 그 제품의 사양에서 찾습니다.

| 볼 것 | 이 프로젝트에 필요한 것 | Cyborg 17 B2RWX | 할 일 |
| --- | --- | --- | --- |
| **USB** | [모터 제어 보드](bom.md)에 한 자리. 휴대폰을 선으로 이으면 한 대에 한 자리씩 더 | **세 자리.** 왼쪽에 USB-A 하나, 오른쪽에 USB-A와 USB-C 하나씩 | 카메라 한 대로 시작하면 넉넉합니다. [휴대폰 세 대](camera.md#어떤-카메라로-시작하나)까지 이으면 네 자리가 필요하므로 전원을 따로 꽂는 USB 허브를 준비합니다 |
| **절전** | 팔이 움직이는 동안 PC가 잠들지 않기 | 처음 설정으로는 전원을 꽂아 두어도 **10분 뒤 잠듦** | 팔을 움직이기 전에 절전을 끕니다. 그래도 [명령이 끊기면 멈추는지](risk.md#어느-상태에서-누가-막을까)는 따로 확인합니다 |
| **메모리** | Docker의 ROS 2까지 함께 돌리려면 16GB를 권함 | 8GB 한 장 또는 두 장. 꽂는 자리는 두 개, 최대 96GB | Windows의 Docker가 쓰는 WSL 2는 처음 설정에서 [메모리의 절반](https://learn.microsoft.com/windows/wsl/wsl-config#wslconfig)까지만 받습니다. 8GB PC에서는 4GB입니다 |
| **그래픽** | 로봇을 움직이는 데는 필요 없음. 강화학습이나 검출기를 가르칠 때만 NVIDIA GPU | GeForce RTX 5050(45W) 또는 5060(55W). 둘 다 8GB | 가르칠 때는 어댑터를 꽂습니다. [MuJoCo Warp](https://mujoco.readthedocs.io/en/stable/mjwarp/index.html)는 환경 여러 개를 한꺼번에 돌릴 때 쓰고, 한 에피소드는 지금처럼 CPU로 돌리는 편이 빠릅니다 |
| **운영 체제** | v1.0은 Linux에서만 평가함 | 없음(FreeDOS) 또는 Windows 11 Home | FreeDOS 제품에는 Windows나 Ubuntu를 따로 설치합니다 |

- **이름이 같아도 부품이 다릅니다.** [한국 사양서](https://storage-asset.msi.com/specSheet/kr/nb/Cyborg%2017%20B2RWEKG-053XKR.pdf)의 제품은 Core 5 210H와 RTX 5050에 메모리가 8GB이고 운영 체제가 없습니다. [미국 사양서](https://storage-asset.msi.com/specSheet/us/nb/Cyborg%2017%20B2RWFKG-067US.pdf)의 제품은 Core 9 270H와 RTX 5060에 16GB이고 Windows 11 Home이 들어 있습니다. 제품에 적힌 전체 모델명(예: `B2RWEKG-053XKR`)으로 확인합니다.
- **Docker 안에서 모터 제어 보드에 명령을 보내려면 USB를 두 번 넘겨야 합니다.** 아직 해 보지 않았습니다. 보드에 명령을 보내는 부분만 Windows의 Python에서 돌리는 방법도 있습니다.
  1. Windows에서 WSL 2로 · WSL 2는 USB 장치를 바로 보지 못합니다. [usbipd-win](https://learn.microsoft.com/windows/wsl/connect-usb)으로 넘기고, WSL 2에서 보드의 장치 파일이 보이는지 확인합니다. 이름은 `/dev/ttyACM0`이나 `/dev/ttyUSB0`처럼 붙습니다. 그동안 Windows에서는 이 장치를 쓸 수 없습니다.
  2. WSL 2에서 컨테이너로 · 컨테이너를 시작할 때 [`--device /dev/ttyACM0`](https://docs.docker.com/reference/cli/docker/container/run/#device)을 붙이고, 컨테이너의 사용자가 그 파일을 읽고 쓸 수 있게 합니다. 사용자를 `--user`로 바꿨으면 장치 파일의 그룹도 `--group-add`로 더합니다. `docker run --rm --device /dev/ttyACM0 robo-cleaner:lyrical ls -l /dev/ttyACM0`으로 Docker 엔진에서도 보이는지 먼저 봅니다. 지금의 [실행 스크립트](../scripts/docker.sh)는 장치를 넘기지 않습니다.
  3. 컨테이너에는 만들 때 있던 장치만 들어갑니다. 선을 뽑았다 다시 꽂으면 1번부터 다시 합니다.
- **PC가 잠들거나 프로그램이 멎으면 정지 명령도 보내지 못합니다.** 감시하는 코드가 같은 PC에 있기 때문입니다. 그동안 팔이 서 있을지, 상자를 계속 물고 있을지는 모터 제어 보드와 서보에 달렸고 아직 확인하지 않았습니다. 실물을 쓰기 전에 아래의 [PC 없이도 멈추는지 보는 시험](#pc-없이도-멈추는지-보는-시험)을 합니다.
- **Linux에서는 PC가 잠든 시간을 로봇이 모릅니다.** 명령이 2초 끊기면 멈추는 [감시](../scripts/bin_guard.py)는 Python의 `time.monotonic()`으로 시간을 잽니다. 이 시계는 [Windows에서는 잠든 시간까지 세지만](https://learn.microsoft.com/windows/win32/sysinfo/acquiring-high-resolution-time-stamps) [Linux에서는 세지 않습니다](https://man7.org/linux/man-pages/man2/clock_gettime.2.html). 그래서 Linux PC에서는 깨어난 팔이 하던 움직임을 그대로 이어 갈 수 있습니다. Linux에서 실물에 명령을 보내는 코드는 잠든 시간도 세는 `CLOCK_BOOTTIME`을 써야 합니다. Windows의 Python에는 이 시계가 없으므로 `time.monotonic()`을 그대로 씁니다. WSL 2와 Docker 안의 프로그램은 Windows PC에서도 Linux의 시계를 쓰는데, WSL 2에서는 `CLOCK_BOOTTIME`도 잠든 시간을 [세지 않았다는 측정](https://github.com/danielcaceresinvest/jitbox/issues/3)이 있습니다(PC 한 대에서 두 번). 그래서 Windows PC에서는 명령을 보내는 부분을 Windows의 Python에서 돌립니다. 시뮬레이션에서 프로그램을 2.6초 세워 [`command_timeout`](runbook.md#움직이다가-실패했을-때)으로 멈추는 것은 확인했고, PC를 재워 보지는 않았습니다.
- USB의 위치와 절전은 [설명서](https://download-2.msi.com/archive/mnu_exe/nb/MS-15Q3_MS-2613_MS-17U3_v1.0_English.pdf)의 2-10–2-12쪽과 3-8쪽에 있습니다. 이 설명서는 15, 16, 17인치를 함께 다루고 제품 이름을 적지 않았습니다. 17인치의 가로와 세로, 단자가 사양서와 같아서 같은 제품으로 봤습니다.

바퀴를 단 뒤 로봇에 싣는 컴퓨터는 [로드맵의 5단계](roadmap.md#5단계-바퀴와-충전)에서 봅니다.

### PC 없이도 멈추는지 보는 시험

[받침을 조이고 처음 움직여 본](drive.md#실물-팔의-처짐과-흔들림) 다음, 실물에 상자를 쥐게 하기 전에 합니다. 명령이 끊기면 팔과 집게가 스스로 멈추는지, 다시 이어져도 저절로 움직이지 않는지 봅니다. 모터 제어 보드와 명령을 보내는 프로그램을 정하면 그 사양에 맞춰 다시 씁니다.

**먼저 준비합니다.**

1. 손은 닿고 팔은 닿지 않는 곳에 [비상 정지](runbook.md#비상-정지)를 두고, 팔이 지나갈 자리 아래에 [받칠 것](drive.md#실물-서보와-전원)을 놓습니다. **팔을 그 위에 내려놓은 다음에** 비상 정지를 누르고, 손으로 살짝 밀어 힘이 풀렸는지 봅니다. 들고 있는 팔은 전원이 끊기면 떨어질 수 있습니다. 처음에는 상자 없이 하고, 턱 사이에 손을 넣지 않습니다.
2. **손끝과 턱 끝이 1초에 10mm로 가게 합니다.** STS3215의 [속도 한계](https://docs.waveshare.com/Memory_Map_Explanation/ST_Servo_Memory_Map_Explanation)는 50이 가장 느리고 0이면 가장 빠릅니다. 50이어도 손끝이 팔의 회전축에서 130mm보다 멀면 10mm를 넘으므로 팔을 접고 합니다. 느린지는 10mm 앞의 목표로 먼저 봅니다.
3. **끊지 않고 먼저 해 봅니다.** 1번 시험의 목표까지 같은 자세와 속도로 끝까지 가야 합니다. 도중에 서는 목표로 시험하면, 스스로 멈추는 기능이 없어도 통과한 것처럼 보입니다.

**모터의 전원을 다시 넣을 때마다 이 순서를 지킵니다.** 비상 정지를 눌러도 프로그램은 모르고 계속 보내고, 서보는 전원이 끊기면 속도 한계와 목표를 잊습니다. 실물 SO-101을 켠 직후의 목표는 지금 각도와 [70–269° 떨어져 있었습니다](https://github.com/strands-labs/robots/pull/4918). 그대로 움직이면 팔이 가장 빠르게 휘둘립니다.

1. 프로그램을 끝내고, 보드의 전원도 껐다 켜서 남은 목표를 버립니다.
2. 모터의 전원을 넣고, 모든 서보에 지금 각도를 목표로 보냅니다.
3. 준비 2번부터 다시 합니다.

**세 가지를 봅니다.**

| 시험 | 보내는 목표 | 도중에 하는 일 | 통과 |
| --- | --- | --- | --- |
| **1. 명령이 끊길 때** | 100mm쯤 떨어진 목표 하나를 0.02초마다 되풀이 | 절반쯤 갔을 때 보드의 USB 선을 PC나 허브 쪽에서 뽑습니다. 프로그램을 세워서, PC를 재워서도 합니다. 뽑은 선은 팔이 멈춘 뒤에 **명령 없이** 다시 꽂습니다 | **마지막 명령부터** 2초 안에, 목표에 닿기 전에 멈춥니다. 그 뒤 1분 동안 처진 것까지 더해 20mm를 넘지 않습니다. 힘이 풀려 받칠 것에 얹히면 통과가 아닙니다. 선을 다시 꽂아도 움직이지 않습니다 |
| **2. 다시 이어질 때** | 평소처럼 0.02초마다 조금씩 나아가는 목표 | 2초 넘게 PC를 재웠다 깨웁니다. 프로그램을 세웠다 이어서 돌리고, 선을 뽑았다 다시 꽂아서도 합니다 | 프로그램이 다음 목표를 보내기 전에 끊긴 것을 알아채고(재우거나 세웠으면 `command_timeout`) 남은 목표를 버립니다. 팔과 집게는 움직이지 않습니다 |
| **3. 프로그램이 알아채지 못할 때** | 2번과 같음. 프로그램의 [감시](../scripts/bin_guard.py)를 꺼서, 돌아온 뒤에도 남은 목표를 보내게 함 | 2번과 같음 | 보드가 잠겨서, 남은 목표를 끝까지 받고도 움직이지 않습니다. 그다음 프로그램을 끝내고 **잠금만 풀어도** 움직이지 않고, 새 목표를 보내야 움직입니다 |

**이렇게 합니다.**

- **팔과 집게로 따로, 경우마다 세 번씩 합니다.** 팔은 손목을 함께 돌리며 옆으로 가는 목표와 아래로 내려가는 목표로 봅니다. 집게는 활짝 벌린 턱을 닫는 목표와 다시 여는 목표로 봅니다. 팔만 보면, 명령이 끊겨도 계속 닫혀 손이 끼일 수 있는 집게를 찾지 못합니다.
- **1번에서는 목표를 되풀이해 보냅니다.** 절반까지 5초쯤 걸리므로 한 번만 보내면, 2초 만에 멈추는 보드는 선을 뽑기 전에 이미 서 있고 6초 만에 멈추는 보드가 통과한 것처럼 보입니다. 먼 목표를 한 번에 보내는 것은 1번에서만입니다.
- **시간과 거리는 영상으로 잽니다.** 선을 뽑으면 서보의 각도를 읽을 수 없습니다. 프로그램이 명령을 보낼 때마다 그 시각을 화면에 크게 띄우게 하고, 화면과 팔과 자를 함께 찍습니다. 자는 팔이 가는 쪽과 나란히 두고 정면에서 찍습니다. 위에서 찍으면 처지는 것이 보이지 않으므로 옆에서도 찍습니다. 두 영상은 화면에 띄운 시각으로 맞춥니다. 잰 시간에는 영상 한 장의 간격과 화면이 늦게 바뀌는 시간으로 0.2초를 더합니다. 10초 동안 1mm 안에 있으면 움직이지 않은 것으로 봅니다.
- **PC는 팔이 출발하자마자 재웁니다.** [화면이 먼저 꺼지고](https://learn.microsoft.com/windows-hardware/design/device-experiences/turning-off) 프로그램은 몇 초 더 보낼 수 있습니다. 보낸 시각을 파일에도 적어 그만큼 빼고, 잠들기 전에 이미 끝까지 갔으면 그 회는 세지 않습니다.
- **1번에서 선을 다시 꽂을 때는 프로그램을 끝낸 뒤에 꽂습니다.** 선이 이어지면 마지막에 받은 먼 목표로 다시 가는 보드를 찾으려는 것입니다. 세운 프로그램은 이어서 돌리지 않고 끝냅니다(Linux에서는 `kill -9`). 재운 PC는 팔을 받치고 모터의 전원을 끈 뒤에 깨웁니다. 깨어난 프로그램이 먼 목표를 다시 보내기 때문입니다.
- **2번을 마치면 보드를 켜 둔 채 모터의 전원만 한 번 껐다 켭니다.** 프로그램을 끝내고 팔을 받친 다음, 팔이 닿지 않는 곳에서 비상 정지를 눌렀다 풉니다. 팔이 움직이면 통과가 아닙니다.
- **3번에서는 남은 목표를 2초를 갓 넘겼을 때, 1분 뒤와 10분 뒤에 보내 봅니다.** 늦게 잠기는 보드와, 잠겼다가 저절로 풀리는 보드를 찾으려는 것입니다. 2초를 갓 넘기는 것은 손으로 맞추기 어려우므로 프로그램이 스스로 2.1초를 쉬게 합니다.
- **3번에서는 남은 목표가 보드에 닿았는지도 확인합니다.** 선을 다시 꽂으면 프로그램이 끝나거나 [컨테이너를 새로 만들어야](#실물까지-움직일-pc) 합니다. 그때는 새 프로그램으로 남은 목표를 다시 보냅니다. 닿았는지는 보드의 응답으로 봅니다. 잠긴 보드는 서보에 넘기지 않습니다. 아무것도 보내지 않아서 서 있는 것은 통과가 아닙니다.
- **2번과 3번을 모두 통과해야 합니다.** 보드만 막으면 다시 시작할 때 프로그램이 예전 경로를 이어 보낼 수 있습니다. 프로그램만 막으면 남아 있던 명령에 보드가 움직일 수 있습니다. 3번이 끝나면 감시를 다시 켜고 2번을 한 번 더 합니다. Linux에서는 위에 적은 시계부터 바꿔야 PC를 재운 2번을 통과합니다.

**결과를 이렇게 씁니다.**

- **시험한 속도와 자세까지만 씁니다.** 더 빠르게 움직이거나, 팔을 더 뻗거나, 보드나 프로그램을 바꾸면 다시 시험합니다.
- 하나라도 통과하지 못하면 프로그램을 고치거나 멈추는 장치를 따로 붙이고 다시 시험합니다. 그 전에는 쓰지 않습니다. 평소처럼 [조금씩 보내서](drive.md#실물-팔의-처짐과-흔들림) 덜 가고 서는 것은 스스로 멈추는 기능이 아닙니다.
- **상자 없이 통과하면 무게를 달고 팔의 세 시험을 다시 합니다.** 무거우면 더 가서 서거나 자세를 지키지 못하고 처질 수 있습니다. 서보는 70°C를 넘으면 힘을 풀기도 합니다. 옮길 상자 가운데 가장 무거운 것([지금은 200g](release.md#알려진-문제))만큼의 무게를 집게에 묶고, 떨어질 자리는 비워 둡니다.
- 마지막으로 받칠 것 바로 위에서 옮길 상자 가운데 가장 무거운 것을 물고 1번을 세 번 합니다. 1분 동안 놓치지 않은 무게까지만 옮깁니다. 집게에 묶은 무게로는 턱이 무는 힘을 알 수 없습니다.
- 2초는 [명령이 끊겼을 때의 제한(S-03)](risk.md#어느-상태에서-누가-막을까)에서 가져왔지만, 여기서는 다 설 때까지입니다. 1초에 10mm면 2초에 벌써 20mm이므로 보드의 제한은 2초보다 짧게 둬야 합니다. 2초, 20mm, 0.2초와 1mm는 잠정값이고 PM과 QA가 정합니다. 목표를 보내는 코드는 실물을 연결할 때 만듭니다.

## ROS 2

- ROS 2 없이 도는 코어(core), 테스트, 확인 코드는 예시문과 같은 방식(uv)으로 돕니다.
- [판정 서비스 실험](architecture.md#판정-서비스-실험)은 ROS 2의 `task`, `episode_judge`, `logger` 세 노드로 종료 요청과 결과를 주고받습니다.
- ROS 2의 실행 환경은 Docker 이미지로 준비합니다([docker/README.md](../docker/README.md)).
  - 이미지 안에서 ROS 2 Lyrical은 Ubuntu의 Python 3.14를 쓰고, 프로젝트는 별도의 Python 3.15 환경을 씁니다.
  - [Dockerfile](../docker/Dockerfile)은 `colcon`으로 [JudgeEpisode.srv](../ros2/robo_cleaner_interfaces/srv/JudgeEpisode.srv)를 빌드하고 설치 결과만 `/opt/robo-cleaner/interfaces`에 복사합니다. 컨테이너 시작 시 ROS 2와 이 패키지의 환경 설정을 순서대로 불러옵니다.
  - WSL에서 저장소 루트로 이동해 `bash scripts/docker.sh build` 후 `bash scripts/docker.sh judge`를 실행합니다. [실행 안내](../docker/README.md#ros-2-판정-서비스-검증)
- 지금 이미지에서 ROS 2의 파이썬 라이브러리 [`rclpy`](https://index.ros.org/p/rclpy/#rolling)는 Ubuntu의 Python 3.14에만 있습니다.
  - MuJoCo는 uv가 만든 프로젝트의 Python 3.15 환경에만 있습니다.
  - D06의 `simulator` 노드는 ROS 2 노드이면서 `mj_step`을 부릅니다. 그래서 한 프로그램에서 둘을 함께 써야 합니다.
  - D06의 `perception` 노드도 ROS 2 노드이면서 OpenCV를 씁니다. OpenCV도 프로젝트의 Python 3.15 환경에만 있습니다.
  - D06이 `objects`에 쓰려는 `vision_msgs`도 이 이미지에는 없습니다.
  - 이번 실험은 두 Python 프로세스를 파이프로 연결합니다. `simulator`·`perception`을 포함한 전체 노드의 실행 환경은 W07에서 정합니다.

## 검토

교안의 검토 방법입니다.

> 버전 숫자가 같은가

이 검토는 과정에서 준 표와 이 문서의 버전 숫자를 견주는 일로 봅니다.

과정의 표를 확인할 때까지는 PC마다 아래 명령을 돌려 뒤의 두 숫자가 이 문서의 숫자와 같은지 봅니다.

```bash
uv run --locked python -c "import sys, mujoco, numpy; print(sys.version.split()[0], mujoco.__version__, numpy.__version__)"
```

- 뒤의 두 숫자는 `uv.lock`이 잠근 값이므로 `4.1.0 2.5.5`입니다.
- 첫 숫자는 그 PC에 설치된 Python의 버전이고 3.15로 시작합니다.
  - `.python-version`은 3.15까지만 정하므로 그 뒤의 숫자는 PC마다 다를 수 있습니다.
  - README의 기록은 CPython 3.15.2입니다.

## 설계 초기에 적어 두는 이유

5일차 교안 22쪽의 설명입니다.

> 모델 파일 문법, 함수의 입력·출력 형식, 테스트 실행 방법이 모두 이 환경을 따른다. 에이전트에게 일을 맡길 때도 이 표를 함께 준다.

![5일차 교안 22쪽](../static/day5-page22.png "5일차 교안 22쪽")
