#!/usr/bin/env bash
# Prepare the terminal and start the window, the bar and the goal bar of lesson 7 together:
#   bash tutorials/00-rviz/run.sh
# Or test the files and programs of all ten lessons without a window. The last line is PASS rviz:
#   bash tutorials/00-rviz/run.sh --check
set -eo pipefail
cd "$(dirname "$0")/../.."
source tutorials/00-ros2/ros.sh

if [[ ${1:-} == --check ]]; then
    # MuJoCo takes photographs through the screen. Where there is none, as in Docker,
    # it can do so in another way.
    if [[ -z ${DISPLAY:-}${WAYLAND_DISPLAY:-} ]]; then
        export MUJOCO_GL=egl
    fi
    exec python3 -u tutorials/00-rviz/check.py
fi
exec ros2 launch tutorials/00-rviz/goal.launch.yaml "$@"
