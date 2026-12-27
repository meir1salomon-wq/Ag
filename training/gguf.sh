#!/bin/sh
# gguf.sh <תיקיית המתאם> <קובץ יעד>. LLAMA: תיקיית הקוד של llama.cpp, BASE: המודל המקורי
PYTHONPATH="$LLAMA/gguf-py" python "$LLAMA/convert_lora_to_gguf.py" --base "${BASE:-/opt/train/base}" --outtype f16 --outfile "$2" "$1"
