#!/usr/bin/env bash
set -euo pipefail
cd /workspace
if [ ! -d /workspace/merged ]; then
  python3 -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-merged', local_dir='/workspace/merged', token='$HF_TOKEN')"
fi
python3 -m pip install -q pandas pyarrow 2>&1 | tail -1 || true
cd /workspace/code/eval
CODE_BENCH_CH=8 python3 -u run_more_bench.py --bench "$BENCH" --model /workspace/merged --tag "$TAG" --max-new "${MAXNEW:-512}" --crux-n "${CRUXN:-400}" --out "/workspace/more_bench_$TAG.json"
