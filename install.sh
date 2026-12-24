#!/bin/sh
# מתקין את התוכנה ומפעיל אותה, ב-Mac וב-Linux
set -e
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
extra=""
command -v nvidia-smi >/dev/null && extra="--extra gpu"
uv sync --python 3.12 $extra
exec ./start.sh "$@"
