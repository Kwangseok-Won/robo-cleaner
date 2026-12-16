"""Move the gripper of a simulated Fetch robot to the goal."""

import gymnasium as gym
import gymnasium_robotics
import numpy as np

gym.register_envs(gymnasium_robotics)


def reach(gain: float) -> bool:
    with gym.make("FetchReach-v4") as env:
        obs, _ = env.reset(seed=7)
        assert env.observation_space.contains(obs)
        first_hit = None
        total = 0.0
        print(f"gain={gain} target={obs['desired_goal'].round(3)}")

        horizon = env.spec.max_episode_steps
        for step in range(1, horizon + 1):
            # Command proportional to the remaining error, clipped to each axis range.
            error = obs["desired_goal"] - obs["achieved_goal"]
            action = np.zeros(4, dtype=np.float32)
            action[:3] = np.clip(gain * error, -1, 1)
            assert env.action_space.contains(action)

            obs, reward, terminated, truncated, info = env.step(action)
            assert env.observation_space.contains(obs)
            actual, target = obs["achieved_goal"], obs["desired_goal"]
            distance = np.linalg.norm(target - actual)
            success = bool(info["is_success"])
            assert np.isfinite(distance)
            assert success == (distance < 0.05)
            assert reward == env.unwrapped.compute_reward(actual, target, info)
            total += reward

            if success and first_hit is None:
                first_hit = step
            if step in (1, first_hit) or terminated or truncated:
                print(
                    f"  step={step} distance={distance:.4f} m "
                    f"reward={int(reward)} {success=}"
                )
            if terminated or truncated:
                print(f"  {first_hit=} total={total:.0f} {terminated=} {truncated=}")
                assert truncated and not terminated and step == horizon
                return success
        raise RuntimeError(
            "The time limit was reached, but neither terminated nor truncated was true."
        )


if __name__ == "__main__":
    stationary = reach(gain=0)
    controlled = reach(gain=15)
    assert not stationary and controlled
