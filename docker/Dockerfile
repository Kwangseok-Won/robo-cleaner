FROM ghcr.io/astral-sh/uv:0.13.9@sha256:d3b601f0c7b118bc1753febf7c41cc80981df678445e0254284eecf84db79a7d AS uv
FROM ros:lyrical-ros-base@sha256:2c189bf7c3778598c7e3146caaad8a5bef6c68a35994656ba1374248e8bab65f
# ROS uses Ubuntu's system Python. Keep the project interpreter separate.
RUN apt-get update -o APT::Update::Error-Mode=any \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3-numpy python3-scipy \
        ros-lyrical-robot-state-publisher ros-lyrical-joint-state-publisher \
        ros-lyrical-tf2-ros-py ros-lyrical-xacro ros-lyrical-urdfdom-py \
        libegl1 libegl-mesa0 libgl1 libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/libexec/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/robo-cleaner/venv \
    UV_PYTHON_INSTALL_DIR=/opt/robo-cleaner/python \
    MUJOCO_GL=egl
WORKDIR /src
# Only the files listed in Dockerfile.dockerignore enter the build context.
COPY --chmod=u=rwX,go=rX . .
RUN --mount=type=secret,id=ca_bundle \
    if [ -f /run/secrets/ca_bundle ]; then export SSL_CERT_FILE=/run/secrets/ca_bundle; fi \
    && /usr/local/libexec/uv sync --locked --no-cache \
    && /opt/robo-cleaner/venv/bin/python scripts/fetch_model.py \
    && chmod -R a+rX .menagerie \
    && install -m 755 docker/uv /usr/local/bin/uv \
    && sha256sum pyproject.toml uv.lock .python-version > /opt/robo-cleaner/inputs.sha256
# Run the prepared environment even when /src is a different user's checkout.
ENV UV_OFFLINE=1 UV_NO_SYNC=1
CMD ["bash"]
