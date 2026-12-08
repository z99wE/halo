#!/usr/bin/env bash
# Upload the Halo-trained LoRA adapter to Cloudflare Workers AI for free inference.
# The adapter dir must contain adapter_model.safetensors + adapter_config.json
# (Halo's save_only_model LoRA output is exactly this layout).
# Requires: CLOUDFLARE_API_TOKEN (Workers AI: Edit) and CLOUDFLARE_ACCOUNT_ID in env.
set -euo pipefail
ADAPTER_DIR=${1:?usage: bash upload_lora.sh <adapter_dir>}
BASE="@cf/meta-llama/llama-3.1-8b-instruct-lora"
NAME="openhealth-lora"

# Workers AI needs model_type in adapter_config.json: llama | mistral | gemma
python - "$ADAPTER_DIR/adapter_config.json" <<'PY'
import json, sys
p = sys.argv[1]
cfg = json.load(open(p))
cfg["model_type"] = "llama"
json.dump(cfg, open(p, "w"), indent=2)
PY

npx wrangler ai finetune create "$BASE" "$NAME" "$ADAPTER_DIR"
echo "Uploaded. Use finetune name '$NAME' as OPENHEALTH_LORA_ID in wrangler.toml / worker.js"
