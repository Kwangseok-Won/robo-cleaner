FROM ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d AS uv
FROM ros:lyrical-ros-base@sha256:2c189bf7c3778598c7e3146caaad8a5bef6c68a35994656ba1374248e8bab65f AS ros

# Compile ROS interfaces with system Python. Keep colcon build and log files here.
FROM ros AS interfaces
WORKDIR /ws
COPY ros2/robo_cleaner_interfaces src/robo_cleaner_interfaces
RUN /ros_entrypoint.sh colcon build --merge-install \
    --install-base /opt/robo-cleaner/interfaces --cmake-args -DBUILD_TESTING=OFF

FROM ros
# ROS uses Ubuntu's system Python. Keep the project interpreter separate.
RUN apt-get update -o APT::Update::Error-Mode=any \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --only-upgrade --no-install-recommends \
        linux-libc-dev libc6 libc6-dev libc-bin libc-dev-bin libc-gconv-modules-extra \
        passwd login.defs libdbus-1-3 \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3-numpy python3-scipy \
        ros-lyrical-robot-state-publisher ros-lyrical-joint-state-publisher \
        ros-lyrical-tf2-ros-py ros-lyrical-xacro ros-lyrical-urdfdom-py \
        ros-lyrical-rviz2 ros-lyrical-rosbag2-storage-mcap \
        fonts-dejavu-core xvfb xauth \
        libegl1 libegl-mesa0 libgl1 libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/libexec/uv
COPY --from=interfaces /opt/robo-cleaner/interfaces /opt/robo-cleaner/interfaces
ENV UV_PROJECT_ENVIRONMENT=/opt/robo-cleaner/venv \
    UV_PYTHON_INSTALL_DIR=/opt/robo-cleaner/python \
    MUJOCO_GL=egl
WORKDIR /src
# Only the files listed in Dockerfile.dockerignore enter the build context.
COPY --chmod=u=rwX,go=rX . .
# WSL mounts of NTFS may mark every Python source executable.
RUN --mount=type=secret,id=ca_bundle \
    find scripts src tests docker -type f -name '*.py' -exec chmod a-x {} + \
    && bash docker/prepare.sh
# Run the prepared environment even when /src is a different user's checkout.
ENV UV_OFFLINE=1 UV_NO_SYNC=1
# System ROS Python uses the same pure-Python logger as the uv interpreter.
ENV PYTHONPATH=/src/src
# Source the ROS distribution first, then the installed overlay outside /src.
ENTRYPOINT ["/ros_entrypoint.sh", "bash", "-ec", "source /opt/robo-cleaner/interfaces/local_setup.bash -- && exec \"$@\"", "robo-cleaner"]
CMD ["bash"]
