#!/usr/bin/env python3
"""Base-model MBPP-full / CRUXEval / BigCodeBench-crypto via the HF inference
router (pay-per-token, no GPU). Same prompts/graders as run_more_bench.py.
Usage: python3 run_more_bench_router.py [mbppfull|crux|bcb|all]
"""
import json, os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
WHICH = sys.argv[1] if len(sys.argv) > 1 else "all"
sys.path.insert(0, str(Path(__file__).parent))
sys.argv = ["run_more_bench.py", "--bench", "mbppfull", "--model", "unused", "--tag", "router"]  # satisfy argparse on import
from run_more_bench import load_parquet, extract_code, run_code  # noqa

MODEL = "Qwen/Qwen3.6-35B-A3B"
TOKEN = os.environ["HF_TOKEN"]

def gen_router(prompts, max_new=512):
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
        if (i + 1) % 25 == 0:
            print(f"[gen] {i+1}/{len(prompts)}", flush=True)
    return outs

def save(tag, results):
    out = f"eval/more_bench_base_{tag}.json"
    Path(out).write_text(json.dumps(results, indent=2))
    print("saved", out, flush=True)
    from huggingface_hub import upload_file
    upload_file(path_or_fileobj=out, path_in_repo=f"eval/more_bench_base_{tag}.json",
                repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=TOKEN)
    print("uploaded", flush=True)

def do_mbppfull():
    probs = load_parquet("https://huggingface.co/api/datasets/google-research-datasets/mbpp/parquet/sanitized/test/0.parquet")
    prompts = []
    for pr in probs:
        tests = "\n".join(pr["test_list"])
        prompts.append(f"{pr.get('text') or pr.get('prompt', '')}\n\nComplete the following Python function:\n\n{pr['code']}\n\n# Tests:\n{tests}\n\n# Your implementation (only the function body, no tests):")
    print(f"[mbppfull] {len(prompts)} problems via router", flush=True)
    comps = gen_router(prompts)
    passed = 0
    for pr, c in zip(probs, comps):
        ec = extract_code(c)
        code = ec if ec.startswith("def") else pr["code"] + ec
        ok, _ = run_code(code + "\n\n" + "\n".join(pr["test_list"]))
        passed += int(ok)
    r = {"model": MODEL, "tag": "base", "bench": "mbppfull", "n": len(probs), "pass@1": passed / len(probs), "passed": passed}
    print(f"[mbppfull] base pass@1 = {r['pass@1']:.4f}", flush=True)
    save("mbppfull", r)

def do_crux(n=400):
    probs = load_parquet("https://huggingface.co/api/datasets/cruxeval-org/cruxeval/parquet/default/test/0.parquet")[:n]
    prompts = [f"{pr['code']}\n\nPredict the exact output (return value) of calling f with this input: {pr['input']}\nOutput:" for pr in probs]
    print(f"[crux] {len(prompts)} problems via router", flush=True)
    comps = gen_router(prompts, max_new=2048)
    import ast
    passed = 0
    for pr, c in zip(probs, comps):
        ec = extract_code(c)
        cands = [ec.splitlines()[-1].strip() if ec else "", ec.strip()]
        exp = str(pr["output"]).strip()
        ok = any(g == exp for g in cands)
        if not ok:
            for g in cands:
                try:
                    if ast.literal_eval(g) == ast.literal_eval(exp):
                        ok = True
                        break
                except Exception:
                    pass
        passed += int(ok)
    r = {"model": MODEL, "tag": "base", "bench": "crux", "n": len(probs), "pass@1": passed / len(probs), "passed": passed}
    print(f"[crux] base pass@1 = {r['pass@1']:.4f}", flush=True)
    save("crux", r)

def do_bcb():
    CRYPTO = {'hashlib', 'hmac', 'secrets', 'Crypto', 'cryptography', 'ssl', 'base64', 'zlib'}
    allb = load_parquet("https://huggingface.co/datasets/bigcode/bigcodebench/resolve/main/data/v0.1.4-00000-of-00001.parquet")
    probs = []
    import ast as _ast
    for r in allb:
        libs = r["libs"]
        if isinstance(libs, str):
            try:
                libs = _ast.literal_eval(libs)
            except Exception:
                libs = []
        libs = set(libs)
        txt = (str(r["instruct_prompt"]) + " " + str(r["code_prompt"])).lower()
        if libs & CRYPTO or re.search(r'crypt|hash|hmac|sha|aes|rsa|encrypt|decrypt|cipher|md5|sha256|base64', txt):
            probs.append(r)
    print(f"[bcb] {len(probs)} crypto-ish tasks via router", flush=True)
    prompts = [str(pr["complete_prompt"]) for pr in probs]
    comps = gen_router(prompts, max_new=8192)
    passed = 0
    for pr, c in zip(probs, comps):
        ec = extract_code(c)
        body = ec if "def task_func" in ec else str(pr["code_prompt"]) + ec
        full = body + "\n\n" + str(pr["test"])
        ok, _ = run_code(full, timeout=20)
        passed += int(ok)
    r = {"model": MODEL, "tag": "base", "bench": "bcb", "n": len(probs), "pass@1": passed / len(probs), "passed": passed}
    print(f"[bcb] base pass@1 = {r['pass@1']:.4f}", flush=True)
    save("bcb", r)

if WHICH in ("mbppfull", "all"): do_mbppfull()
if WHICH in ("crux", "all"): do_crux()
if WHICH in ("bcb", "all"): do_bcb()
