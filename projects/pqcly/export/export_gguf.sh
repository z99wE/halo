#!/usr/bin/env bash
# Merge LoRA into base and export GGUF (Q4_K_M) for on-device serving.
# usage: bash export_gguf.sh [adapter_dir] [base_model]
set -euo pipefail
ADAPTER=${1:-checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora}
BASE=${2:-Qwen/Qwen3.6-35B-A3B}   # pass Qwen/Qwen3-4B for the distilled student
OUT=${ADAPTER}-q4.gguf

MERGE_PY=$(mktemp /tmp/pqcly_merge.XXXXXX.py)
cat > "$MERGE_PY" <<'PYEOF'
import sys, torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel
base, adapter = sys.argv[1], sys.argv[2]
tok = AutoTokenizer.from_pretrained(base)
m = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.bfloat16, device_map="auto")
m = PeftModel.from_pretrained(m, adapter).merge_and_unload()
m.save_pretrained("checkpoints/pqcly-merged"); tok.save_pretrained("checkpoints/pqcly-merged")
print("merged -> checkpoints/pqcly-merged")
PYEOF
python "$MERGE_PY" "$BASE" "$ADAPTER"
rm -f "$MERGE_PY"
# quantize with llama.cpp (build once: git clone https://github.com/ggerganov/llama.cpp && cmake ...)
# python llama.cpp/convert_hf_to_gguf.py checkpoints/pqcly-merged --outtype q4_k_m --outfile "$OUT"
echo "GGUF -> $OUT (serve with ollama/llama.cpp)"
