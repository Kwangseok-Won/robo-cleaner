#!/usr/bin/env bash
# docker/Dockerfile runs this once while it builds the image. It needs the network.
set -euo pipefail
cd /src
if [[ -f /run/secrets/ca_bundle ]]; then
    export SSL_CERT_FILE=/run/secrets/ca_bundle
fi
# uv downloads an interpreter for every environment. Ubuntu's Python belongs to ROS.
# Leave no download cache in the image.
export UV_PYTHON_PREFERENCE=only-managed UV_NO_CACHE=1

# docker/uv keeps each project's environment under /opt/robo-cleaner/envs.
install -m 755 docker/uv /usr/local/bin/uv
uv sync --locked
uv sync --project tutorials --locked
uv sync --project tutorials/04-robotics --locked
uv run --no-sync python scripts/fetch_model.py

# Any user may read the image's copy of the checkout and the model.
chmod -R a+rX .
# docker/check.sh compares this list with the checkout to find a stale image.
list=$(tr -d '\r' < docker/inputs.list | { grep -Ev '^[[:space:]]*(#|$)' || true; })
if [[ -z $list ]]; then
    echo "docker/inputs.list contains no file paths." >&2
    exit 1
fi
mapfile -t inputs <<< "$list"
sha256sum "${inputs[@]}" > /opt/robo-cleaner/inputs.sha256
