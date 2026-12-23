"""Let a ball fall step by step, in plain Python without MuJoCo."""

timestep = 0.1  # s, length of one step
count = 3  # number of steps

time = 0.0  # s
velocity = 0.0  # m/s, minus means downwards
height = 1.0  # m

for _ in range(count):
    velocity = velocity - 9.81 * timestep
    height = height + velocity * timestep
    time = time + timestep
    print(f"t={time:.3f} s  height={height:.4f} m")
