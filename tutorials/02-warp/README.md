# 02 · 같은 책상을 한 번에 여러 개 계산하기

[목차](../README.md) · [이전 장](../01-mujoco/README.md) · [실행 코드](batch.py) · [다음 장](../03-gymnasium/README.md)

여러 제어 방법을 비교하려면 같은 출발점에서 실험을 여러 번 해야 합니다. **월드**는 독립적인 상태를 가진 시뮬레이션 하나입니다. 여기서는 SO-101과 블록 5개가 있는 책상 두 개를 만들고, 같은 시간 뒤에 블록들이 어디 있는지 확인합니다.

## 1. CPU로 계산 과정을 확인하세요

[준비](../README.md)를 마치고 저장소 루트에서 실행합니다.

```sh
uv run --project tutorials --locked python tutorials/02-warp/batch.py --device cpu
```

첫 실행 때 Warp가 물리 계산 코드를 컴파일합니다. `Warmup` 다음에 시간이 걸릴 수 있습니다. 이때 GPU 드라이버를 찾지 못했다는 경고가 있어도 CPU 실습은 가능합니다.

```text
t=0.100 s  max_block_error=0.2453 mm  overflow=0
PASS device=cpu graph=False qpos=(2, 41) steps=20 ...
```

월드마다 0.005초씩 20번 진행했습니다. `qpos`는 위치와 자세를 담은 배열입니다. 행은 월드 2개, 열은 팔과 집게의 관절값 6개와 블록마다 위치 3개, 회전 4개를 합친 41개입니다. 회전은 네 수로 방향을 표현하는 쿼터니언을 씁니다.

## 2. 기본 MuJoCo에서 바뀐 부분을 찾아보세요

[batch.py의 simulate](batch.py)는 1장과 같은 `ready` 자세를 불러옵니다. 아래는 핵심 흐름만 뽑은 코드입니다.

```python
with wp.ScopedDevice("cuda:0"):
    device_model = mjw.put_model(model)
    data = mjw.put_data(model, initial, nworld=2, nconmax=64, njmax=256)
    mjw.step(device_model, data)
    wp.synchronize_device()
```

- `put_model`은 공통 Scene을 선택한 장치에 올립니다. `put_data`는 시작 상태를 월드 수만큼 복제합니다. 이 실습에서는 비교를 위해 월드마다 동일한 입력을 줍니다.
- `mjw.step` 한 번에 모든 월드가 한 스텝 진행합니다. GPU는 연산을 예약한 뒤 먼저 제어를 돌려줄 수 있어, `synchronize_device`로 실제 완료를 기다립니다.
- CUDA에서는 예열 후 **CUDA 그래프**로 한 스텝의 연산을 기록하고 `wp.capture_launch`로 반복 실행합니다. 매번 파이썬이 개별 연산을 요청하는 비용을 줄입니다. 첫 재생까지 예열한 후 같은 배열에서 준비 자세를 복원하고 측정합니다.
- 결과를 읽는 `.numpy()`는 GPU에서 CPU로 데이터를 옮길 수 있어 반복문 밖에 둡니다. 매 스텝마다 그림을 그리는 비용도 제외했습니다. `MUJOCO_GL=egl`은 화면 없이 렌더링하는 옵션입니다. 물리 계산 장치는 이 예제의 `--device`로 고릅니다.

## 3. NVIDIA GPU에서 실행하세요

