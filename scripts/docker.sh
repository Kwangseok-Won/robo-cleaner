#!/usr/bin/env bash
# Run from anywhere. The container uses the checkout that owns this script.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
image=robo-cleaner:lyrical

build() {
    local args=()
    if [[ -n ${SSL_CERT_FILE:-} ]]; then
        args+=(--secret "id=ca_bundle,src=$SSL_CERT_FILE")
    fi
    docker build "${args[@]}" --file docker/Dockerfile --tag "$image" .
}

if [[ ${1:-} == build ]]; then
    build
    exit
fi
if ! docker image inspect "$image" >/dev/null 2>&1; then
    build
fi

mkdir -p .menagerie
# Root inside a rootless daemon is already the host user.
options=(--rm --network none --mount "type=bind,src=$PWD,dst=/src"
         --mount type=volume,dst=/src/.menagerie --workdir /src)
if [[ $(docker info --format '{{json .SecurityOptions}}') != *rootless* ]]; then
    options+=(--user "$(id -u):$(id -g)" --env HOME=/tmp)
fi
if [[ -t 0 && -t 1 ]]; then
    options+=(-it)
fi
if [[ ${1:-} == check ]]; then
    set -- bash docker/check.sh
fi
exec docker run "${options[@]}" "$image" "$@"
