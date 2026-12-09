#!/usr/bin/env bash
set -euo pipefail
cd /workspace
pip install -q tilelang 2>&1 | tail -1 || true
python -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-qwen3.6-35b-lora', local_dir='/workspace/adapter_repo', token='$HF_TOKEN')"

# Fold the MIXED (attention + EP expert) LoRA adapter into the base: stock PEFT
# refuses LORA_WITH_EP_EXPERT_LORA by design, so we evaluate the merged model.
python /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged

cd /workspace/code/eval
python run_eval.py --model Qwen/Qwen3.6-35B-A3B --merged /workspace/merged --k 4 --out /workspace/results.json
python - <<'EOF'
import os
from huggingface_hub import upload_file
upload_file(path_or_fileobj="/workspace/results.json", path_in_repo="eval/results.json",
            repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=os.environ["HF_TOKEN"])
print("results uploaded")
EOF
