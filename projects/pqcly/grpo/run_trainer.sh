#!/usr/bin/env bash
# Pqcly online GRPO trainer. Runs in halo:hopper-1.3.0 (trainer image), 1 GPU.
# 1. waits for the merged model (uploaded by the server job)
# 2. patches the installed halo with the 'pqc_verifier' reward source
# 3. smoke-tests the reward grader offline
# 4. runs halo launch grpo/online against the vLLM server (alias 'vllm')
# 5. uploads the GRPO LoRA checkpoints
set -euo pipefail
cd /workspace
pip install -q tilelang 2>/dev/null | tail -1 || true
export PQCLY_EVAL_DIR=/workspace/code/eval

echo "[trainer] waiting for merged model..." >&2
python - <<'EOF'
import os, time
from huggingface_hub import HfApi
api = HfApi(token=os.environ["HF_TOKEN"])
for i in range(240):  # up to 2h for the server job's merge+upload
    try:
        files = api.list_repo_files("sf0Jmn/pqcly-merged")
        if any(f.endswith("model.safetensors.index.json") for f in files) and \
           any(f.endswith("config.json") for f in files):
            print("merged model ready", flush=True)
            break
    except Exception:
        pass
    time.sleep(30)
else:
    raise SystemExit("merged model never appeared")
EOF

# patch the installed halo: append the pqc_verifier reward source
python - <<'EOF'
import halo.rewards.graders.verifiable as v
from pathlib import Path
patched = Path(v.__file__)
print("patching", patched, flush=True)
addition = Path("/workspace/code/grpo/verifier_reward_patch.py").read_text()
text = patched.read_text()
if "pqc_verifier" not in text:
    patched.write_text(text + "\n\n" + addition)
print("halo patched", flush=True)
EOF

# offline smoke test of the reward: config parse + grader on a fake completion
python - <<'EOF'
import os, sys
os.environ.setdefault("PQCLY_EVAL_DIR", "/workspace/code/eval")
sys.path.insert(0, os.environ["PQCLY_EVAL_DIR"])
from halo.rewards.graders.verifiable import RLVR_GRADERS, RLVR_REWARD_SOURCES, PQCVerifierTerm  # noqa
from halo.rewards.terms import parse_reward_terms
terms = parse_reward_terms([{"source": "pqc_verifier", "weight": 1.0}], RLVR_REWARD_SOURCES)
print("terms:", terms, flush=True)
grader = RLVR_GRADERS[PQCVerifierTerm](terms[0])
prompt = [{"role": "user", "content": "Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).\nFile: code.py\n\nfrom cryptography.hazmat.primitives.asymmetric import rsa\nkey = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n"}]
good = '--- a/code.py\n+++ b/code.py\n@@ -1,2 +1,3 @@\n-from cryptography.hazmat.primitives.asymmetric import rsa\n-key = rsa.generate_private_key(public_exponent=65537, key_size=2048)\n+from cryptography.hazmat.primitives.asymmetric import ml_kem\n+kem = ml_kem.MLKEM768.generate_key_pair()\n'
bad = "Here is how I would migrate the code, first we..."
print("smoke scores:", grader(prompts=[prompt, prompt], completions=[good, bad]), flush=True)
EOF

# wait for the vLLM server to accept connections
echo "[trainer] waiting for vllm server..." >&2
python - <<'EOF'
import time, urllib.request
for i in range(120):
    try:
        urllib.request.urlopen("http://vllm:8000/v1/models", timeout=5)
        print("vllm server up", flush=True)
        break
    except Exception:
        time.sleep(10)
else:
    raise SystemExit("vllm server never came up")
EOF

# run GRPO: 1 train rank on this job's GPU, server is the separate job
. /workspace/code/grpo/nccl_ifname.sh
export VLLM_GROUP_HOST=trainer
CUDA_VISIBLE_DEVICES=0 halo launch grpo/online /workspace/code/grpo/grpo-online-pqcly-rlvr.yaml --nproc 1 -- --report_to=none

# upload the GRPO LoRA adapter(s)
python - <<'EOF'
import os
from huggingface_hub import upload_folder
tok = os.environ["HF_TOKEN"]
upload_folder(folder_path="/workspace/grpo-checkpoints", repo_id="sf0Jmn/pqcly-grpo-adapter",
              repo_type="model", token=tok)
print("grpo adapter uploaded", flush=True)
EOF
