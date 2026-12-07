#!/usr/bin/env bash
docker run -it --rm --network none -v "${PWD}:/src" -w /src python-book-ros:lyrical-sys # run on WSL2