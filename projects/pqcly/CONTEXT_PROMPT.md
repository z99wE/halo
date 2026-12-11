# Pqcly — short context prompt (paste into any IDE/chat to brief it on this project)

We are building **Pqcly**, a post-trained agent (Halo SFT on Qwen/Qwen3.6-35B-A3B, track `ft-hf` of the Halo hackathon, repo `z99wE/halo-private`, branch `work`, deadline Dec 13 11:59 PM PT) that migrates classical RSA/ECC code to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768) and emits a **unified diff** graded by a mechanical verifier (`eval/verify_patch.py` + `kat_verify.py`: patch applies, PQC present, no classical left, CBOM complete, KATs pass).

Measured results (sealed 41-task eval, same grader for all): base model **0.0%**, frontier zero-shot **29–51%** (DeepSeek-V4.1-Flash 29.3, Nemotron-3-Ultra-550B 31.7, Muse-ember 51.2), **Pqcly 63.4% pass@1 / 92.7% pass@4** (self-verify loop; 100% on the 21 held-out). Public real-repo proxies (PQCMigrate-Bench / PQCImplement-Bench source repos, 19+8 tasks): everyone 0 strict single-shot; our diffs are 89% hunk-context-match, 15/19 PQC-introducing — failure is the all-or-nothing git-apply gate, fixable by fuzzy-apply retry. GRPO was attempted and stopped (NCCL cross-container on HF Jobs) — documented honestly in `WRITEUP.md`. White Circle policy scoring: 37/41 clean, all held-out clean.

Eval prompt format (use exactly this):
```
Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).
File: <fname>

<original code>
```
Grading is mechanical, not LLM-judged. Frontier models (incl. gpt-oss-120b via HF router, claude-sonnet-4.5 via OpenRouter — real saved samples in `eval/hf_frontier_sample.json`, `eval/claude_sealed_sample*.json`) answer in prose, not diffs, and fail the grader; Pqcly emits the diff directly.

Videos for the X post live in `projects/pqcly/demo/` (v3 = gpt-oss-120b comparison). User-only remaining steps: publish writeup URL, post X draft → `finetune.post`, make HF repos public, `final_review: true`, push `work` → public fork `z99wE/halo`. Never make HF repos public or set final_review from an agent — user does that.

Keys live in `projects/pqcly/.env` (HF_TOKEN, OPENROUTER_API_KEY, WHITECIRCLE_API_KEY, BASETEN_API_KEY, NEBIUS_API_KEY). Be frugal: API calls ~$0.05–0.10 each; no idle GPU jobs.
