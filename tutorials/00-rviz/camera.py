"""Hear the angle of the bar and send photographs of it, as a camera would."""

import array

import mujoco
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import CameraInfo, Image, JointState

CAMERA = "front"  # the name of the camera in desk.xml: front or top
SEND_AGAIN = True  # True: a lost photograph is sent again. False: each is sent once.
WIDTH = 320  # pixels
HEIGHT = 240  # pixels
PERIOD = 0.1  # s from one photograph to the next

# A copy of the Scene, only to be photographed. The angle comes from the topic.
model = mujoco.MjModel.from_xml_path("tutorials/00-rviz/desk.xml")
data = mujoco.MjData(model)
renderer = mujoco.Renderer(model, HEIGHT, WIDTH)  # draws without a window

# The node, and what it promises to all who listen. At most 1 photograph waits.
rclpy.init()
node = rclpy.create_node("camera")
promise = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE)
if not SEND_AGAIN:
    promise.reliability = ReliabilityPolicy.BEST_EFFORT
publisher = node.create_publisher(Image, f"camera/{CAMERA}/image_raw", promise)

# The same in every photograph. rgb8: red, green, blue. step: numbers in one row.
image = Image(width=WIDTH, height=HEIGHT, encoding="rgb8", step=3 * WIDTH)
image.header.frame_id = f"camera_{CAMERA}"

# For lesson 9: with its fovy this camera sees 1.0 m from top to bottom, 1 m away.
FOCAL = HEIGHT / 1.0  # pixels that 1 m covers at a distance of 1 m
cx = (WIDTH - 1) / 2  # the middle column, 159.5: columns run from 0 to 319
cy = (HEIGHT - 1) / 2  # the middle row, 119.5
info = CameraInfo(header=image.header, width=WIDTH, height=HEIGHT)  # the same header
info.k = [FOCAL, 0.0, cx, 0.0, FOCAL, cy, 0.0, 0.0, 1.0]
info.p = [FOCAL, 0.0, cx, 0.0, 0.0, FOCAL, cy, 0.0, 0.0, 0.0, 1.0, 0.0]
info_publisher = node.create_publisher(CameraInfo, f"camera/{CAMERA}/camera_info", 1)


# When a state arrives: turn the bar of the copy to the same angle.
def follow(state):
    data.joint("pivot").qpos[0] = state.position[0]
    image.header.stamp = state.header.stamp


# Every 0.1 s: take a photograph and send it.
def photograph():
    mujoco.mj_forward(model, data)
    renderer.update_scene(data, CAMERA)
    picture = renderer.render()  # 240 rows, 320 columns, 3 numbers for each pixel
    image.data = array.array("B", picture.tobytes())  # all of them, one after the other
    publisher.publish(image)
    info_publisher.publish(info)


node.create_subscription(JointState, "joint_states", follow, 1)
node.create_timer(PERIOD, photograph)
print("camera ready", flush=True)  # show it at once
try:
    rclpy.spin(node)
except KeyboardInterrupt:
    print("camera stopped")
