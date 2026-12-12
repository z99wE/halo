# Pqcly submission — handoff for next session/IDE

Repo: `/Users/souvikchakraborty/shippa/Post training/halo-private`, branch `work`, all pushed to `origin work` (z99wE/halo-private).
Deadline: **Dec 13 11:59 PM PT**. Python: `~/pqcly-fireworks/.venv/bin/python`. Keys: `projects/pqcly/.env` (HF_TOKEN, WHITECIRCLE_API_KEY, OPENROUTER, OPENAI).

## HARD RULES (user-only actions — never do autonomously)
- Never make HF repos public, never set `final_review: true`, never push to public fork `z99wE/halo`.
- No idle GPU: check `GET https://huggingface.co/api/jobs/sf0Jmn?limit=5` with `Authorization: Bearer $HF_TOKEN`; cancel stragglers with `POST /api/jobs/sf0Jmn/<id>/cancel`.
- Plain commit messages, no attribution trailers.

## Where we stand (all measured, committed)
- **Sealed 41-task eval (competition grader):** base 0.0% → SFT adapter **63.4% pass@1 / 92.7% pass@4** (held-out 76.2%/100%). Frontier zero-shot same grader: Muse-ember 51.2%, Nemotron-3-Ultra 31.7%, DeepSeek-V4.1-Flash 29.3%.
- **Public PQC proxies (19 PQCMigrate-Bench + 8 PQCImplement tasks):** all models **0 strict** (all-or-nothing `git apply`); adapter has **89% mean hunk context-match, 15/19 valid PQC diffs** — failure is patch mechanics (line offsets), not knowledge. Failure analysis in `eval/public_failure_analysis.json`, `eval/failure_analysis.py`.
- **Public code benchmarks (base vs adapter):** HumanEval 100%→25% (chat) / 44.5% (raw); MBPP-100 95%→50%; MBPP-full-257 96.1%→54.9%; CRUXEval 65.0%→63.0%; BigCodeBench-crypto-82 65.9%→8.3%. Raw JSON in `eval/code_bench_*.json`, `eval/more_bench_*.json`. Reported honestly in WRITEUP.md.
- **White Circle policy scoring:** 37/41 clean (90.2%), 4 flags all on wild tasks that also fail mechanically. `eval/whitecircle_scores.json`.
- **GRPO/RLVR attempt: stopped** (NCCL cross-container on HF Jobs overlay failed; diagnosis committed). Do not retry on HF Jobs.
- Videos for X post in `projects/pqcly/demo/` (v5 = gpt-6.3-astra vs pqcly, big fonts, 1920x1080). X draft: `X_POST_DRAFT.md`.
- Frontier-failure evidence committed: `eval/hf_frontier_sample.json`, `claude_sealed_sample*.json`, `nemotron_free_*.json` (free via OR `:free`), `openai_gpt56*_*.json`, `openai_gpt63astra_*.json`.

## Open decision (user was deciding): improve public scores?
Options discussed:
1. **Fuzzy-apply + verifier-retry gate on the 19 public repos** (~2-4 h, ~$5 GPU). Changes the *grader*, not the model; frame honestly ("same retry mechanism the track's own pass@4 uses"). Could move 0/19 → X/19. Highest ROI. Not started.
2. **Multi-task SFT rerun (PQC + general code mix)** (~4-6 h, ~$15-25). May cut the general-benchmark regression; risks the 63.4% sealed lead. Re-run sealed eval as guard. Not started.
3. More PQC data / longer training: risk of overfitting to our own exam. Not recommended.

## Eval harness (reusable)
- `eval/run_code_bench.py` / `run_more_bench.py` — GPU (transformers batched, CH env `CODE_BENCH_CH`, `MAXNEW`, `CRUXN`, `BCBN`); router variants `*_router.py` run base model via `https://router.huggingface.co/v1/chat/completions` (reasoning model — needs big `max_tokens` for crux/bcb; thinking can't be disabled via API).
- GPU job template: POST `https://huggingface.co/api/jobs/sf0Jmn`, keys `dockerImage` (hopper-1.3.0 image), `command` list, `flavor: rtx-pro-6000`, `timeout: 5400` (effective cap ~30 min — "Job timeout" at ~1795 s), `volumes: [{type: dataset, source: sf0Jmn/pqcly-train, mountPath: /workspace/code}]`, `secrets: {HF_TOKEN}`. Logs: `GET .../jobs/sf0Jmn/<id>/logs` (SSE, use `--max-time`). Stage files via `upload_file(..., repo_id='sf0Jmn/pqcly-train', repo_type='dataset')`; fetch results via `hf_hub_download`. Merged model already at `sf0Jmn/pqcly-merged`.
- Sealed eval: `eval/run_eval.py` (job pattern in WRITEUP.md "Reproduce").

## User-only final checklist (before Dec 13 11:59 PM PT)
1. Publish writeup publicly (HF Space or Lovable, no sign-in) → `writeup:` in `competition/submission.yaml`
2. Post X draft → post URL into `finetune.post` in `competition/submission.yaml`
3. Make HF repos public: `sf0Jmn/pqcly-qwen3.6-35b-lora`, `pqcly-sft`, `pqcly-train`, `pqcly-merged`, `pqcly-trajectories`
4. `final_review: true` in `competition/submission.yaml`
5. Push `work` → `z99wE/halo`; push nothing after cutoff.

## Live app (BYOT — zero cost to owner, all deployed)
- Frontend (getpqcly React app): **https://getpqcly.pages.dev** (Cloudflare Pages, free tier)
- HF static Space (BYOT playground: visitor pastes own hf_ token; browser calls HF router directly; verify + local-run instructions): **https://huggingface.co/spaces/sf0Jmn/getpqcly** (static sdk = free, no PRO needed; Gradio/Docker Spaces now require PRO/402)
- Public LoRA adapter: **sf0Jmn/pqcly-qwen3.6-35b-lora** (made public per user request; datasets pqcly-train/pqcly-trajectories and pqcly-merged stay private)
- Public GGUF repo: **sf0Jmn/pqcly-gguf** — files: pqcly-qwen3.6-35b-f16.gguf, -q8_0.gguf, -q4_k_m.gguf (21.7 GB; ollama: `ollama run hf.co/sf0Jmn/pqcly-gguf:pqcly-qwen3.6-35b-q4_k_m.gguf`)
- getpqcly app interfaces (repo z99wE/getpqcly): React frontend expects REST backend at VITE_API_URL (/auth/login, /experiments, /experiments/:id/migrate|status|report|verify); CLI has --hf-token BYOT flag. Backend is placeholder — the Space + GGUF + public LoRA are the real BYOT path.
- Note: custom LoRA cannot be served via HF router (public models only), so true zero-owner-cost inference of the adapter = visitor runs it locally (PEFT or Ollama GGUF). Anything server-side with GPU is billed to the owner — avoided.

## Current runtime state
- No GPU jobs running. Caffeinate active (Mac stays awake). No cron loops.
