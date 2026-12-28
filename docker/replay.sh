#!/usr/bin/env bash
# Run the bundled recording and RViz in one isolated container.
set -euo pipefail
cd /src

if [[ ${1:-} == --headless ]]; then
    # Keep xvfb-run out of PID 1 so it receives the X server's ready signal.
    exec timeout -k 5 75 xvfb-run -a -s "-screen 0 1280x800x24 -nolisten tcp" \
        bash docker/replay.sh --verify
fi

export LIBGL_ALWAYS_SOFTWARE=1 QT_QPA_PLATFORM=xcb QT_X11_NO_MITSHM=1
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
HOME=$(mktemp -d)
export HOME
mkdir "$HOME/.rviz2"
echo '{}' > "$HOME/.rviz2/persistent_settings"

rviz2 -d /src/docker/demo/bin8.rviz --ros-args -p use_sim_time:=true &
viewer=$!
trap 'kill "$viewer" 2>/dev/null || true; wait "$viewer" 2>/dev/null || true' EXIT
trap 'exit 130' INT TERM

# Check real subscriptions before sending the single set of initial events.
python3 -u docker/play_episode.py "$viewer" "${1:-}"
if [[ ${1:-} != --verify ]]; then
    echo "Close RViz to finish."
    wait "$viewer"
fi
