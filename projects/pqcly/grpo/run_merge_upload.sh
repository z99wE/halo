#!/usr/bin/env bash
# Merge the SFT adapter into the base and upload sf0Jmn/pqcly-merged.
# Runs in halo:hopper-1.3.0 (full halo package). CPU-only work, GPU flavor
# only because the trainer image needs one; ~20 min.
set -euo pipefail
cd /workspace
pip install -q tilelang 2>/dev/null | tail -1 || true
python3 - <<'EOF'
import os
from huggingface_hub import snapshot_download
tok = os.environ["HF_TOKEN"]
snapshot_download("sf0Jmn/pqcly-qwen3.6-35b-lora", local_dir="/workspace/adapter_repo", token=tok)
print("adapter downloaded", flush=True)
EOF
python3 /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged
python3 - <<'EOF'
import os
from huggingface_hub import create_repo, upload_folder
tok = os.environ["HF_TOKEN"]
create_repo("sf0Jmn/pqcly-merged", repo_type="model", private=True, exist_ok=True, token=tok)
upload_folder(folder_path="/workspace/merged", repo_id="sf0Jmn/pqcly-merged", token=tok)
print("merged model uploaded", flush=True)
EOF
echo "MERGE_UPLOAD_DONE"
