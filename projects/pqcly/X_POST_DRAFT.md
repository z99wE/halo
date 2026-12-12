# X post draft — meets finetune.post requirements (submission.yaml sec. 5):
# post on X about what you fine-tuned with Halo, WITH a link to the writeup.
# finetune.post = https://x.com/<you>/status/<number> once posted.

We fine-tuned Qwen/Qwen3.6-35B-A3B with Halo into Pqcly — a post-quantum
migration agent. Classical RSA/ECC code in, ML-KEM-768 / ML-DSA-65 diff out,
and every patch is graded mechanically: applies cleanly, tests pass, zero
classical primitives left.

Sealed 41-task eval, same prompt + same grader for every model:
  • base model: 0.0% — cannot produce one verified PQC migration
  • Pqcly: 63.4% pass@1, 92.7% pass@4 with its verifier in the loop
  • frontier zero-shot on the same tasks: DeepSeek-V4.1-Flash 29.3%,
    Nemotron-3-Ultra 31.7%, Muse-ember 51.2%

Attached: Pqcly vs gpt-6.3-astra head-to-head on a sealed task — astra emits
RSA, Pqcly emits ML-DSA-65, the mechanical gate decides.

Writeup (method, results, reproduction, platforms used):
https://huggingface.co/spaces/sf0Jmn/getpqcly

Live app: https://getpqcly.pages.dev
Weights (Apache-2.0, public): LoRA https://huggingface.co/sf0Jmn/pqcly-qwen3.6-35b-lora
GGUF (ollama run hf.co/sf0Jmn/pqcly-gguf:pqcly-qwen3.6-35b-q4_k_m.gguf):
https://huggingface.co/sf0Jmn/pqcly-gguf
Merged: https://huggingface.co/sf0Jmn/pqcly-merged
Code: https://github.com/z99wE/halo

Attach: projects/pqcly/demo/pqcly_side_by_side_v5.mp4 (the astra run)
