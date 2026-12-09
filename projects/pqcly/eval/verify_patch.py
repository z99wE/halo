#!/usr/bin/env python3
"""Mechanical grader for migration patches — no human judging.
A task = {id, repo_files: {path: content}, classical_pattern: regex, pqc_pattern: regex, tests: [cmd...]}
Grader: apply model's unified diff to files, then check
  1. diff applied cleanly
  2. grep: zero matches of classical_pattern in patched files
  3. grep: pqc_pattern present
  4. tests pass (if given)
Run: python eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
"""
import json, re, subprocess, sys
from pathlib import Path

CLASSICAL = re.compile(r"\bRSA\b|ECDSA|secp256r1|X25519|RS256|DiffieHellman|DH_", re.I)
PQC = re.compile(r"ml_kem_768|ML-KEM-768|ml_dsa_65|ML-DSA-65", re.I)


def apply_diff(files: dict, diff: str) -> dict | None:
    """Minimal unified-diff applier for the eval tasks (single-file patches)."""
    lines = diff.splitlines()
    cur_file, out, i = None, [], 0
    # parse @@ hunks
    hunks = []
    for idx, l in enumerate(lines):
        if l.startswith("--- "):
            cur_file = l[4:].split("\t")[0].lstrip("ab/")
        elif l.startswith("@@"):
            hunks.append((cur_file, idx))
    if not hunks:
        return None
    result = dict(files)
    for fname, start in hunks:
        if fname not in result:
            return None
        content = result[fname].splitlines()
        new_lines, src_pos = [], 0
        i = start + 1
        while i < len(lines) and not lines[i].startswith("@@") and not lines[i].startswith("--- "):
            l = lines[i]
            if l.startswith("-"):
                src_pos += 1
            elif l.startswith("+"):
                new_lines.append(l[1:])
            else:
                src_pos += 1
            i += 1
        result[fname] = "\n".join(content[:src_pos] + new_lines + content[src_pos:])
    return result


def grade(task: dict, diff: str) -> dict:
    patched = apply_diff(task["files"], diff)
    if patched is None:
        return {"pass": False, "reason": "patch did not apply"}
    text = "\n".join(patched.values())
    checks = {
        "no_classical": not CLASSICAL.search(text),
        "has_pqc": bool(PQC.search(text)),
    }
    if task.get("tests"):
        try:
            subprocess.run(task["tests"], shell=True, capture_output=True, timeout=60, check=True)
            checks["tests"] = True
        except Exception:
            checks["tests"] = False
    checks["pass"] = all(checks.values())
    return checks


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--tasks", default="eval/held_out_tasks.json")
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    tasks = json.loads(Path(args.tasks).read_text())
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    def score(m):
        ok = 0
        for t in tasks:
            files_txt = "\n\n".join(f"// {p}\n{c}" for p, c in t["files"].items())
            msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{files_txt}"}]
            inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(m.device)
            with torch.no_grad():
                out = m.generate(inp, max_new_tokens=2048, do_sample=False)
            diff = tok.decode(out[0][inp.shape[1]:], skip_special_tokens=True)
            if grade(t, diff)["pass"]:
                ok += 1
        return ok / len(tasks)

    print(json.dumps({"base_pass_rate": score(model)}))


if __name__ == "__main__": main()
