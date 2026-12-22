"""Let one second pass in four Scenes that differ by a line or two."""

import mujoco

BALL_ALONE = """
<mujoco>
  <worldbody>
    <geom name="ball" type="sphere" size="0.1" pos="0 0 1"/>
  </worldbody>
</mujoco>
"""

IN_A_BODY = """
<mujoco>
  <worldbody>
    <body pos="0 0 1">
      <geom name="ball" type="sphere" size="0.1"/>
    </body>
  </worldbody>
</mujoco>
"""

WITH_FREEJOINT = """
<mujoco>
  <worldbody>
    <body pos="0 0 1">
      <freejoint/>
      <geom name="ball" type="sphere" size="0.1"/>
    </body>
  </worldbody>
</mujoco>
"""

WITH_FLOOR = """
<mujoco>
  <worldbody>
    <geom name="floor" type="plane" size="1 1 0.1"/>
    <body pos="0 0 1">
      <freejoint/>
      <geom name="ball" type="sphere" size="0.1"/>
    </body>
  </worldbody>
</mujoco>
"""

SCENES = {
    "1 ball alone": BALL_ALONE,
    "2 in a body": IN_A_BODY,
    "3 with freejoint": WITH_FREEJOINT,
    "4 with floor": WITH_FLOOR,
}

print("height of the ball after 1 second")
for name, text in SCENES.items():
    model = mujoco.MjModel.from_xml_string(text)
    data = mujoco.MjData(model)
    mujoco.mj_step(model, data, nstep=500)
    mujoco.mj_forward(model, data)
    height = data.geom("ball").xpos[2]
    print(f"{name:18}{height:7.3f} m")
