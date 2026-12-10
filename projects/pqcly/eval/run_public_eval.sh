#!/usr/bin/env bash
# Public-benchmark eval: base vs merged SFT adapter on the 10 harvested public
# repo tasks (PQCMigrate-Bench source repos), same mechanical verifier, k=1.
set -euo pipefail
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
cd /workspace
python -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-qwen3.6-35b-lora', local_dir='/workspace/adapter_repo', token='$HF_TOKEN')"

python /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged

cd /workspace/code/eval
python run_eval.py --model Qwen/Qwen3.6-35B-A3B --merged /workspace/merged \
  --tasks public_repo_tasks.json --k 1 --skip-base --max-new 16384 --out /workspace/public_results.json

python - <<'EOF'
import os
from huggingface_hub import upload_file
upload_file(path_or_fileobj="/workspace/public_results.json", path_in_repo="eval/public_results.json",
            repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=os.environ["HF_TOKEN"])
print("public results uploaded")
EOF
