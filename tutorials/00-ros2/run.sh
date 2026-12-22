#!/usr/bin/env bash
# Prepare the terminal and start the programs of lesson 7 together:
#   bash tutorials/00-ros2/run.sh
#   bash tutorials/00-ros2/run.sh rviz:=true
# Or test them without a window. The last line is PASS nodes:
#   bash tutorials/00-ros2/run.sh --check
set -eo pipefail
cd "$(dirname "$0")/../.."
source tutorials/00-ros2/ros.sh

if [[ ${1:-} == --check ]]; then
    exec python3 -u tutorials/00-ros2/check.py
fi
exec ros2 launch tutorials/00-ros2/pendulum.launch.yaml "$@"
