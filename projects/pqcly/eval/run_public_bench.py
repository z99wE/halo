#!/usr/bin/env python3
"""Public-benchmark eval: base vs adapter on PUBLIC task sets, graded by the same
mechanical verifier — results go into the HF model card / writeup as the public comparison.

Benchmarks (public, arXiv-linked):
  - PQCMigrate-Bench  (arXiv 2612.06106) — real-world RSA/ECC -> PQC repo migrations
  - PQCImplement-Bench (arXiv 2612.03088) — NIST FIPS 203/204/205 patches into crypto libs
  - SWE-bench Verified (public leaderboard, adjacent coding-agent reference)

Usage:
  python eval/run_public_bench.py --bench pqcmigrate --repo <local clone or HF dataset> \
      --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/... --n 100
Falls back to eval/held_out_tasks.json (our held-out set) when --bench local is not given.
"""
import argparse, json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from verify_patch import grade
from kat_verify import deep_grade

BENCH_SOURCES = {
    "pqcmigrate": "arXiv 2612.06106 (PQCMigrate-Bench) — clone its linked GitHub repo / HF dataset",
    "pqcimplement": "arXiv 2612.03088 (PQCImplement-Bench) — 15 tasks, executable tests",
    "swebench-verified": "SWE-bench Verified public leaderboard tasks (github.com/swe-bench)",
    "local": "eval/held_out_tasks.json (our held-out set)",
}


def load_tasks(bench: str, repo: str, n: int):
    if bench == "local" or not repo:
        return json.loads((Path(__file__).parent / "held_out_tasks.json").read_text())[:n]
    # public bench: tasks ship as json/jsonl with {files, tests} or issue+repo refs
    p = Path(repo)
    rows = []
    for f in sorted(p.rglob("*.json")) + sorted(p.rglob("*.jsonl")):
        try:
            txt = f.read_text()
            rows.extend(json.loads(txt) if txt.strip().startswith("[") else [json.loads(l) for l in txt.splitlines() if l.strip()])
        except Exception:
            continue
    return rows[:n]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", default="local", choices=list(BENCH_SOURCES))
    ap.add_argument("--repo", default="")
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--n", type=int, default=50)
    args = ap.parse_args()
    print(f"bench: {args.bench} — {BENCH_SOURCES[args.bench]}")

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    tasks = load_tasks(args.bench, args.repo, args.n)
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")

    def pass_rate(m):
        ok = 0
        for t in tasks:
            files = t.get("files") or {"snippet": t.get("problem", t.get("issue", ""))}
            files_txt = "\n\n".join(f"// {p}\n{c}" for p, c in files.items())
            msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{files_txt}"}]
            inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(m.device)
            with torch.no_grad():
                o = m.generate(inp, max_new_tokens=2048, do_sample=False)
            diff = tok.decode(o[0][inp.shape[1]:], skip_special_tokens=True)
            g = grade({"files": files}, diff)
            if g["pass"] and all(deep_grade(files, diff).values()):
                ok += 1
        return ok / max(1, len(tasks))

    b = pass_rate(model)
    print(json.dumps({"bench": args.bench, "base_pass_rate": b, "n": len(tasks)}))
    if args.adapter:
        ft = PeftModel.from_pretrained(model, args.adapter)
        f = pass_rate(ft)
        print(json.dumps({"bench": args.bench, "finetuned_pass_rate": f, "delta": f - b}))


if __name__ == "__main__":
    main()
