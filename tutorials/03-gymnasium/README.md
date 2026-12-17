# 03 · 같은 막대가 왜 두 번 다르게 멈출까요?

[목차](../README.md) · [실행 코드](rollout.py) · [다음 장](../04-robotics/README.md)

카트를 좌우로 움직여 막대를 똑바로 세우는 과제입니다. Gymnasium의 환경은
물리 계산에 **허용할 행동, 보상, 종료 조건**을 더합니다. 여기서는 학습 전에
무작위로 카트를 움직여 한 에피소드(episode)의 흐름을 살펴봅니다. 에피소드는
환경을 초기화한 뒤 종료 신호가 올 때까지의 과정입니다. 이 환경은 기본 MuJoCo를
사용하며 앞 장의 MJWarp 설정이 자동으로 이어지지는 않습니다.

## 실행

저장소 루트에서 실행하세요. 자습서 전용 환경에 `gymnasium[mujoco]`가 포함되어
있습니다. 창을 열거나 GPU를 준비할 필요가 없습니다.

```sh
uv run --project tutorials --locked python tutorials/03-gymnasium/rollout.py
```

## 한 에피소드를 따라가기

1. `gym.make("InvertedPendulum-v5", ...)`로 환경을 만듭니다. `with` 블록을
   벗어나면 `close()`가 호출됩니다.
2. `obs, info = env.reset(seed=7)`로 한 에피소드를 시작합니다. 관측값 `obs`에는 카트 위치(m),
   막대 각도(rad), 카트 속도(m/s), 막대 각속도(rad/s)가 이 순서로 담깁니다.
   `obs[1]`이 0에 가까울수록 막대가 똑바로 서 있습니다.
3. `env.action_space.sample()`은 −3–3 사이의 제어값 한 개를 길이 1의 배열로
   뽑습니다. 초기 상태와 행동을 모두 재현하려고 행동 공간에도 `seed(7)`을 줍니다.
   `contains()`로 행동과 관측이 각 공간의 크기, 자료형, 범위에 맞는지 검사합니다.
4. `obs, reward, terminated, truncated, info = env.step(action)`으로 행동을
   적용하고 결과를 받습니다. 기본 설정에서는 0.02초짜리 물리 계산을 두 번 하므로
   한 행동에 시뮬레이션 시간이 0.04초 흐릅니다. 코드에서 이 시간도 확인합니다.
5. 두 종료 신호 중 하나라도 참이면 멈춥니다. 다음 에피소드는 `reset()`부터 시작합니다.

## 출력으로 확인하기

시간 제한만 바꾼 두 에피소드에서 처음 두 번의 행동과 막대 각도가 같은지 확인하세요.

| 제한(행동 수) | 멈춘 시점 | 보상 합계 | `terminated` | `truncated` | 이유 |
| --- | --- | --- | --- | --- | --- |
| 2 | 2번째 | 2 | False | True | 막대가 서 있지만 허용한 시간이 끝났습니다. |
| 1000 | 4번째 | 3 | True | False | 각도가 약 −0.294 rad로 기울었습니다. |

이 버전에서는 관측이 유한하고 각도의 절댓값이 0.2 rad 이하이면 보상 1,
그 밖에는 보상 0과 과제 종료 신호를 줍니다. 시간 제한은 별도로 적용됩니다.
코드는 매번 보상을 각도와 `info["reward_survive"]` 양쪽에 대조합니다.

**연습** · 제한을 3으로 바꾸면 어떤 신호가 참일까요? 파일을 수정하지 않고 확인해 보세요.

```sh
uv run --project tutorials --locked python tutorials/03-gymnasium/rollout.py --limit 3
```

세 번째 각도는 약 −0.179 rad이므로 `truncated`만 참입니다. 제한을 4로 바꾸면
막대가 넘어지는 시점과 제한이 겹쳐 둘 다 참입니다.

공식 자료 · [Gymnasium의 MuJoCo 환경 목록과 설치법](https://gymnasium.farama.org/environments/mujoco/) · [Inverted Pendulum 관측 및 행동](https://gymnasium.farama.org/environments/mujoco/inverted_pendulum/)
