# Pqcly — training launch package (run on a GPU provider: Modal / NVIDIA / HF Jobs)

All data steps already ran locally with your API keys. Now training:

```bash
# on the GPU host (Hopper/Blackwell, x86_64 linux), inside the private repo:
pip install whitehalo==1.3.0
whitehalo doctor
whitehalo setup
cp projects/pqcly/.env .env   # keys: HF_TOKEN etc.

# 1. SFT — LoRA on Qwen3.6-35B-A3B over the generated migration pairs
whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqcly-lora.yaml -n 8 -- --report_to=none

# 2. (optional, if time) RLSVR self-improvement rounds, then append + retrain
python projects/pqcly/train/self_improve.py --model Qwen/Qwen3.6-35B-A3B \
  --adapter checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora --rounds 3 --per-round 32

# 3. Online GRPO with RLVR + White Circle policies (needs vLLM server + env id)
#    halo run create-whitecircle-policies projects/pqcly/policies.json --environment <env-id>
#    set environment_id in the config, then:
WHITECIRCLE_API_KEY=$WHITECIRCLE_API_KEY whitehalo launch grpo/online projects/pqcly/configs/grpo-online-pqcly-rlvr.yaml -n 1 -- --report_to=none

# 4. Eval: base vs adapter, pass@1 and self-verify pass@k
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora
python projects/pqcly/inference/self_verify.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora --k 8

# 5. Push adapter to HF (private until final submission)
#    huggingface-cli upload sf0Jmn/pqcly-qwen3.6-35b-a3b-lora checkpoints/sft-qwen3.6-35b-a3b-pqcly-lora
```

Fill `result.baseline/.value` in `competition/submission.yaml` with the measured numbers.

## 6. Distill the product (post-training cycle)
# Teacher = fine-tuned 35B-A3B. Generate verified outputs only (KAT/tests gate),
# then train a small student (Qwen3-4B) on them — on-policy distillation (arXiv 2604.00626):
python projects/pqcly/train/self_improve.py --model Qwen/Qwen3.6-35B-A3B \
  --adapter checkpoints/... --rounds 5 --out data/processed/teacher_verified.jsonl   # teacher-generated, verifier-kept
# then SFT the student on teacher_verified + original dataset:
whitehalo launch sft projects/pqcly/configs/sft-qwen3-4b-distilled.yaml -n 1 -- --report_to=none
# eval student: pass@1 / pass@k must approach teacher's; ship GGUF of the student for $0 inference

## HuggingFace Jobs launch (validated Dec 9 by probe job 6b1948666c8590431153cc81)

Image: public.ecr.aws/whitecircle/halo:hopper-1.3.0 (no Docker needed in-job;
halo entrypoint runs in-container). Hardware: h200x8 (~$0.667/min). Config +
train script staged in dataset repo sf0Jmn/pqcly-train (mounted at
/workspace/code). Dataset: sf0Jmn/pqcly-sft (private, HF_TOKEN secret).

python3 - <<'PY'
from huggingface_hub import run_job, Volume
import os
job = run_job(
    image="public.ecr.aws/whitecircle/halo:hopper-1.3.0",
    command=["bash", "-lc", "export PYTHONPATH=/workspace CUDA_DEVICE_MAX_CONNECTIONS=1; "
             "cd /workspace && bash /workspace/code/train_sft.sh"],
    flavor="h200x8", timeout="10h",
    volumes=[Volume(type="dataset", source="sf0Jmn/pqcly-train", mount_path="/workspace/code")],
    secrets={"HF_TOKEN": os.environ["HF_TOKEN"]},
    token=os.environ["HF_TOKEN"])
print(job.id, job.url)
PY

Probe findings: EP8 config requires world size 8 (expected; probe ran nproc 1).
train_sft.sh auto-uploads the adapter to sf0Jmn/pqcly-qwen3.6-35b-lora.
Budget: 8xH200 ~$40/hr (SFT 3-5h); 4xH200 ~$20/hr needs EP8->EP4 config edit.
