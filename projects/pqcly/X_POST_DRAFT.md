# X post draft — meets finetune.post requirements (submission.yaml sec. 5):
# post on X about what you fine-tuned with Halo, WITH a link to the writeup.
# finetune.post = https://x.com/<you>/status/<number> once posted.
# Style: engagement-heavy, hook first, astra story hyped. Attach the v5 video.

🚨 We gave a 35B model a death sentence and it wrote its own appeal in
post-quantum crypto.

RSA-2048 dies in 2030 (NIST). So we fine-tuned Qwen3.6-35B-A3B with Halo
into Pqcly — an agent that rewrites your classical crypto to ML-KEM-768 /
ML-DSA-65 and PROVES every patch: applies cleanly, tests pass, zero
classical primitives left. Not vibes. Mechanical gates.

The sealed 41-task eval, same prompt + same grader for everyone:
  • base model: 0.0% — couldn't produce ONE verified migration
  • Pqcly: 63.4% pass@1 → 92.7% pass@4 with its verifier in the loop
  • frontier zero-shot on the same tasks: 29–51% (DeepSeek, Nemotron, Muse)

Self-verifying, not self-praising: every generation is re-graded mechanically
and repair traces go back into training — the verifier loop is what lifts
pass@1 63.4% → pass@4 92.7%. (RL/GRPO was attempted; writeup has the honest
NCCL-failure diagnosis.)

But here's the part we love 👇

In the attached video, gpt-6.3-astra goes head-to-head with Pqcly on a sealed
task. Astra confidently emits RSA. Pqcly emits ML-DSA-65. The gate decides.
Watch it. That's the whole story in 30 seconds.

Writeup (method, results, how to reproduce, platforms used):
👉 https://huggingface.co/spaces/sf0Jmn/getpqcly

Try it yourself — zero cost, your own HF token, your own GPU:
👉 https://getpqcly.pages.dev

Weights are Apache-2.0 and public:
• LoRA: https://huggingface.co/sf0Jmn/pqcly-qwen3.6-35b-lora
• GGUF: ollama run hf.co/sf0Jmn/pqcly-gguf:pqcly-qwen3.6-35b-q4_k_m.gguf
• Merged: https://huggingface.co/sf0Jmn/pqcly-merged
Code: https://github.com/z99wE/halo

The owl ships verified diffs. 🦉⚛️

Attach: projects/pqcly/demo/pqcly_side_by_side_v5.mp4 (Pqcly vs gpt-6.3-astra)
