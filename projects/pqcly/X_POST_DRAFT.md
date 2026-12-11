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

Every migration ships with a CBOM. Every patch is graded by tests, KATs and a
constant-time audit — not by an LLM's vibes.

Apache-2.0. Yours to self-host. The owl ships verified diffs. 🦉

[writeup link] [demo link] [HF model link]

Attach: demo/pqcly_split_screen.gif (27s split-screen: Pqcly 63.4% pass@1 /
92.7% pass@4 vs frontier 29-51% zero-shot; 89% hunk context-match on real
repos; honest roadmap) or demo/pqcly_split_screen.mp4 (1080p), demo/pqcly_side_by_side.gif (22s line-by-line hit/miss diffs + frontier split-screen from the sealed eval: a pass@1 hit and a pass@1 miss that pass@4 rescued), demo/pqcly_side_by_side.mp4, and
demo/pqcly_results_terminal.mp4 (16s terminal replay of all measured results).