이 실습에 고정한 [Warp 1.20.1의 PyPI 배포본](https://pypi.org/project/warp-lang/1.20.1/)은 Linux와 Windows에서 CUDA 13.4를 사용합니다. Turing(sm_75) 이상 GPU와 R580 계열 이상 드라이버가 필요합니다.

Windows에 NVIDIA 드라이버가 설치돼 있다면 **로컬 WSL 2 터미널**에서 아래 명령을 실행하세요. [NVIDIA의 WSL 안내](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)에 따라 Windows용 드라이버를 사용합니다. WSL 안에 Linux용 NVIDIA 디스플레이 드라이버를 따로 설치하지 마세요. 로컬 GPU는 원격 클라우드로 자동 연결되지 않습니다. 이 실습은 Docker 밖에서 진행하세요.

```sh
nvidia-smi
uv run --project tutorials --locked python -c "import warp as wp; wp.init(); print(wp.get_cuda_devices())"
sh tutorials/check.sh cuda
```

`nvidia-smi`가 경로에서 발견되지 않으면 WSL에서 `/usr/lib/wsl/lib/nvidia-smi`도 확인해 보세요. Warp가 출력한 장치 목록이 `[]`이면 CUDA 경로를 실행할 수 없습니다. 실습 중인 터미널에서 GPU가 보이는지와 드라이버 버전을 확인하세요. 이때 `cuda` 검사는 오류로 끝납니다. **GPU 실행 성공 기준은 `PASS device=cuda:0 graph=True`와 종료 코드 0입니다.** 이 문서를 작성한 클라우드에서는 CPU 경로와 GPU 부재 시의 오류 처리까지 확인했습니다.

로컬에서 계산한 결과를 클라우드와 비교하려면 [결과 파일 저장과 연동 방법](local-cloud.md)을 참고하세요.

## 4. 처리량을 측정하고 결과를 해석하세요

GPU 검사가 통과한 뒤 같은 조건에서 아래 두 명령을 각각 세 번 실행해 `world_steps/s`의 중앙값을 비교해 보세요.

```sh
uv run --project tutorials --locked python tutorials/02-warp/batch.py --device cuda:0 --worlds 64 --steps 200
uv run --project tutorials --locked python tutorials/02-warp/batch.py --device cuda:0 --worlds 64 --steps 200 --no-graph
```

계산한 양은 64 × 200 = 12,800 월드·스텝입니다. 이 값을 반복 실행에 걸린 실제 초로 나누면 초당 처리량이 됩니다. 이 실험은 그래프의 효과를 봅니다. CPU와 GPU를 비교하려면 월드 수와 스텝 수를 맞추고 장치만 바꿔 보세요. `--device cpu`는 **MJWarp의 CPU 구현**입니다. 기본 MuJoCo는 예제에서 정확도 대조에만 씁니다. 월드가 적을 때는 GPU 호출 비용이 이득보다 클 수 있습니다.

| 확인할 항목 | 판정과 대처 |
| --- | --- |
| 시간과 상태 | 모든 월드의 경과 시간을 대조하고 위치와 속도에 무한대나 NaN이 있는지 검사합니다. |
| `max_block_error` | 같은 시작 자세와 스텝 수로 기본 MuJoCo를 실행합니다. 모든 월드, 모든 블록에서 두 구현의 **마지막 중심 위치** 사이 직선거리 중 최댓값이 1 mm 이하여야 합니다. 이 예제의 허용값이며 전체 궤적이나 수납 성공을 보장하지 않습니다. |
| `overflow` | 0이어야 합니다. 접촉 및 제약 저장 공간 초과나 수치 이상이 있으면 출력된 비트 값을 [공식 설명](https://mujoco.readthedocs.io/en/stable/mjwarp/index.html)에서 확인하세요. `nconmax`는 월드당 평균 접촉 용량, `njmax`는 월드당 최대 제약 행 수입니다. 메모리가 모자라면 월드 수부터 줄이세요. |

**CPU로 해 볼 연습** · `--device cpu --worlds 4 --steps 200`으로 바꾸면 한 월드의 시간은 1초이고 전체 계산량은 800 월드·스텝입니다. 검증할 때 최종 위치 오차는 약 0.255 mm였습니다.

## 더 읽기

- [MuJoCo Warp 공식 문서](https://mujoco.readthedocs.io/en/stable/mjwarp/index.html)에서 지원 기능 차이와 메모리 설정을 확인합니다.
- [공식 통합 안내](https://github.com/google-deepmind/mujoco_warp#integrating-mujoco-warp)는 PyTorch 및 JAX로 확장할 때 볼 자료입니다. 여기서는 Python에서 직접 MJWarp를 호출합니다.
- [공식 노트북](https://github.com/google-deepmind/mujoco_warp/blob/main/notebooks/tutorial.ipynb)에서 `nworld`, 그래프 재생, 월드마다 중력을 바꾸는 실험을 찾아보세요. 이 저장소에서는 노트북의 최신 소스 설치 셀 대신 잠금 파일에 고정한 패키지를 사용합니다.
