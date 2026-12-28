#!/usr/bin/env bash
# Run inside the image via scripts/docker.sh check.
set -euo pipefail
cd /src
# docker/prepare.sh recorded the files that the image was built from (docker/inputs.list).
list=$(tr -d '\r' < docker/inputs.list | { grep -Ev '^[[:space:]]*(#|$)' || true; })
if [[ -z $list ]]; then
    echo "docker/inputs.list contains no file paths." >&2
    exit 1
fi
mapfile -t inputs <<< "$list"
sha256sum "${inputs[@]}" | diff - /opt/robo-cleaner/inputs.sha256 >&2 || {
    echo "The image was built from other files (< checkout, > image)." \
        "Run scripts/docker.sh build on the host." >&2
    exit 1
}
test "$ROS_DISTRO" = lyrical
for package in robot_state_publisher joint_state_publisher tf2_ros_py xacro urdfdom_py rviz2 rosbag2_storage_mcap; do
    ros2 pkg prefix "$package"
done
python3 - <<'PY'
import sys
import numpy
import rclpy
import scipy
import tf2_ros

with rclpy.init():
    node = rclpy.create_node("robo_cleaner_smoke")
    print("ROS 2 Lyrical", sys.version.split()[0], node.get_name())
    node.destroy_node()
PY
ros2 interface show robo_cleaner_interfaces/srv/JudgeEpisode
ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST python3 docker/check_judge.py --isolated
bash docker/replay.sh --headless
bash docker/replay.sh --recheck --headless
# Keep smoke-test output out of the host's bind-mounted checkout.
(
    work=$(mktemp -d)
    trap 'rm -rf -- "$work"' EXIT
    cd "$work"
    uv run --locked --project /src robo-cleaner --seed 0
    uv run --locked --project /src python /src/scripts/multi_bin.py --bins 3 --occupied 6 --tower
)
uv run --locked pytest -q tests
uv run --locked ruff check --no-cache .
uv run --locked python scripts/check_scene.py
uv run --locked python scripts/check_reach.py
uv run --locked python scripts/check_jaw_clearance.py
uv run --locked python scripts/pick_poc.py
uv run --locked python scripts/pick_place.py
uv run --locked python scripts/stack_boxes.py
uv run --locked python scripts/roll_stack.py --angle 180
uv run --locked python scripts/roll_stack.py --angle 90 --return-to-start
uv run --locked python scripts/wrist_place.py bin --angle -90
uv run --locked python scripts/top_box.py bin --angle -90
uv run --locked python scripts/air_turn.py --angle 180
uv run --locked python scripts/check_drive.py
uv run --locked python scripts/check_sensors.py
uv run --locked python scripts/find_blocks.py --layouts 2 --bump
uv run --locked python scripts/compare_views.py --layouts 1
uv run --locked python scripts/pick_by_camera.py --tolerance
uv run --locked python scripts/draw_photos.py /tmp/photos --camera webcam
uv run --locked python scripts/check_camera.py /tmp/photos/webcam
uv run --locked python scripts/render_scene.py --out /tmp/robo-cleaner.png
test -s /tmp/robo-cleaner.png
echo "PASS ROS 2 + MuJoCo"
