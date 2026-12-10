#!/usr/bin/env bash
# vLLM rollout server for Pqcly online GRPO. Runs in halo:vllm-0.32.0-1.3.0.
# 1. merges the SFT adapter into the base (halo's streaming merge, CPU-only)
# 2. uploads the merged model to sf0Jmn/pqcly-merged (the trainer downloads it)
# 3. serves it with the NCCL weight-transfer engine on :8000
set -euo pipefail
cd /workspace

python - <<'EOF'
import os
from huggingface_hub import snapshot_download, create_repo, upload_folder
tok = os.environ["HF_TOKEN"]
# 1. adapter
snapshot_download("sf0Jmn/pqcly-qwen3.6-35b-lora", local_dir="/workspace/adapter_repo", token=tok)
print("adapter downloaded", flush=True)
EOF

# 2. streaming merge (halo ships in this image; the weight-transfer engine needs it)
python /workspace/code/eval/merge_adapter.py /workspace/adapter_repo/adapter/checkpoint-166 /workspace/merged

# 3. upload merged model for the trainer job
python - <<'EOF'
import os
from huggingface_hub import create_repo, upload_folder
tok = os.environ["HF_TOKEN"]
create_repo("sf0Jmn/pqcly-merged", repo_type="model", private=True, exist_ok=True, token=tok)
upload_folder(folder_path="/workspace/merged", repo_id="sf0Jmn/pqcly-merged", token=tok)
print("merged model uploaded", flush=True)
EOF

# 4. serve with weight transfer (GPU 0 of this job's single card)
vllm serve /workspace/merged \
  --port 8000 \
  --weight-transfer-config '{"backend": "nccl"}' \
  --moe-backend triton \
  --return-tokens-as-token-ids \
  --logprobs-mode processed_logprobs \
  --max-model-len 8192 \
  --max-num-seqs 8 \
  --gpu-memory-utilization 0.92
