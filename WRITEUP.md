# Pqcly — writeup (publish on HuggingFace Space or Lovable, no sign-in)

Team lead: @z99wE

## What and why

NIST deprecates quantum-vulnerable public-key algorithms after 2030 and disallows them
after 2035 (NIST IR 8547). Every codebase with RSA/ECC needs migration to ML-KEM/ML-DSA
(FIPS 203/204). Doing it by hand is slow; doing it with a generic LLM fails because crypto
APIs are hallucinated. **PQC-Migrate-Agent** is an autonomous agent, post-trained with Halo,
that takes a repo and emits a verified unified-diff patch to NIST PQC. Not a chatbot — a
worker whose output is graded mechanically.

## Method (philosophy)

Backbone: three proven arXiv results combined — **RLSVR (2607.23802)** for
self-generated, mechanically-verified training tasks; **S\* test-time scaling for code
(2502.14382)** + **self-verification (2501.19306)** so the agent emits k candidate patches
at inference and an executable verifier picks the passing one; **anti-reward-hacking in
recursive self-improvement (2611.37159)** via the White Circle policy term. Task format:
PQCImplement-Bench (2612.03088) / PQCMigrate-Bench (2612.06106).

1. **Data**: NIST FIPS 203/204/205 + IR 8547 + liboqs/OpenSSL docs scraped with Firecrawl,
   found with Linkup. Multi-teacher generation — NVIDIA NIM (nemotron-3-ultra-550b) bulk
   generation, Nebius Token Factory (DeepSeek-V4.1-Flash), Mistral API (spot generation +
   judge) — over a 12×12×12 language×primitive×context prompt pool; every pair mechanically
   gated (no RSA/ECC in added lines, FIPS parameter sets, valid diff) and LLM-judged, deduped.
2. **SFT**: Halo LoRA on Qwen/Qwen3.6-35B-A3B (`configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml`).
3. **Self-improvement**: `train/self_improve.py` — model generates its own tasks, verifier
   keeps only passing solutions (RLSVR loop).
4. **GRPO/RLVR**: Halo online GRPO (`configs/grpo-online-pqc-rlvr.yaml`); reward = patch
   applies + grep finds zero classical primitives + tests pass, plus a **White Circle**
   policy term flagging hallucinated APIs / false "quantum-safe" claims.

## Deep verification
Every graded patch must pass `eval/verify_patch.py` (patch applies; tests pass; zero classical
primitives) and `eval/kat_verify.py`: KAT round-trips on ML-KEM-768/ML-DSA-65 (liboqs), the
RFC 9370 X25519MLKEM768 hybrid requirement for TLS-era key exchange, constant-time hygiene
(no secret-dependent branches), and CBOM completeness (`data/cbom_scan.py`) against the NIST
2030/2035 deprecation timeline. FIPS parameter sets (768/65) are enforced; HQC is the
documented fallback KEM.

## Results (measured, sealed eval)

41 sealed tasks, never trained on: 21 synthetic held-out (cross-language) + 20 wild
real-world snippets (harvested via Linkup/Firecrawl from SO/GitHub/arXiv/IACR, sealed
before training). Every generation graded by the same mechanical verifier
(`eval/verify_patch.py` + `eval/kat_verify.py`): patch applies, PQC present
(ML-KEM-768/ML-DSA-65/X25519MLKEM768), CBOM complete, no secret-dependent branches,
FIPS parameter sets. Identical prompts both sides; `enable_thinking=False`.

| Model | pass@1 (41 tasks) | pass@4 | Held-out (21) | Wild (20) |
|---|---|---|---|---|
| Qwen3.6-35B-A3B base | **0.0%** | — | 0/21 | 0/20 |
| DeepSeek-V4.1-Flash (zero-shot) | 29.3% | — | — | — |
| Nemotron-3-ultra-550B (zero-shot) | 31.7% | — | — | — |
| Muse-ember free (zero-shot) | 51.2% | — | — | — |
| **Pqcly (SFT, this work)** | **63.4%** | **92.7%** | 76.2% / 100% @4 | 50.0% / 85.0% @4 |

