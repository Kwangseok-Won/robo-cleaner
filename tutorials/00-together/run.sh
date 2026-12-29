#!/usr/bin/env bash
# Prepare the terminal and start the programs of lesson 6 together:
#   bash tutorials/00-together/run.sh
#   bash tutorials/00-together/run.sh sim:=mujoco rviz:=true
# Or test the programs of all seven lessons without a window. The last line is PASS together:
#   bash tutorials/00-together/run.sh --check
set -eo pipefail
cd "$(dirname "$0")/../.."
source tutorials/00-gazebo/gz.sh

if [[ ${1:-} == --check ]]; then
    exec python3 -u tutorials/00-together/check.py
fi
exec ros2 launch tutorials/00-together/robot.launch.yaml "$@"
