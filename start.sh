#!/bin/sh
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/sochen ] || exec ./install.sh "$@"
exec .venv/bin/sochen "$@"
