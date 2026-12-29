"""Hear the angle of the bar and send what a camera that measures distances sees."""

import mujoco
import rclpy
from sensor_msgs.msg import JointState, PointCloud2
from sensor_msgs_py.point_cloud2 import create_cloud_xyz32
from std_msgs.msg import Header

CAMERA = "front"  # the name of the camera in desk.xml: front or top
WIDTH = 160  # pixels
HEIGHT = 120  # pixels
FOCAL = HEIGHT / 1.0  # pixels that 1 m covers at a distance of 1 m: here 120, not 240
PERIOD = 0.2  # s from one Point Cloud to the next

# A copy of the Scene, as in camera.py, but this renderer measures distances.
model = mujoco.MjModel.from_xml_path("tutorials/00-rviz/desk.xml")
data = mujoco.MjData(model)
renderer = mujoco.Renderer(model, HEIGHT, WIDTH)
renderer.enable_depth_rendering()  # metres instead of colours

rclpy.init()
node = rclpy.create_node("points")
publisher = node.create_publisher(PointCloud2, f"camera/{CAMERA}/points", 1)
header = Header(frame_id=f"camera_{CAMERA}")  # every point is measured from here


# When a state arrives: turn the bar of the copy to the same angle.
def follow(state):
    data.joint("pivot").qpos[0] = state.position[0]
    header.stamp = state.header.stamp


# Every 0.2 s: turn each pixel and its distance into a point.
def measure():
    mujoco.mj_forward(model, data)
    renderer.update_scene(data, CAMERA)
    depth = renderer.render()  # 120 rows of 160 distances
    points = []
    for row in range(HEIGHT):
        for column in range(WIDTH):
            z = depth[row][column]  # m along the view
            x = (column - (WIDTH - 1) / 2) / FOCAL * z  # m to the right
            y = (row - (HEIGHT - 1) / 2) / FOCAL * z  # m down
            points.append([x, y, z])
    publisher.publish(create_cloud_xyz32(header, points))


node.create_subscription(JointState, "joint_states", follow, 1)
node.create_timer(PERIOD, measure)
print("points ready", flush=True)  # show it at once
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("points stopped")
