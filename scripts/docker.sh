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

# Root inside a rootless daemon is already the host user.
options=(--rm --network none --workdir /src)
if [[ $(docker info --format '{{json .SecurityOptions}}') != *rootless* ]]; then
    options+=(--user "$(id -u):$(id -g)" --env HOME=/tmp)
fi
if [[ -t 0 && -t 1 ]]; then
    options+=(-it)
fi
if [[ ${1:-} == replay || ${1:-} == judge ]]; then
    mapfile -t inputs < <(grep -Ev '^[[:space:]]*(#|$)' docker/inputs.list)
    if ! sha256sum "${inputs[@]}" | diff -q - <(docker run --rm --network none \
            --entrypoint cat "$image" /opt/robo-cleaner/inputs.sha256); then
        echo "The image is out of date. Run: bash scripts/docker.sh build" >&2
        exit 1
    fi
fi
if [[ ${1:-} == replay ]]; then
    shift
    headless=false
    latest=false
    recheck=false
    compare=false
    for option in "$@"; do
        case "$option" in
            --headless) headless=true ;;
            --recheck) recheck=true ;;
            --compare) compare=true ;;
            --latest) latest=true ;;
            *) echo "Usage: bash scripts/docker.sh replay [--compare | --recheck [--latest]] [--headless]" >&2; exit 2 ;;
        esac
    done
    if [[ $compare == true ]]; then
        if [[ $recheck == true || $latest == true ]]; then
            echo "--compare cannot be combined with --recheck or --latest." >&2
            exit 2
        fi
        if [[ ! -f results/compare/compare.json ]]; then
            echo "Missing comparison. Run scripts/compare_episodes.py first." >&2
            exit 1
        fi
        options+=(--mount "type=bind,src=$PWD/results/compare/compare.json,dst=/input/compare.json,readonly")
    fi
    if [[ $latest == true ]]; then
        if [[ $recheck != true ]]; then
            echo "--latest requires --recheck." >&2
            exit 2
        fi
        if [[ ! -f results/recheck/latest.json || ! -f logs/events.jsonl ]]; then
            echo "Missing recheck log or photos. Run scripts/bin_recheck.py first." >&2
            exit 1
        fi
        options+=(--mount "type=bind,src=$PWD/results/recheck,dst=/input/recheck,readonly"
                  --mount "type=bind,src=$PWD/logs/events.jsonl,dst=/input/events.jsonl,readonly")
    fi
    # Replay never needs write access to the host checkout.
    options+=(--init)
    if [[ $headless == false ]]; then
        if [[ ! ${DISPLAY:-} =~ ^:([0-9]+)(\.0)?$ || ! -S /tmp/.X11-unix/X${BASH_REMATCH[1]} ]]; then
            echo "No local X11 display. Enable WSLg or run: bash scripts/docker.sh replay --headless" >&2
            exit 1
        fi
        options+=(--env DISPLAY --mount "type=bind,src=$(realpath /tmp/.X11-unix),dst=/tmp/.X11-unix,readonly")
    fi
    set -- bash docker/replay.sh "$@"
else
    options+=(--mount "type=bind,src=$PWD,dst=/src")
    if [[ ${1:-} == judge ]]; then
        shift
        options+=(--env "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST")
        set -- python3 docker/check_judge.py "$@"
    elif [[ ${1:-} == check ]]; then
        set -- bash docker/check.sh
    fi
fi
exec docker run "${options[@]}" "$image" "$@"
