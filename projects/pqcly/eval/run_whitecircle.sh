#!/usr/bin/env bash
set -euo pipefail
cd /workspace
pip install -q tilelang whitecircle 2>/dev/null | tail -1 || true
python -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-qwen3.6-35b-lora', local_dir='/workspace/adapter_repo', token='$HF_TOKEN')"
python /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged

cd /workspace/code/eval
# adapter-only, k=1, saves raw generations for White Circle policy scoring
python run_eval.py --model Qwen/Qwen3.6-35B-A3B --merged /workspace/merged --k 1 --skip-base --out /workspace/results_gens.json

# policy scoring: mechanical checks + White Circle API (WHITECIRCLE_API_KEY secret)
python whitecircle_score.py /workspace/results_gens.json --out /workspace/whitecircle_scores.json || \
  python whitecircle_score.py /workspace/results_gens.json

python - <<'EOF'
import os
from huggingface_hub import upload_file
for src, dest in (("/workspace/results_gens.json", "eval/results_gens.json"),
                  ("/workspace/whitecircle_scores.json", "eval/whitecircle_scores.json")):
    if os.path.exists(src):
        upload_file(path_or_fileobj=src, path_in_repo=dest,
                    repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=os.environ["HF_TOKEN"])
        print("uploaded", dest)
EOF
