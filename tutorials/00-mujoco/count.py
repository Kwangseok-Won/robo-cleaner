"""Count what a Scene file holds."""

import mujoco

file = ".menagerie/models/robotstudio_so101-8b739c94709abfe1/scene.xml"

model = mujoco.MjModel.from_xml_path(file)
print("bodies         ", model.nbody)
print("shapes         ", model.ngeom)
print("joints         ", model.njnt)
print("numbers in qpos", model.nq)
print("ways to move   ", model.nv)
print("actuators      ", model.nactuator)
