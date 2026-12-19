# 04 · 목표에 도달한 뒤에도 로봇은 왜 계속 움직일까요?

[목차](../README.md) · [이전 장](../03-gymnasium/README.md) · [실행 코드](reach.py)

가상 Fetch 로봇의 손끝을 목표 지점에 가져갑니다. 한 번은 이동 명령을 0으로
두고, 다음에는 매번 목표까지 남은 거리를 보고 움직입니다. 두 에피소드의 목표와
행동 횟수는 같습니다. 이 실습에서는 학습 없이 간단한 제어 규칙을 비교합니다.

## 설치와 실행

저장소 루트에서 다음 명령을 실행하세요. 첫 줄이 Gymnasium-Robotics를 포함해
이 장에 고정된 패키지를 `tutorials/04-robotics/.venv`에 설치합니다.

```sh
uv sync --project tutorials/04-robotics --locked
uv run --project tutorials/04-robotics --locked python tutorials/04-robotics/reach.py
```

- 이 장은 Python 3.13, MuJoCo 3.3.7, Gymnasium 1.4.0, Gymnasium-Robotics 1.4.2를
  함께 씁니다. 앞 장의 MuJoCo 4.1.0 환경에 같은 로봇 패키지를 추가하면
  `FetchReach-v4` 초기화 중 `set_joint_qpos`에서 관절 종류 검사에 실패했습니다.
  실행할 때 `--project tutorials/04-robotics`를 꼭 지정하세요.
- `import gymnasium_robotics`와 `gym.register_envs(gymnasium_robotics)` 뒤에
  `gym.make("FetchReach-v4")`를 호출합니다. PyPI 예제의 `FetchReach-v3`는
  이 설치본의 등록 목록에 없습니다. 시작할 때 보이는 `AdroitHand` 안내는 다른 환경의 보상 변경에 관한 것입니다.

## 관측에서 행동 만들기

`reset(seed=7)`을 두 번 사용해 같은 목표에서 시작합니다. 이 과제의 관측은
다음 세 배열을 담은 딕셔너리입니다.

| 키 | 크기 | 읽을 값 |
| --- | --- | --- |
| `observation` | 10 | 손끝과 손가락의 위치 및 속도 관련 값 |
| `achieved_goal` | 3 | 현재 손끝의 x, y, z 좌표(m) |
| `desired_goal` | 3 | 원하는 손끝의 x, y, z 좌표(m) |

목표에서 현재 위치를 뺀 벡터가 손끝을 움직일 방향과 남은 거리를 알려 줍니다.

```python
error = obs["desired_goal"] - obs["achieved_goal"]
action = np.zeros(4, dtype=np.float32)
action[:3] = np.clip(gain * error, -1, 1)
```

`gain`은 오차를 제어값으로 바꾸는 비율입니다. 예를 들어 x축 목표가 0.02 m 앞에
있고 `gain=15`라면 x축 제어값은 0.3입니다. `clip`은 각 값을 허용 범위에 맞춥니다.
환경은 앞의 세 값에 0.05를 곱해 이동 목표를 정합니다. 실제 손끝 위치는 물리 계산
뒤에 다시 읽습니다. 이 과제에서는 손가락을 여닫지 않으므로 네 번째 값은 0입니다.

## 성공과 종료를 따로 확인하기

`step()` **이후**의 손끝과 목표 사이 직선거리를 계산합니다. 거리가 5 cm 미만이면
`info["is_success"]`가 참입니다. 기본 보상은 5 cm를 넘으면 −1, 그 외에는 0입니다.
정확히 경계에 걸린 경우까지 구분하려면 성공 여부를 직접 읽으세요. 예제는 거리로
성공 여부를 확인하고 `env.unwrapped.compute_reward(...)`로 매번 보상을 다시 계산합니다.

| 제어 규칙 | 첫 성공 `first_hit` | 50번째 거리 | 보상 합계 | 종료 신호 |
| --- | --- | --- | --- | --- |
| `gain=0` | 없음 | 약 0.154 m | −50 | `truncated=True` |
| `gain=15` | 3번째 | 약 0.0002 m | −2 | `truncated=True` |

두 번째 에피소드에서 세 번째 행동을 마치면 목표까지 약 0.030 m가 남습니다. 이미 성공해도
`terminated=False`가 유지됩니다. 이 환경은 목표 근처에 계속 머무르는 과제이므로
두 에피소드 모두 50번째 행동에서 시간 제한으로 끝납니다. `with` 블록을 벗어나면 환경이 닫힙니다.

**연습** · 손끝이 4 cm 떨어져 있는 경우와 6 cm 떨어져 있는 경우의 보상을 예상해 보세요.
각각 0과 −1입니다. 이 기준은 Fetch의 도달 과제에만 적용됩니다.
이 저장소의 SO-101로 물건을 수납했는지는 [별도 요구사항](../../docs/requirements.md)으로 평가합니다.

공식 자료 · [Gymnasium-Robotics 설치 및 목표 관측 API](https://pypi.org/project/gymnasium-robotics/#user-content-installation) · [Fetch Reach 환경](https://robotics.farama.org/envs/fetch/reach/)

[다음 장 · 진자를 제어하기](../05-dynamics/README.md)에서는 목표 각도와 실제 각도의 차이를 줄이고, 중력을 보상하면 결과가 어떻게 달라지는지 확인합니다.
