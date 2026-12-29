#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
out=$(mktemp -d)
echo "Output directory: $out" >&2

python 01_stream.py batches --units 3 > "$out/history.jsonl"
python 01_stream.py batches --units 4 >> "$out/history.jsonl"
python 01_stream.py batches --units "${1:-7}" | tee "$out/latest.jsonl" | tee -a "$out/history.jsonl"
