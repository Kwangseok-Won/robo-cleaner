#!/bin/sh
# From the repository root: sh tutorials/check.sh [00|01|model|control|02|03|04|05|camera|cuda|all]
set -eu
cd "$(dirname "$0")/.."
unset PYTHONOPTIMIZE

# A fresh checkout has no .menagerie. The control lab and chapters 03 and 04 do not need the arm.
case "${1:-all}" in
    all|00|01|model|02|camera|cuda) uv run --locked python scripts/fetch_model.py ;;
esac

check_chapter() {
    echo "== $1 =="
    case "$1" in
        00) uv run --locked python tutorials/00-mujoco/check.py ;;
        01) uv run --locked python tutorials/01-mujoco/step.py ;;
        model)
            uv run --locked python tutorials/01-mujoco/swing.py
            uv run --locked python tutorials/01-mujoco/inspect_scene.py
            uv run --project tutorials --locked python tutorials/01-mujoco/convert.py
            ;;
        control) uv run --locked python tutorials/01-control/track.py ;;
        02) uv run --project tutorials --locked python tutorials/02-warp/batch.py --device cpu ;;
        03) uv run --project tutorials --locked python tutorials/03-gymnasium/rollout.py ;;
        04) uv run --project tutorials/04-robotics --locked python tutorials/04-robotics/reach.py ;;
        05) uv run --locked python tutorials/05-dynamics/lab.py ;;
        camera) uv run --locked python tutorials/05-camera/project.py ;;
        cuda) uv run --project tutorials --locked python tutorials/02-warp/batch.py --device cuda:0 ;;
        *) echo "usage: sh tutorials/check.sh [00|01|model|control|02|03|04|05|camera|cuda|all]" >&2; exit 2 ;;
    esac
    echo "PASS $1"
}

case "${1:-all}" in
    all)
        for chapter in 00 01 model control 02 03 04 05 camera; do check_chapter "$chapter"; done
        echo "CPU labs done. Run the GPU check separately: sh tutorials/check.sh cuda"
        ;;
    *) check_chapter "$1" ;;
esac
