"""Compare the numbers in a Scene file with places in the world."""

import mujoco

file = "tutorials/00-mujoco/table.xml"
names = ["table", "cup", "other_cup"]

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
mujoco.mj_forward(model, data)

for name in names:
    print(name)
    print("  pos ", model.body(name).pos)
    print("  xpos", data.body(name).xpos.round(3))

print("handle")
print("  pos ", model.site("handle").pos)
print("  xpos", data.site("handle").xpos.round(3))
