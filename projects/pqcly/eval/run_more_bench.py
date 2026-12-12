#!/usr/bin/env python3
"""Extra public benchmarks for base vs merged Pqcly: full MBPP-sanitized,
CRUXEval output-prediction, BigCodeBench crypto subset. GPU (transformers
batched, vllm if present). Usage:
  python3 run_more_bench.py --bench mbppfull --model /workspace/merged --tag adapter_mbppfull
  python3 run_more_bench.py --bench crux --model /workspace/merged --tag adapter_crux
  python3 run_more_bench.py --bench bcb --model /workspace/merged --tag adapter_bcb
"""
import argparse, json, os, re, subprocess, sys, tempfile
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--bench", required=True, choices=["mbppfull", "crux", "bcb"])
ap.add_argument("--model", required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--max-new", type=int, default=512)
ap.add_argument("--crux-n", type=int, default=400)
ap.add_argument("--bcb-n", type=int, default=int(os.environ.get("BCBN", "0")))
ap.add_argument("--out", default="")
args = ap.parse_args()

def load_parquet(url):
    import pandas as pd
    return pd.read_parquet(url).to_dict("records")

def run_code(code, timeout=15):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "sol.py"
        p.write_text(code)
        try:
            r = subprocess.run([sys.executable, str(p)], capture_output=True, timeout=timeout)
            return r.returncode == 0, (r.stderr or b"").decode(errors="replace")[-300:]
        except subprocess.TimeoutExpired:
            return False, "timeout"

def extract_code(text):
    m = re.search(r"```(?:python)?\n(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    return text.strip()

if __name__ == "__main__":
    try:
        from vllm import LLM, SamplingParams
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.model)
        llm = LLM(model=args.model, dtype="bfloat16", max_model_len=8192, gpu_memory_utilization=0.92)
        sp = SamplingParams(temperature=0.0, max_tokens=args.max_new)
        def gen(prompts):
            return [o.outputs[0].text for o in llm.generate(prompts, sp)]
        print("[backend] vllm", flush=True)
    except ImportError:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.model)
        mdl = AutoModelForCausalLM.from_pretrained(args.model, dtype=torch.bfloat16, device_map="auto")
        def gen(prompts):
            outs = []
            CH = int(os.environ.get("CODE_BENCH_CH", "8"))
            for i in range(0, len(prompts), CH):
                chunk = prompts[i:i+CH]
                enc = tok(chunk, return_tensors="pt", padding=True).to("cuda")
                with torch.no_grad():
                    g = mdl.generate(**enc, max_new_tokens=args.max_new, do_sample=False,
                                     pad_token_id=tok.eos_token_id)
                for j in range(g.shape[0]):
                    outs.append(tok.decode(g[j][enc["input_ids"].shape[1]:], skip_special_tokens=True))
                print(f"[gen] {min(i+CH, len(prompts))}/{len(prompts)}", flush=True)
            return outs
        print("[backend] transformers (batched)", flush=True)

    def chat(p):
        try:
            return tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False,
                                          add_generation_prompt=True,
                                          chat_template_kwargs={"enable_thinking": False})
        except TypeError:
            return tok.apply_chat_template([{"role": "user", "content": p + "\n/no_think"}],
                                          tokenize=False, add_generation_prompt=True)

    out = args.out or f"/workspace/more_bench_{args.tag}.json"
    results = {"model": args.model, "tag": args.tag, "bench": args.bench}

    def checkpoint():
        Path(out).write_text(json.dumps(results, indent=2))
        try:
            from huggingface_hub import upload_file
            upload_file(path_or_fileobj=out, path_in_repo=f"eval/more_bench_{args.tag}.json",
                        repo_id="sf0Jmn/pqcly-train", repo_type="dataset", token=os.environ["HF_TOKEN"])
            print("checkpoint saved+uploaded", flush=True)
        except Exception as e:
            print("checkpoint upload failed:", e, flush=True)

    if args.bench == "mbppfull":
        probs = load_parquet("https://huggingface.co/api/datasets/google-research-datasets/mbpp/parquet/sanitized/test/0.parquet")
        prompts = []
        for pr in probs:
            tests = "\n".join(pr["test_list"])
            prompts.append(chat(f"{pr.get('text') or pr.get('prompt', '')}\n\nComplete the following Python function:\n\n{pr['code']}\n\n# Tests:\n{tests}\n\n# Your implementation (only the function body, no tests):"))
        print(f"[mbppfull] {len(prompts)} problems", flush=True)
        comps = gen(prompts)
        passed = 0; per = []
        for pr, c in zip(probs, comps):
            ec = extract_code(c)
            code = ec if ec.startswith("def") else pr["code"] + ec
            ok, err = run_code(code + "\n\n" + "\n".join(pr["test_list"]))
            passed += int(ok)
            per.append({"task_id": pr["task_id"], "pass": ok})
        results["mbppfull"] = {"n": len(probs), "pass@1": passed / len(probs), "passed": passed, "per_task": per}
        print(f"[mbppfull] pass@1 = {results['mbppfull']['pass@1']:.4f}", flush=True)

    elif args.bench == "crux":
        probs = load_parquet("https://huggingface.co/api/datasets/cruxeval-org/cruxeval/parquet/default/test/0.parquet")[:args.crux_n]
        prompts = [chat(f"{pr['code']}\n\nPredict the exact output (return value) of calling f with this input: {pr['input']}\nOutput:") for pr in probs]
        print(f"[crux] {len(prompts)} problems", flush=True)
        comps = gen(prompts)
        passed = 0; per = []
        import ast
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
            per.append({"id": pr["id"], "pass": ok})
        results["crux"] = {"n": len(probs), "pass@1": passed / len(probs), "passed": passed, "per_task": per}
        print(f"[crux] pass@1 = {results['crux']['pass@1']:.4f}", flush=True)

    elif args.bench == "bcb":
        CRYPTO = {'hashlib', 'hmac', 'secrets', 'Crypto', 'cryptography', 'ssl', 'base64', 'zlib'}
        import ast as _ast
        allb = load_parquet("https://huggingface.co/datasets/bigcode/bigcodebench/resolve/main/data/v0.1.4-00000-of-00001.parquet")
        probs = []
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
        if args.bcb_n:
            probs = probs[:args.bcb_n]
        print(f"[bcb] {len(probs)} crypto-ish tasks", flush=True)
        prompts = [chat(str(pr["complete_prompt"])) for pr in probs]
        comps = gen(prompts)
        passed = 0; per = []
        for pr, c in zip(probs, comps):
            ec = extract_code(c)
            body = ec if "def task_func" in ec else str(pr["code_prompt"]) + ec
            full = body + "\n\n" + str(pr["test"])
            ok, err = run_code(full, timeout=20)
            passed += int(ok)
            per.append({"task_id": pr["task_id"], "pass": ok, **({"err": err} if not ok else {})})
        results["bcb"] = {"n": len(probs), "pass@1": passed / len(probs), "passed": passed, "per_task": per}
        print(f"[bcb] pass@1 = {results['bcb']['pass@1']:.4f}", flush=True)

    checkpoint()
    print("done", out, flush=True)
