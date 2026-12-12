#!/usr/bin/env python3
"""Base-model HumanEval/MBPP via the HF inference router (pay-per-token, no GPU).
Grades locally with the same executor as run_code_bench.py. Usage:
  python3 run_code_bench_router.py   # writes eval/code_bench_base.json + uploads
"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = ["run_code_bench.py", "--model", "unused", "--tag", "router"]  # satisfy its argparse on import
from run_code_bench import load_humaneval, load_mbpp, extract_code, run_code
import urllib.request
import time

MODEL = "Qwen/Qwen3.6-35B-A3B"
TOKEN = os.environ["HF_TOKEN"]

def gen_router(prompts, max_new=384):
    outs = []
    for i, p in enumerate(prompts):
        body = json.dumps({"model": MODEL, "messages": [{"role": "user", "content": p + "\n/no_think"}],
                           "max_tokens": max_new, "temperature": 0.0}).encode()
        req = urllib.request.Request("https://router.huggingface.co/v1/chat/completions", data=body,
            headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
        resp = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=300) as r:
                    resp = json.load(r)
                break
            except Exception as e:
                print(f"[retry {attempt+1}] {type(e).__name__}", flush=True)
                time.sleep(5)
        if resp is None:
            outs.append("")
            continue
        c = resp["choices"][0]["message"].get("content") or ""
        if isinstance(c, list):
            c = "".join(x.get("text", "") for x in c)
        outs.append(c)
        if (i + 1) % 20 == 0:
            print(f"[gen] {i+1}/{len(prompts)}", flush=True)
    return outs

def bench(name, problems, prompt_fn, code_fn, test_fn, n=None):
    probs = problems[:n] if n else problems
    prompts = [prompt_fn(p) for p in probs]
    print(f"[{name}] {len(prompts)} problems via router...", flush=True)
    comps = gen_router(prompts)
    passed = 0
    for pr, c in zip(probs, comps):
        code = code_fn(pr, c)
        if run_code(code, test_fn(pr)):
            passed += 1
    return {"n": len(probs), "pass@1": passed / len(probs), "passed": passed}

he = load_humaneval()
mb = load_mbpp(100)
results = {"model": MODEL, "tag": "base", "provider": "hf-router"}
results["humaneval"] = bench("humaneval", he,
    lambda pr: ("Read the following function signature and docstring, and fully implement "
                "the function described. Your response should only contain the code for the function.\n\n" + pr["prompt"]),
    lambda pr, c: pr["prompt"] + extract_code(c),
    lambda pr: pr["test"])
print("humaneval base pass@1 =", results["humaneval"]["pass@1"], flush=True)
results["mbpp"] = bench("mbpp", mb,
    lambda pr: (f"{pr.get('text') or pr.get('prompt', '')}\n\nComplete the following Python function:\n\n{pr['code']}"
                f"\n\n# Tests:\n" + "\n".join(pr["test_list"]) + "\n\n# Your implementation (only the function body, no tests):"),
    lambda pr, c: pr["code"] + extract_code(c) if not extract_code(c).startswith("def") else extract_code(c),
    lambda pr: "\n".join(pr["test_list"]))
print("mbpp base pass@1 =", results["mbpp"]["pass@1"], flush=True)

out = Path(__file__).parent / "code_bench_base.json"
out.write_text(json.dumps(results, indent=2))
print("saved", out, flush=True)
try:
    from huggingface_hub import upload_file
    upload_file(path_or_fileobj=str(out), path_in_repo="eval/code_bench_base.json",
                repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=TOKEN)
    print("uploaded", flush=True)
except Exception as e:
    print("upload failed:", e, flush=True)
