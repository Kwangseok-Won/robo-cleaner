"""Write one number of a sensor into a CSV file, 100 times in one second."""

import mujoco

file = "tutorials/00-mujoco/phone.xml"
start = "drop"  # the keyframe to start from
sensor = "acc"  # the sensor to read
number = 2  # which of its numbers, counted from 0
output = "logs/drop.csv"

model = mujoco.MjModel.from_xml_path(file)
data = mujoco.MjData(model)
mujoco.mj_resetDataKeyframe(model, data, model.key(start).id)
mujoco.mj_forward(model, data)

with open(output, "w") as log:
    print(f"time_s,{sensor}", file=log)
    for _ in range(100):
        mujoco.mj_step(model, data, nstep=5)  # 5 steps of 0.002 s
        mujoco.mj_forward(model, data)
        value = data.sensor(sensor).data[number]
        print(f"{data.time:.3f},{value:.4f}", file=log)

print("wrote", output)
