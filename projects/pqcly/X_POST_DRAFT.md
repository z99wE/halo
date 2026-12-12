# X post draft (publish after the writeup is live; link goes in finetune.post)
# Keep it a teaser: numbers + demo, no methodology — the writeup carries the detail.

RSA and ECC die in 2030 (NIST). So we open-sourced Pqcly: an agent that rewrites
your crypto to ML-KEM-768 / ML-DSA-65 and PROVES every patch — mechanically
verified, zero classical primitives left.

Fine-tuned with Halo on Qwen3.6-35B-A3B:

  • base model: 0% — cannot produce one verified PQC migration
  • Pqcly: 63.4% pass@1, 92.7% with its verifier in the loop
  • beats DeepSeek, Nemotron-550B and Muse zero-shot on the same sealed tasks
    with the same grader (29% / 32% / 51%)

Attached video: Pqcly vs gpt-6.3-astra head-to-head on a sealed task — watch
astra emit RSA, Pqcly emit ML-DSA-65, and the mechanical gate decide.

Every migration ships with a CBOM. Every patch is graded by tests, KATs and a
constant-time audit — not by an LLM's vibes.

Apache-2.0. Yours to self-host. The owl ships verified diffs. 🦉

[writeup link] [demo link] [HF model link]

Attach: demo/pqcly_side_by_side_v5.mp4 (the astra run — side-by-side of the
base Qwen3.6-35B-A3B vs Pqcly on a sealed PQC migration task, gpt-6.3-astra
as the comparison model; line-by-line diff, verifier in the loop).

Alternates if you want more: demo/pqcly_split_screen.mp4 (27s score reel),
demo/pqcly_side_by_side.mp4 / _v2 / _v3 / _v4 (other frontier comparisons),
demo/pqcly_results_terminal.mp4 (16s terminal replay of all measured results).
