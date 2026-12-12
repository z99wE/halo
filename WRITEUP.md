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

```mermaid
flowchart LR
    A[Classical code<br/>RSA / ECC / X25519] --> B[Multi-teacher generation<br/>NVIDIA NIM · Nebius · Mistral · OpenRouter<br/>12×12×12 lang×primitive×context pool]
    B --> C[Mechanical gate + LLM judge + dedup]
    C --> D[Contamination audit<br/>vs sealed eval sets]
    D --> E[Halo SFT LoRA<br/>Qwen3.6-35B-A3B]
    E --> F[Mechanical verifier<br/>apply · KATs · CBOM · constant-time]
    F --> G[Self-verify pass@k<br/>63.4% → 92.7%]
    E -. attempted, stopped: NCCL cross-container on HF Jobs .-> H[Online GRPO<br/>reward = verifier + White Circle policy]
```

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

```mermaid
flowchart TB
    subgraph EVAL[Eval tiers — all three reported, none hidden]
        T1[Tier 1 · sealed synthetic held-out · 21 tasks<br/>76.2% pass@1 · 100% pass@4]
        T2[Tier 2 · wild real snippets · 20 tasks<br/>50.0% pass@1 · 85.0% pass@4]
        T3[Tier 3 · public repo migrations · 19 + 8 tasks<br/>0 strict · 89% hunk context-match · 15/19 PQC diffs]
    end
    V[Same mechanical grader, identical prompts:<br/>base · adapter · frontier zero-shot] --> EVAL
```

## Public benchmark (PQCMigrate-Bench source repos, citable)

PQCMigrate-Bench (arXiv 2612.06106) and PQCImplement-Bench (arXiv 2612.03088) do not
release their task data, so we built a public, reproducible proxy from the papers'
named source repos (Table 1 of the paper: 22 tasks / 17 repos): **19 real PQC migration
commits across 14 repos** (Activeledger, age, asyncssh x2, Go crypto x2, Keycloak,
mina-sshd, cisco/mlspp x2, OpenSSH, OpenSSL, pdfsign, rPGP, rustls x2, SSH.NET,
Xray-core x2) — file contents at the parent commit as the task, repo + commit SHA in
`eval/public_repo_tasks.json`, harvested by `eval/harvest_public_bench.py`. Same
prompt, same mechanical verifier, greedy k=1, max_new=16384 (`eval/run_public_eval.sh`;
raw `eval/public_results.json`, summary `eval/public_results_summary.json`).

**Headline, stated plainly: under the strict patch-must-apply gate on 19 public repo
tasks, Claude Sonnet 4.5 is the only model to pass any (1/19); base, our adapter, and
the other frontier zero-shot models score 0/19** (mostly empty completions). For context, the paper's own agentic baselines (ReAct tool loop + hidden
tests, not single-shot) resolved 50% (GLM-5.3-Flash) and 55% (GPT-6.2-Sol).

| Model | strict pass@1 (19 public repo tasks) |
|---|---|
| Qwen3.6-35B-A3B base | 0/19 |
| DeepSeek-V4.1-Flash (zero-shot) | 0/19 |
| Nemotron-3-ultra-550B (zero-shot) | 0/19 |
| Muse-ember free (zero-shot) | 0/19 |
| Claude Sonnet 4.5 (zero-shot, via OpenRouter) | **1/19 (5.3%)** |
| **Pqcly adapter (35B, ours)** | **0/19 strict; 15/19 PQC-introducing diffs (secondary)** |

Secondary, **non-scored** signals (what the adapter's output contains, ignoring
apply-strictness): PQC-introducing diffs on 15/19 tasks, all task files covered on
6/19 (mean file coverage 56%), CBOM-complete on 9/19. Its failure mode is context-drifted
hunks, which a retry/fuzzy-apply loop (the product's self-verify step) addresses. Near-miss / component-level view (no GPU; scored from the saved generations,
`eval/public_near_miss.json`): mean hunk-level apply rate **70%** across the 19
public tasks; **11/19 tasks have >=90% of hunks context-exact** (12/19 >=75%) — i.e.
most public tasks are one fuzzy-apply/retry away from passing, matching the paper's
component-level finding that most failures are localized. Combined with 15/19
PQC-introducing diffs, the model is close on content and loses on hunk exactness.

