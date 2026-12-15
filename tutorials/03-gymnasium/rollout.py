"""Apply the same actions to the same cart and pole, changing only the time limit."""

import argparse

import gymnasium as gym
import numpy as np


def rollout(limit: int) -> tuple[bool, bool]:
    with gym.make("InvertedPendulum-v5", max_episode_steps=limit) as env:
        obs, _ = env.reset(seed=7)
        env.action_space.seed(7)
        assert env.observation_space.contains(obs)
        print(f"limit={limit} initial_angle={obs[1]:+.4f} rad")
        total = 0

        for step in range(1, limit + 1):
            action = env.action_space.sample()
            assert env.action_space.contains(action)
            obs, reward, terminated, truncated, info = env.step(action)
            assert env.observation_space.contains(obs) and np.isfinite(obs).all()
            assert reward == info["reward_survive"] == int(abs(obs[1]) <= 0.2)
            total += reward
            print(
                f"  step={step} action={action[0]:+.3f} "
                f"angle={obs[1]:+.4f} rad reward={reward}"
            )
            if terminated or truncated:
                sim = env.unwrapped
                np.testing.assert_allclose(sim.data.time, step * sim.dt)
                print(f"  {total=} {terminated=} {truncated=}")
                return terminated, truncated
        raise RuntimeError(
            "The time limit was reached, but neither terminated nor truncated was true."
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit", type=int, help="number of actions allowed in one episode"
    )
    args = parser.parse_args()
    if args.limit is None:
        short = rollout(2)
        long = rollout(1000)
        assert short == (False, True) and long == (True, False)
    elif args.limit > 0:
        rollout(args.limit)
    else:
        parser.error("--limit must be a positive integer.")
