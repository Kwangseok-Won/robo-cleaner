#!/usr/bin/env bash
# Run the pendulum from any directory on Ubuntu with ROS 2 Lyrical.
set -eo pipefail
cd "$(dirname "$0")/../.."
case "$#:${1:-}" in
    0:|1:--check) ;;
    *) echo "Usage: bash tutorials/08-bridge/run.sh [--check]" >&2; exit 2 ;;
esac

if [[ ! -r /opt/ros/lyrical/setup.bash ]]; then
    echo "Install ROS 2 Lyrical first. See tutorials/ros2.md." >&2
    exit 1
fi
# shellcheck source=/dev/null
source /opt/ros/lyrical/setup.bash
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-42}
if [[ ${1:-} == --check ]]; then
    export GZ_PARTITION="pendulum_test_$$"
    export ROS_DOMAIN_ID=$((50 + $$ % 50))
fi
for tool in gz ros2 setsid; do
    if ! command -v "$tool" >/dev/null; then
        echo "Missing $tool. See tutorials/ros2.md." >&2
        exit 1
    fi
done
echo "ROS_DOMAIN_ID=$ROS_DOMAIN_ID"
echo "GZ_PARTITION=${GZ_PARTITION:-default}"

# Each background job owns a process group, including children of ros2 and gz.
groups=()
stop_labs() {
    local group
    for group in "${groups[@]}"; do
        kill -TERM -- "-$group" 2>/dev/null || true
    done
    for _ in {1..30}; do
        local running=0
        for group in "${groups[@]}"; do
            if kill -0 -- "-$group" 2>/dev/null; then running=1; fi
        done
        if (( ! running )); then break; fi
        sleep 0.1
    done
    for group in "${groups[@]}"; do
        kill -KILL -- "-$group" 2>/dev/null || true
    done
    wait || true
}
trap stop_labs EXIT
trap 'exit 130' INT TERM

start() {
    setsid "$@" &
    groups+=("$!")
}
start gz sim -s -r "$PWD/tutorials/06-gazebo/pendulum.sdf"
start ros2 run ros_gz_bridge parameter_bridge --ros-args \
    -p config_file:="$PWD/tutorials/08-bridge/bridge.yaml"
start ros2 run robot_state_publisher robot_state_publisher --ros-args \
    -p robot_description:="$(cat tutorials/07-rviz/pendulum.urdf)" \
    -p use_sim_time:=true

if [[ ${1:-} == --check ]]; then
    /usr/bin/python3 tutorials/08-bridge/check.py
else
    echo "Send commands from a second terminal. Close RViz to stop."
    export QT_QPA_PLATFORM=xcb  # RViz2 draws only through X11. In WSL 2 it has to be told so.
    start rviz2 -d tutorials/07-rviz/pendulum.rviz --ros-args -p use_sim_time:=true
    wait -n "${groups[@]}"
fi
