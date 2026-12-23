#!/usr/bin/env bash
# Test all worlds of the eight lessons without a window. The last line is PASS gazebo:
#   bash tutorials/00-gazebo/run.sh --check
set -eo pipefail
cd "$(dirname "$0")/../.."
if [[ ${1:-} != --check ]]; then
    echo "Type: bash tutorials/00-gazebo/run.sh --check" >&2
    exit 1
fi
source tutorials/00-gazebo/gz.sh
exec python3 -u tutorials/00-gazebo/check.py
