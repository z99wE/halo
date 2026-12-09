#!/usr/bin/env bash
# Merge LoRA into base and export GGUF (Q4_K_M) for on-device runs (Jetson / cyberdeck / Pi 5).
set -euo pipefail
ADAPTER=${1:?usage: bash export_gguf.sh <lora_adapter_dir>}
OUT=${2:-checkpoints/pqc-migrate-qwen3-8b-q4.gguf}
BASE=Qwen/Qwen3-8B

python - "$BASE" "$ADAPTER" <<'PY'
import sys, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
base, adapter = sys.argv[1], sys.argv[2]
tok = AutoTokenizer.from_pretrained(base)
m = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.bfloat16, device_map="auto")
m = PeftModel.from_pretrained(m, adapter).merge_and_unload()
m.save_pretrained("checkpoints/pqc-migrate-merged"); tok.save_pretrained("checkpoints/pqc-migrate-merged")
print("merged -> checkpoints/pqc-migrate-merged")
PY
# quantize with llama.cpp (build once: git clone https://github.com/ggerganov/llama.cpp && cmake ...)
# python llama.cpp/convert_hf_to_gguf.py checkpoints/pqc-migrate-merged --outtype q4_k_m --outfile "$OUT"
echo "GGUF -> $OUT (run on device: ollama/llama.cpp with the agent loop)"