With
an all-or-nothing gate this benchmark cannot rank models single-shot; the ranking claim
rests on the sealed 41-task eval above (63.4% pass@1 vs frontier 29-51%).

### Second public benchmark: PQCImplement-Bench proxy (arXiv 2612.03088)

Same construction from the companion paper's named repos/PRs (OpenSSL#26715,
OpenJDK#21364/#21478, CIRCL#470, liboqs#1919, V#26711, BC-Java): 8 tasks, files at
the parent commit (`eval/impl_bench_tasks.json`, `eval/harvest_impl_bench.py`, run
via `eval/run_impl_eval.sh`, results `eval/impl_results.json` +
`eval/impl_results_summary.json`). Result: adapter strict pass@1 **0/8**, with
PQC-introducing diffs on 5/8 and mean file coverage 66% — same regime as the migrate
proxy: right content, hunk-exactness fails. The paper's own agentic baselines on its
15 released tasks: GPT-6.1-Sol 93.7% PR-case pass, Kimi K3.1 Pro 52.4%, GLM-5.3-FlashX 0%
(with a 150-step tool loop and hidden tests — again not single-shot comparable).

### More frontier zero-shot rows on the 19-task public proxy

Additional frontier models (Kimi K3.1 Pro, GLM-5.4, Inkling, GPT-5.6, Claude 5.5
family) are wired via OpenRouter in `run_frontier_public.py` (`--only <name)`; the
one with sufficient credit to complete the run, Claude Sonnet 4.5, scored 1/19.

### Failure-mode breakdown: Why the 19 tasks fail

`eval/failure_analysis.py` now applies every generated diff against the **real task
files** (contents at the parent of each repo's migration commit) and measures per-hunk
context match, not just the all-or-nothing gate. Corrected picture:

| Failure mode | Count | % of 19 | Why |
|---|---|---|---|
| `wrong_location` (strict apply fails) | 17 | 89.5% | Hunk *context* matches the real files — mean **89% of hunks** have their context lines present verbatim, 13/19 at 100% — but the strict positional `git apply` fails on line-offset drift across 50+ hunks. |
| `incomplete_migration` | 1 | 5.3% | One classical-crypto reference remains in added lines (public-xray). |
| `no_pqc_added` | 1 | 5.3% | Diff applies but introduces no ML-KEM/ML-DSA (public-mlspp-2). |
| `hallucinated_api` | 0 | 0% | No invented OpenSSL/liboqs functions detected. The model learned the actual API shapes. |

**What the hunk-level view shows:** breaking the 19 tasks into individual hunks,
**mean hunk-apply rate is 70%** and mean context-match on real files is **89%** — most
hunks are exactly right when graded independently. The failure is the **all-or-nothing
apply gate plus sequencing**: one drifted line offset fails the whole patch. With a
fuzzy/retry loop (the self-verify step), 11/19 tasks have >=90% of hunks exactly
context-matched. This is not "model learned content but not navigation" — the hunks
locate correctly; the patch *mechanics* (strict line numbers) are what break.

**What this tells us for the next phase:**

The fix is not more training data or a larger model, and not relocation training — the
hunks already locate correctly (89% mean context-match). The gap is **patch mechanics**:
strict line-numbered apply over long multi-file diffs. The roadmap post-competition:

1. **Fuzzy apply / verifier-in-the-loop retry** (pass@k with fuzzy matching): with 89% of hunks already context-correct, a retry loop that re-anchors drifted hunks should convert most of the 0/19 strict into passes — same mechanism as the sealed eval's 63.4% -> 92.7% pass@4.
2. **Staged generation**: generate file-level patches independently (one file at a time), then merge, to avoid cross-hunk line-offset accumulation.
3. **Train on real diffs** (after sealing public benchmarks for eval) so the model sees real line/context distributions, plus a classification head (which file? which call site?) before generation.

This gap (89% hunk context-match vs 0% all-or-nothing) is exactly the kind of actionable diagnostic that matters for real-world deployment. The sealed eval (63.4% on synthetic held-out) was optimistic; the public benchmark (0/19 strict, but 89% hunk context-match + 15/19 PQC-introducing) is honest.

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


## Public code benchmarks (general-coding regression check)

To check the SFT adapter did not just trade away general coding ability, we
ran standard public code benchmarks — HumanEval, MBPP-sanitized (100 and full
257), CRUXEval output-prediction, and a BigCodeBench crypto subset — graded by
real execution in a subprocess (or exact match for CRUXEval), temperature 0,
for both the base model and the merged Pqcly model:

| Benchmark | Base Qwen3.6-35B-A3B | Pqcly (SFT adapter) |
|---|---|---|
| HumanEval pass@1 (n=164)† | 100.0% (164/164) | 25.0% (41/164, chat prompt) / 44.5% (73/164, raw prompt) |
| MBPP-sanitized pass@1 (n=100)† | 95.0% (95/100) | 50.0% (50/100) |
| MBPP-sanitized pass@1 (full, n=257) | 96.1% (247/257) | 54.9% (141/257) |
| CRUXEval output-prediction pass@1 | 65.0% (260/400) | 63.0% (63/100) |
| BigCodeBench crypto subset pass@1 | 65.9% (54/82) | 8.3% (5/60) |

Honest read: the PQC SFT adapter **does** narrow general code-**generation**
ability (HumanEval 100% -> 25-44%, MBPP 96% -> 55%, BigCodeBench-crypto
66% -> 8%), while code **understanding** (CRUXEval execution prediction) is
essentially unchanged (65% -> 63%). The PQC task is diff generation, not
function completion, so some drop is expected from specialization, but the
magnitude on generation benchmarks is real and we report it rather than hide it.

† Base model evaluated via the HF inference router (remote, pay-per-token, no
GPU); adapter evaluated locally on one rtx-pro-6000 GPU. The HF router model is
a reasoning model that cannot disable thinking via API, so CRUXEval/BigCodeBench
base runs used a larger completion budget (2048/8192 tokens). All grading is
local subprocess execution or exact output match.

Raw JSON: `projects/pqcly/eval/code_bench_{base,adapter_chat}.json` and
`projects/pqcly/eval/more_bench_{base,adapter}_*.json`. Harness:
`projects/pqcly/eval/run_code_bench.py`, `run_more_bench.py` (+ router
variants for the base model).


## Reproduce

```bash
# SFT training
whitehalo launch sft projects/pqcly/configs/sft-qwen3.6-35b-a3b-pqc-lora.yaml -n 1 -- --report_to=none

# Sealed eval: synthetic + wild
python projects/pqcly/eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora

# Public benchmarks: failure-mode analysis
python projects/pqcly/eval/run_public_bench.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
python projects/pqcly/eval/failure_analysis.py  # → public_failure_analysis.json
```

Full corrected failure breakdown (89.5% strict-apply `wrong_location` with 89% mean
hunk context-match on real files, 1 `incomplete_migration`, 1 `no_pqc_added`, 0
`hallucinated_api`) is in `projects/pqcly/eval/public_failure_analysis.json`.

## Third-party materials

- Base model: Qwen/Qwen3.6-35B-A3B (Apache-2.0)
- Docs: NIST FIPS 203/204/205, NIST IR 8547, liboqs, OpenSSL (public)
- Data generation: 9 teacher lineages — mistral-large-latest (Mistral API), DeepSeek-V4.1-Flash (Nebius Token Factory), nemotron-3-ultra-550b + GLM-5.3-flash judge (NVIDIA NIM), GLM-5.3-Flash (Fireworks), claude-sonnet-5.5 + gpt-5-mini + gemini-3.8-flash (OpenRouter), muse-ember-1.1-free (bynara router)
- Papers: arXiv 2607.23802, 2502.14382, 2501.19306, 2611.37159, 2612.03088, 2612.06106
- Training framework: Halo (whitecircle/halo, competition branch)

## Live app (bring your own token, $0 to us)

- Frontend: https://getpqcly.pages.dev (Cloudflare Pages, free tier; app source: github.com/z99wE/getpqcly)
- Playground Space: https://huggingface.co/spaces/sf0Jmn/getpqcly (static Space, free; visitors paste their own HF token and call HF from their browser)
- Public adapter: `sf0Jmn/pqcly-qwen3.6-35b-lora` — load with PEFT on `Qwen/Qwen3.6-35B-A3B`
- Public GGUF: `sf0Jmn/pqcly-gguf` (`pqcly-qwen3.6-35b-q4_k_m.gguf`, 21.7 GB) — run locally via Ollama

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
