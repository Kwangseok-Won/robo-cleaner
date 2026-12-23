# Prepare one terminal for the Gazebo lessons. Type this in every new terminal,
# in the repository root:
#
#     source tutorials/00-gazebo/gz.sh

# Check first. Each message says what to do.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    echo "Type source, not bash:  source tutorials/00-gazebo/gz.sh" >&2
    exit 1
fi
if [[ ! -f tutorials/00-gazebo/gz.sh ]]; then
    echo "Go to the repository root first (cd), then source this file again." >&2
    return 1
fi

# 1. Everything that the ROS 2 lessons need: ROS 2, MuJoCo and uv.
source tutorials/00-ros2/ros.sh || return 1

# 2. Gazebo comes with the ROS 2 packages. Its command is gz.
if ! gz sim --version >/dev/null 2>&1; then
    echo "Gazebo is not installed here. See tutorials/ros2.md." >&2
    return 1
fi

# 3. The lessons need version 10.5 and a gz service that finds the types of its
#    messages by itself. Its help then contains the word Inferred.
if ! printf '10.5\n%s\n' "$(gz sim --version)" | sort -C -V ||
    [[ $(gz service --help) != *Inferred* ]]; then
    echo "Your Gazebo is too old for these lessons. Type: sudo apt update && sudo apt upgrade" >&2
    return 1
fi

# 4. Let the Gazebo programs talk to each other inside this computer only.
export GZ_IP=127.0.0.1

# 5. Say which Gazebo this is.
echo "Gazebo Sim $(gz sim --version) ready"
