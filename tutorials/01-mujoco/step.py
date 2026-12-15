"""Compare heights of a free-falling ball and a block on the desk over the same time."""

import argparse
import math
from pathlib import Path

import mujoco

SCENE = Path(__file__).resolve().parents[2] / "scenes" / "desk_v0.xml"
BALL = """
<mujoco>
  <option timestep="0.005" gravity="0 0 -9.81"/>
  <worldbody>
    <body name="ball" pos="0 0 0.5">
      <freejoint/>
      <geom type="sphere" size="0.02" mass="0.1"/>
    </body>
  </worldbody>
</mujoco>
"""


def observe(
    model: mujoco.MjModel, body: str, steps: int, key: str | None = None
) -> tuple[float, float]:
    data = mujoco.MjData(model)
    if key is not None:
        mujoco.mj_resetDataKeyframe(model, data, model.key(key).id)
    mujoco.mj_forward(model, data)
    start = float(data.body(body).xpos[2])

    for _ in range(steps):
        mujoco.mj_step(model, data)

    # Recompute the world position of the body from the updated joint state.
    mujoco.mj_forward(model, data)
    end = float(data.body(body).xpos[2])
    print(f"{body}: t={data.time:.3f} s, z={start:.5f} -> {end:.5f} m")
    if not math.isclose(data.time, steps * model.opt.timestep):
        raise RuntimeError("Check the simulation time and the number of steps.")
    return start, end


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, choices=(10, 20, 40), default=20)
    steps = parser.parse_args().steps

    ball = mujoco.MjModel.from_xml_string(BALL)
    start, end = observe(ball, "ball", steps)
    if not 0 < end < start:
        raise RuntimeError("Check the initial position of the ball and gravity.")

    desk = mujoco.MjModel.from_xml_path(str(SCENE))
    start, end = observe(desk, "block_blue_0", steps, "ready")
    if not math.isclose(start, 0.415) or not math.isclose(end, start, abs_tol=0.001):
        raise RuntimeError(
            "The initial height or the height change of the blue block is unexpected."
        )


if __name__ == "__main__":
    main()
