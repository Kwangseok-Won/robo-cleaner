"""Open scene v0 with the arm in the MuJoCo viewer. It needs a screen.

Usage (from the repository root):
    uv run python scripts/view_scene.py
    uv run python scripts/view_scene.py ready

The name is the start posture, standby or ready. scripts/render_scene.py writes a
picture without a screen.
"""

import sys

import mujoco
import mujoco.viewer

from robo_cleaner.io.sim import load_model


def main() -> None:
    model = load_model()
    data = mujoco.MjData(model)
    posture = sys.argv[1] if len(sys.argv) > 1 else "standby"
    mujoco.mj_resetDataKeyframe(model, data, model.key(posture).id)
    mujoco.viewer.launch(model, data)


if __name__ == "__main__":
    main()
