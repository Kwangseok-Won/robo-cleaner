"""Make a box in three sizes and read the mass that MuJoCo works out for it."""

import mujoco

for half in (0.05, 0.1, 0.2):  # m, half of the edge
    text = f"""
    <mujoco>
      <worldbody>
        <body name="box">
          <freejoint/>
          <geom type="box" size="{half} {half} {half}"/>
        </body>
      </worldbody>
    </mujoco>
    """
    model = mujoco.MjModel.from_xml_string(text)
    edge = 2 * half
    mass = model.body("box").mass[0]
    print(f"size {half:.2f}  edge {edge:.1f} m  mass {mass:.1f} kg")
