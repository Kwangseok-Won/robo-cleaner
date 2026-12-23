"""Print how far the table and the two blocks are from the camera above them."""

import mujoco

WIDTH = 160  # pixels
HEIGHT = 120  # pixels

# The camera top of desk.xml looks straight down from a height of 0.8 m.
model = mujoco.MjModel.from_xml_path("tutorials/00-rviz/desk.xml")
data = mujoco.MjData(model)
mujoco.mj_forward(model, data)
renderer = mujoco.Renderer(model, HEIGHT, WIDTH)  # draws without a window
renderer.enable_depth_rendering()  # distances in metres instead of colours
renderer.update_scene(data, "top")
depth = renderer.render()

# Rows are counted from the top, columns from the left. Both begin with 0.
print(f"row 83, column 56   blue block  {depth[83][56]:.3f} m")
print(f"row 83, column 80   table       {depth[83][80]:.3f} m")
print(f"row 83, column 103  red block   {depth[83][103]:.3f} m")
