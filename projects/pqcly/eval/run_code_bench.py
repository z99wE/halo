#!/usr/bin/env python3
"""Public code-benchmark eval (HumanEval + MBPP-sanitized) for base vs merged Pqcly.

Uses vLLM for fast generation. Grades by real code execution in a subprocess
with timeout. Usage:
  python run_code_bench.py --model /workspace/merged --tag adapter
  python run_code_bench.py --model Qwen/Qwen3.6-35B-A3B --tag base
"""
import argparse, json, os, re, subprocess, sys, tempfile, textwrap
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--mbpp-n", type=int, default=100)
ap.add_argument("--max-new", type=int, default=384)
ap.add_argument("--out", default="")
ap.add_argument("--skip-humaneval", action="store_true")
ap.add_argument("--skip-mbpp", action="store_true")
ap.add_argument("--chat-template", action="store_true", help="wrap prompts in the model chat template")
args = ap.parse_args()

def maybe_chat(p):
    if args.chat_template and "tok" in globals():
        try:
            return tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False,
                                          add_generation_prompt=True,
                                          chat_template_kwargs={"enable_thinking": False})
        except TypeError:
            return tok.apply_chat_template([{"role": "user", "content": p + "\n/no_think"}],
                                          tokenize=False, add_generation_prompt=True)
    return p

def load_parquet(url):
    import pandas as pd
    return pd.read_parquet(url).to_dict("records")

def load_humaneval():
    url = "https://huggingface.co/api/datasets/openai/openai_humaneval/parquet/openai_humaneval/test/0.parquet"
    try:
        from datasets import load_dataset
        return list(load_dataset("openai/openai_humaneval", split="test"))
    except Exception:
        return load_parquet(url)

def load_mbpp(n):
    base = "https://huggingface.co/api/datasets/google-research-datasets/mbpp/parquet/sanitized/test/0.parquet"
    try:
        from datasets import load_dataset
        return list(load_dataset("google-research-datasets/mbpp", "sanitized", split="test"))[:n]
    except Exception:
        return load_parquet(base)[:n]

if __name__ == "__main__":
    try:
        from vllm import LLM, SamplingParams
        llm = LLM(model=args.model, dtype="bfloat16", max_model_len=4096, gpu_memory_utilization=0.92)
        sp = SamplingParams(temperature=0.0, max_tokens=args.max_new, stop=["\n\n\ndef ", "\n\n\nclass ", "</code>"])
        def gen(prompts):
            return [o.outputs[0].text for o in llm.generate(prompts, sp)]
        print("[backend] vllm", flush=True)
    except ImportError:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.model)
        mdl = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")
        def gen(prompts):
            outs = []
            CH = int(os.environ.get("CODE_BENCH_CH", "4"))
            import traceback
            for i in range(0, len(prompts), CH):
                chunk = prompts[i:i+CH]
                enc = tok(chunk, return_tensors="pt", padding=True).to("cuda")
                try:
                    with torch.no_grad():
                        g = mdl.generate(**enc, max_new_tokens=args.max_new, do_sample=False,
                                         pad_token_id=tok.eos_token_id)
                except Exception:
                    print(f"[gen-error] chunk at {i}, falling back to batch size 1", flush=True)
                    traceback.print_exc()
                    g = None
                if g is None:
                    g = torch.cat([mdl.generate(**tok([p], return_tensors="pt").to("cuda"),
                                                max_new_tokens=args.max_new, do_sample=False,
                                                pad_token_id=tok.eos_token_id) for p in chunk], dim=0)
                    enc = tok(chunk, return_tensors="pt", padding=True).to("cuda")
                for j in range(g.shape[0]):
                    outs.append(tok.decode(g[j][enc["input_ids"].shape[1]:], skip_special_tokens=True))
                print(f"[gen] {min(i+CH, len(prompts))}/{len(prompts)}", flush=True)
            return outs
        print("[backend] transformers (batched)", flush=True)

def extract_code(text):
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    return text.strip()

def run_code(code, test_code, timeout=10):
    """Execute candidate code + tests in a subprocess; return True if all pass."""
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "sol.py"
        p.write_text(code + "\n\n" + test_code)
        try:
            r = subprocess.run([sys.executable, str(p)], capture_output=True, timeout=timeout)
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            return False

def humaneval():
    problems = load_humaneval()
    prompts = []
    for pr in problems:
        prompt = ("Read the following function signature and docstring, and fully implement "
                  "the function described. Your response should only contain the code for the function.\n\n"
                  + pr["prompt"])
        prompts.append(maybe_chat(prompt))
    print(f"[humaneval] {len(prompts)} problems, generating...", flush=True)
    comps = gen(prompts)
    passed = 0
    per = []
    for pr, c in zip(problems, comps):
        code = pr["prompt"] + extract_code(c)
        ok = run_code(code, pr["test"])
        passed += int(ok)
        per.append({"task_id": pr["task_id"], "pass": ok})
    return {"n": len(problems), "pass@1": passed / len(problems), "passed": passed, "per_task": per}

def mbpp(n):
    problems = load_mbpp(n)
    prompts = []
    for pr in problems:
        tests = "\n".join(pr["test_list"])
        prompt = (f"{pr.get('text') or pr.get('prompt', '')}\n\nComplete the following Python function:\n\n{pr['code']}"
                  f"\n\n# Tests:\n{tests}\n\n# Your implementation (only the function body, no tests):")
        prompts.append(maybe_chat(prompt))
    print(f"[mbpp] {len(prompts)} problems, generating...", flush=True)
    comps = gen(prompts)
    passed = 0
    per = []
    for i, (pr, c) in enumerate(zip(problems, comps)):
        code = pr["code"] + extract_code(c) if not extract_code(c).startswith("def") else extract_code(c)
        test_code = "\n".join(pr["test_list"])
        ok = run_code(code, test_code)
        passed += int(ok)
        per.append({"task_id": pr["task_id"], "pass": ok})
    return {"n": len(problems), "pass@1": passed / len(problems), "passed": passed, "per_task": per}

if __name__ == "__main__":
    results = {"model": args.model, "tag": args.tag, "max_new": args.max_new}
    if not args.skip_humaneval:
        results["humaneval"] = humaneval()
        print(f"[humaneval] pass@1 = {results['humaneval']['pass@1']:.4f}", flush=True)
    else:
        print("[humaneval] skipped", flush=True)
    if not args.skip_mbpp:
        results["mbpp"] = mbpp(args.mbpp_n)
        print(f"[mbpp] pass@1 = {results['mbpp']['pass@1']:.4f}", flush=True)
    else:
        print("[mbpp] skipped", flush=True)

    out = args.out or f"/workspace/code_bench_{args.tag}.json"
    Path(out).write_text(json.dumps(results, indent=2))
    print("saved", out, flush=True)

    try:
        from huggingface_hub import upload_file
        upload_file(path_or_fileobj=out, path_in_repo=f"eval/code_bench_{args.tag}.json",
                    repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=os.environ["HF_TOKEN"])
        print("uploaded to sf0Jmn/pqcly-train", flush=True)
    except Exception as e:
        print("upload failed:", e, flush=True)