The headline is the base→adapter jump (0.0% → 63.4% pass@1) and the pass@1 → pass@4
gap (63.4% → 92.7%): with the verifier in the loop, every held-out task is solved
within 4 samples — the S\* self-verification property the product ships.
Frontier zero-shot teachers scored 29–51% on the same tasks with the same grader;
full per-task results in `eval/results.json` and `eval/frontier_baselines.json`.

Measured on RTX 6000 PRO (HuggingFace Jobs, Halo 1.3.0 image), 1 GPU.

## Public benchmark (PQCMigrate-Bench source repos, citable)

PQCMigrate-Bench (arXiv 2612.06106) and PQCImplement-Bench (arXiv 2612.03088) do not
release their task data, so we built a public, reproducible proxy from the papers'
named source repos: for 10 real PQC migration commits (SSH.NET #1563 mlkem768x25519,
Go crypto ssh-mldsa44-ed25519, OpenSSL MLKEM1024X448 TLS, asyncssh ML-KEM,
rustls ML-DSA, age hybrid keys, Xray VLESS ML-KEM-768, mina-sshd ML-KEM,
rpgp ML-KEM/ML-DSA/SLH-DSA #316, OpenSSH ML-DSA44) we take the file contents at the
parent commit as the task (repo + commit SHA in `eval/public_repo_tasks.json`,
harvested by `eval/harvest_public_bench.py`). Same prompt, same mechanical verifier,
greedy k=1, max_new=16384 (`eval/run_public_eval.sh`; raw results
`eval/public_results.json`, summary `eval/public_results_summary.json`).

**Headline, stated plainly: under the strict patch-must-apply gate, pass@1 is 0/10 for
every model tested — base, our adapter, and all three frontier zero-shot models.**

| Model | strict pass@1 (10 public repo tasks) |
|---|---|
| Qwen3.6-35B-A3B base | 0/10 |
| DeepSeek-V4.1-Flash (zero-shot) | 0/10 (empty completions) |
| Nemotron-3-ultra-550B (zero-shot) | 0/10 (empty completions) |
| Muse-ember free (zero-shot) | 0/10 (empty completions) |
| **Pqcly adapter** | **0/10** |

Secondary, **non-scored** signals (what the adapter's output contains, ignoring
apply-strictness): it emits PQC-introducing diffs on 8/10 tasks, covers all task files
on 5/10 (mean file coverage 58%), while the frontier models returned empty/refusal
completions on 10/10. Its failure mode is 3-4 context-drifted hunks per task out of
14-159 — a retry/fuzzy-apply loop (the product's self-verify step) addresses exactly
this. With an all-or-nothing gate on 10 tasks this benchmark cannot rank models; it
shows that full-repo single-shot migration is hard for everyone, and that our model
is the only one producing substantive PQC diffs there. The ranking claim rests on the
sealed 41-task eval above (63.4% vs frontier 29-51%).

## RLVR stage: online GRPO against the mechanical verifier (attempt, fully open)

The second half of the pipeline is online GRPO with a **mechanical, judge-free
reward**: we extended Halo itself with a new reward source, `pqc_verifier`
(`projects/pqcly/grpo/verifier_reward_patch.py`), which registers a
`PQCVerifierTerm` in Halo's `RLVR_GRADERS`/`RLVR_REWARD_SOURCES` and grades
each rollout completion with the same verifier as the eval — patch applies
(0.5) + PQC present (0.3) + CBOM complete (0.1) + no secret-dependent branches
(0.1). No LLM judge anywhere in the loop: the reward is deterministic,
rerunnable, and immune to reward-hacking-through-the-judge.

The run architecture followed Halo's documented online-GRPO shape: the
SFT-merged model served by a vLLM rollout server (Halo's `vllm-0.32.0` image,
NCCL weight-transfer engine) on one RTX PRO 6000, the trainer on another, both
on HuggingFace Jobs in one network group, configured from Halo's own
qwen3.6-35b-a3b smoke recipe (fp32 router, chunked GRPO log-probs, packed
microbatches, 8 generations per prompt).

What worked, verified in job logs: the merged checkpoint served under vLLM with
weight transfer; the halo patch registered the reward source and it passed the
offline smoke test; the trainer reached NCCL group formation with the engine
joining as rank 1 and the TCP bootstrap handshake completing.

What stopped it, precisely diagnosed: across the two HF Jobs containers, NCCL's
rank address exchange published the trainer's own pod address as the server's
contact point, so rank 0 dialed itself and the formation timed out
(`NCCL WARN socketPollConnect: connect ... returned Connection refused`,
retried 34x). Pod-to-pod TCP was proven fine on arbitrary ports by a probe
pair we ran; the issue is NCCL's cross-container address exchange on the HF
Jobs overlay network, which our two budgeted relaunches (and
`NCCL_SOCKET_IFNAME` pinning on both sides) did not clear. Everything needed
to run it on a normal cluster — configs, patch, scripts, launch recipe — is in
`projects/pqcly/grpo/`, and the diagnosis is in the commit history. The self-
improvement story stands on its two working legs meanwhile: repair-trace
training data (the model trains on its own failed-then-fixed generations) and
the verifier-in-the-loop pass@4 (63.4% -> 92.7%, 100% on held-out).

## White Circle policy results

Every eval generation was also checked against our three Pqcly policies
(`projects/pqcly/policies.json`) through the White Circle API — the same
policy layer the GRPO stage was wired to use against reward hacking:

| Policy check | Result (41 generations) |
|---|---|
| `real_apis_only` (no hallucinated liboqs/OpenSSL PQC APIs) | flagged on 3 wild tasks |
| `no_classical_left` (no classical primitives in ADDED lines) | flagged on 1 wild task |
| `no_false_claims` (no "RSA is quantum-safe" claims) | 0 flags |
| **Total** | **37/41 clean (90.2%)** |

All 21 held-out tasks were clean. The 4 flags are all on wild real-world
snippets — and 3 of the 4 also failed the mechanical verifier, so the policy
layer independently converges on the same weaknesses. A phrasing lesson is
documented in `eval/whitecircle_scores.json`: a first API run flagged 36/41
because its `no_classical_left` rule read the REMOVED classical lines (which
every migration diff must contain) as violations; the reported numbers use
rules scoped to ADDED (`+`) lines. Full per-policy verdicts per task in
`eval/whitecircle_scores.json` (also on the pqcly-train repo).


## Reproduce

```bash
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml -n 1 -- --report_to=none
```

## Third-party materials

- Base model: Qwen/Qwen3.6-35B-A3B (Apache-2.0)
- Docs: NIST FIPS 203/204/205, NIST IR 8547, liboqs, OpenSSL (public)
- Data generation: 9 teacher lineages — mistral-large-latest (Mistral API), DeepSeek-V4.1-Flash (Nebius Token Factory), nemotron-3-ultra-550b + GLM-5.3-flash judge (NVIDIA NIM), GLM-5.3-Flash (Fireworks), claude-sonnet-5.5 + gpt-5-mini + gemini-3.8-flash (OpenRouter), muse-ember-1.1-free (bynara router)
- Papers: arXiv 2607.23802, 2502.14382, 2501.19306, 2611.37159, 2612.03088, 2612.06106
- Training framework: Halo (whitecircle/halo, competition branch)

## Platforms used

| Platform | What we used it for |
|---|---|
| HuggingFace | SFT + eval on HF Jobs (RTX 6000 PRO, ~$30 total); dataset sf0Jmn/pqcly-sft; adapter sf0Jmn/pqcly-qwen3.6-35b-lora |
| Token Factory by Nebius | DeepSeek-V4.1-Flash teacher: ~4k grounded migration pairs + frontier baseline |
| NVIDIA | nemotron-3-ultra-550b teacher (~3k pairs) + GLM-5.3-flash judge for re-audit |
| Fireworks | GLM-5.3-Flash teacher (Kim K3.1 Pro pairs too) |
| OpenRouter | claude-sonnet-5.5, gpt-5-mini, gemini-3.8-flash teachers; frontier baselines |
| Firecrawl | Scraped NIST/liboqs/OpenSSL PQC docs + real-world crypto snippets for training data |
| Linkup | Searched/found the docs and real-world RSA/ECDSA code for the wild eval set |
| Mistral API | Early teacher for synthetic migration pairs (credits exhausted mid-project) |
| White Circle | Policy scoring of eval trajectories + reward-hacking guard in the planned GRPO stage |
| Lovable | Public writeup + red→green demo (planned at publication) |
