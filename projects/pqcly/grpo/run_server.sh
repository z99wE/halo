#!/usr/bin/env bash
# vLLM rollout server for Pqcly online GRPO. Runs in halo:vllm-0.32.0-1.3.0.
# The merged model is produced by run_merge_upload.sh (trainer image — the
# vllm image ships a slim halo without halo.checkpoint, so no merging here).
set -euo pipefail
cd /workspace

python3 - <<'EOF'
import os
from huggingface_hub import snapshot_download
tok = os.environ["HF_TOKEN"]
print("waiting for merged model...", flush=True)
import time
from huggingface_hub import HfApi
api = HfApi(token=tok)
for i in range(240):
    try:
        files = api.list_repo_files("sf0Jmn/pqcly-merged")
        if any(f.endswith("model.safetensors.index.json") for f in files):
            break
    except Exception:
        pass
    time.sleep(30)
snapshot_download("sf0Jmn/pqcly-merged", local_dir="/workspace/merged_dl", token=tok)
print("merged model downloaded", flush=True)
EOF

. /workspace/code/grpo/nccl_ifname.sh
exec python3 -m vllm.entrypoints.openai.api_server \
  --model /workspace/merged_dl \
  --served-model-name /workspace/merged_dl \
  --port 8000 \
  --weight-transfer-config '{"backend": "nccl"}' \
  --moe-backend triton \
  --return-tokens-as-token-ids \
  --logprobs-mode processed_logprobs \
  --max-model-len 8192 \
  --max-num-seqs 8 \
  --gpu-memory-utilization 0.92
