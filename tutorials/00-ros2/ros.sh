# Prepare one terminal for the ROS 2 lessons. Type this in every new terminal,
# in the repository root:
#
#     source tutorials/00-ros2/ros.sh

# Check first. Each message says what to do.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    echo "Type source, not bash:  source tutorials/00-ros2/ros.sh" >&2
    exit 1
fi
if [[ ! -f tutorials/00-ros2/ros.sh ]]; then
    echo "Go to the repository root first (cd), then source this file again." >&2
    return 1
fi
if [[ ! -r /opt/ros/lyrical/setup.bash ]]; then
    echo "ROS 2 Lyrical is not installed here. See tutorials/ros2.md." >&2
    return 1
fi
if ! command -v uv >/dev/null; then
    echo "uv is not installed here. See tutorials/README.md." >&2
    return 1
fi
if [[ $(command -v python3) != /usr/bin/python3 ]]; then
    echo "ROS 2 needs /usr/bin/python3, but python3 is $(command -v python3) here." >&2
    echo "Type deactivate, or open a new terminal. Then source this file again." >&2
    return 1
fi

# 1. Tell this terminal where the ros2 command and the ROS 2 modules are.
source /opt/ros/lyrical/setup.bash

# 2. Hear only programs on this computer that use the same number.
export ROS_DOMAIN_ID=42 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST

# 3. Let Python name the line that puts a wrong kind of value into a message.
export ROS_PYTHON_CHECK_FIELDS=1

# 4. Linux has two ways to open a window, X11 and Wayland, and RViz2 can draw only
#    through X11. In WSL 2 it has to be told so. The name of X11 here is xcb.
export QT_QPA_PLATFORM=xcb

# 5. uv keeps MuJoCo in a folder of its own. Add that folder to the places
#    where python3 looks for modules. The first time, uv downloads MuJoCo.
packages=$(uv run --project tutorials --locked python -c "import site; print(site.getsitepackages()[0])")
if [[ ! -d $packages/mujoco ]]; then
    echo "MuJoCo is missing. Read the message above. On Ubuntu go online and type:" >&2
    echo "  uv sync --project tutorials --locked" >&2
    return 1
fi
if [[ :$PYTHONPATH: != *:$packages:* ]]; then
    export PYTHONPATH=$PYTHONPATH:$packages
fi

# 6. These folders are for python3 only. The Python that uv starts would stumble
#    over them, so uv does not get to see them. uv run then works here as well.
uv() {
    env -u PYTHONPATH uv "$@"
}

# 7. Load both in one program and say so.
python3 -c "import mujoco, rclpy; print('ROS 2 $ROS_DISTRO and MuJoCo', mujoco.__version__, 'ready')"
