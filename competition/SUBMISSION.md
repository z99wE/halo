# Submission

## Track

- Track: ft-hf
- Model: meta-llama/Llama-3.1-8B-Instruct
- Best-use tracks: firecrawl, white-circle, lovable
- Team lead: @z99wE
- Branch of the public fork that holds the final code: work

## What changed and why

OpenHealth QA post-trains Llama-3.1-8B-Instruct with Halo (LoRA SFT, optional offline GRPO
with White Circle trajectory rewards) on a public-health Q&A dataset built from authoritative
sources: Linkup finds MedlinePlus/NIH/WHO/CDC pages, Firecrawl scrapes them, and the Mistral
API generates and self-filters plain-language Q&A pairs with source citations and clinician
disclaimers. The goal is a small open model that answers common health questions safely and
readably, served free to the public on Cloudflare Workers AI via a BYO LoRA. All project code
is under `projects/health-qa/`; Halo itself is unchanged.

## Result

Public-benchmark comparison, base vs fine-tuned adapter with identical 5-shot prompts:
PubMedQA (pqa_labeled) and MedMCQA (validation) via `projects/health-qa/eval/run_benchmarks.py`,
plus our held-out 40-item public-health MCQ and disclaimer rate via `eval/run_eval.py`.
The fine-tuned adapter must beat the base on both public benchmarks; results are published in
the HuggingFace model card and the public writeup. Judges rerun with 3 seeds.
Numbers are filled in `submission.yaml` once measured on H100; not yet measured at this commit.

## How to reproduce

```bash
python projects/health-qa/eval/run_eval.py --model meta-llama/Llama-3.1-8B-Instruct --adapter checkpoints/sft-llama31-8b-openhealth-lora
```

Training (GPU host, Hopper/Blackwell, whitehalo 1.3.0): `whitehalo launch sft projects/health-qa/configs/sft-llama31-8b-health-lora.yaml -n 1 -- --report_to=none`

## What it builds on

Halo (whitecircle/halo, competition branch, base_commit d18283633f241412d888c2d9a3c3858698be38bd).
Base model meta-llama/Llama-3.1-8B-Instruct (Meta license). Sources: MedlinePlus, NIH, WHO, CDC
pages (public). Data generated with mistral-large-latest via Mistral API.

## Limits

Not a medical device; never diagnoses or doses. English-only v1. Eval set is small (40 items).
Cloudflare free-tier request allowance applies to public serving.

## Acknowledgment

- Rules read and accepted by: @z99wE, 2026-12-08
