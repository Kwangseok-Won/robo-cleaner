#!/usr/bin/env bash
# Run the bundled recording and RViz in one isolated container.
set -euo pipefail
cd /src

mode=show
demo=bin8
config=bin8
latest=false
remap=()
for option in "$@"; do
    case "$option" in
        --compare) config=compare ;;
        --recheck) demo=recheck; remap=(-r /episode/overview:=/camera/top/image_raw) ;;
        --latest) latest=true ;;
        --headless) mode=headless ;;
        --verify) mode=verify ;;
        *) echo "Unsupported replay option: $option" >&2; exit 2 ;;
    esac
done
if [[ $config == compare ]]; then
    if [[ $demo == recheck || $latest == true ]]; then
        echo "--compare cannot be combined with --recheck or --latest." >&2
        exit 2
    fi
    demo=compare
fi
if [[ $latest == true && $demo != recheck ]]; then
    echo "--latest requires --recheck." >&2
    exit 2
fi
if [[ $mode == headless ]]; then
    # Keep xvfb-run out of PID 1 so it receives the X server's ready signal.
    exec timeout -k 5 75 xvfb-run -a -s "-screen 0 1280x800x24 -nolisten tcp" \
        bash docker/replay.sh "$@" --verify
fi

export LIBGL_ALWAYS_SOFTWARE=1 QT_QPA_PLATFORM=xcb QT_X11_NO_MITSHM=1
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
HOME=$(mktemp -d)
export HOME
mkdir "$HOME/.rviz2"
echo '{}' > "$HOME/.rviz2/persistent_settings"

bag="docker/demo/${demo}.mcap"
if [[ $latest == true ]]; then
    bag=$(python3 docker/recheck_bag.py /input/recheck /input/events.jsonl "$HOME/recheck")
elif [[ $demo == compare ]]; then
    # play_episode.py builds a temporary MCAP from the logged pair.
    bag="$HOME/compare"
fi
rviz2 -d "/src/docker/demo/$config.rviz" --ros-args "${remap[@]}" -p use_sim_time:=true &
viewer=$!
trap 'kill "$viewer" 2>/dev/null || true; wait "$viewer" 2>/dev/null || true' EXIT
trap 'exit 130' INT TERM

# Check real subscriptions before sending the single set of initial events.
python3 -u docker/play_episode.py "$viewer" "$mode" "$demo" "$bag"
if [[ $mode == show ]]; then
    echo "Close RViz to finish."
    wait "$viewer"
fi
