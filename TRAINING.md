# Pqcly — training launch package (run on a GPU provider: Modal / NVIDIA / HF Jobs)

All data steps already ran locally with your API keys. Now training:

```bash
# on the GPU host (Hopper/Blackwell, x86_64 linux), inside the private repo:
pip install whitehalo==1.3.0
whitehalo doctor
whitehalo setup
cp projects/quill/.env .env   # keys: HF_TOKEN etc.

# 1. SFT — LoRA on Qwen3.6-35B-A3B over the generated migration pairs
whitehalo launch sft projects/quill/configs/sft-qwen3.6-35b-a3b-quill-pqc-lora.yaml -n 1 -- --report_to=none

# 2. (optional, if time) RLSVR self-improvement rounds, then append + retrain
python projects/quill/train/self_improve.py --model Qwen/Qwen3.6-35B-A3B \
  --adapter checkpoints/sft-qwen3.6-35b-a3b-quill-pqc-lora --rounds 3 --per-round 32

# 3. Online GRPO with RLVR + White Circle policies (needs vLLM server + env id)
#    halo run create-whitecircle-policies projects/quill/policies.json --environment <env-id>
#    set environment_id in the config, then:
WHITECIRCLE_API_KEY=$WHITECIRCLE_API_KEY whitehalo launch grpo/online projects/quill/configs/grpo-online-quill-pqc-rlvr.yaml -n 1 -- --report_to=none

# 4. Eval: base vs adapter, pass@1 and self-verify pass@k
python projects/quill/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-quill-pqc-lora
python projects/quill/inference/self_verify.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-quill-pqc-lora --k 8

# 5. Push adapter to HF (private until final submission)
#    huggingface-cli upload sf0Jmn/pqcly-qwen3.6-35b-a3b-lora checkpoints/sft-qwen3.6-35b-a3b-quill-pqc-lora
```

Fill `result.baseline/.value` in `competition/submission.yaml` with the measured numbers.

## 6. Distill the product (post-training cycle)
# Teacher = fine-tuned 35B-A3B. Generate verified outputs only (KAT/tests gate),
# then train a small student (Qwen3-4B) on them — on-policy distillation (arXiv 2604.00626):
python projects/quill/train/self_improve.py --model Qwen/Qwen3.6-35B-A3B \
  --adapter checkpoints/... --rounds 5 --out data/processed/teacher_verified.jsonl   # teacher-generated, verifier-kept
# then SFT the student on teacher_verified + original dataset:
whitehalo launch sft projects/quill/configs/sft-qwen3-4b-distilled.yaml -n 1 -- --report_to=none
# eval student: pass@1 / pass@k must approach teacher's; ship GGUF of the student for $0 inference
