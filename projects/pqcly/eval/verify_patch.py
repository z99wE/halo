from __future__ import annotations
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
import json, re, subprocess, sys, pathlib
from pathlib import Path

CLASSICAL = re.compile(r"\bRSA\b|ECDSA|secp256r1|X25519(?!MLKEM768)|RS256|DiffieHellman|DH_", re.I)
PQC = re.compile(r"ml_kem_768|ML-KEM-768|ml_dsa_65|ML-DSA-65", re.I)


def apply_diff(files: dict, diff: str) -> dict | None:
    """Apply a unified diff (multi-file, multi-hunk). Robust to LLM quirks:
    accepts @@ headers with or without line numbers, and falls back to a
    content search when the stated position does not match. Returns the new
    file map, or None if the diff cannot be applied."""
    out, cur_file = dict(files), None
    lines = diff.splitlines()
    hunks, i = [], 0
    while i < len(lines):
        l = lines[i]
        if l.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            cur_file = lines[i + 1][4:].split("\t")[0].lstrip("b/").strip()
            i += 2
            continue
        if l.startswith("@@"):
            if cur_file is None:
                return None
            m = re.match(r"@@[^@]*\+(\d+)?[^@]*@@", l)
            new_start = int(m.group(1)) if m and m.group(1) else None
            j = i + 1
            while j < len(lines) and not lines[j].startswith("@@") and not lines[j].startswith("--- "):
                j += 1
            hunks.append((cur_file, new_start, lines[i + 1:j]))
            i = j
            continue
        i += 1
    if not hunks:
        return None
    by_file = {}
    for fname, new_start, hl in hunks:
        if fname not in out:
            return None
        by_file.setdefault(fname, []).append((new_start, hl))
    for fname, hunk_list in by_file.items():
        content = out[fname].splitlines()
        for new_start, hl in hunk_list:
            # sequences: src consumes original lines, new is what replaces them
            src_seq, new_seq, pure_add = [], [], True
            for l in hl:
                if l.startswith("+"):
                    new_seq.append(l[1:])
                elif l.startswith("-"):
                    src_seq.append(l[1:])  # removed: consumes a source line, adds nothing
                    pure_add = False
                else:
                    body = l[1:] if l.startswith(" ") else l
                    src_seq.append(body); new_seq.append(body)
                    pure_add = False
            pos = None
            if not pure_add:
                # try the stated position first, then search anywhere
                if new_start is not None and new_start - 1 <= len(content) \
                        and content[new_start - 1:new_start - 1 + len(src_seq)] == src_seq:
                    pos = new_start - 1
                else:
                    for k in range(len(content) - len(src_seq) + 1):
                        if content[k:k + len(src_seq)] == src_seq:
                            pos = k
                            break
                if pos is None:
                    return None
            else:
                pos = new_start - 1 if new_start else 0
                pos = min(pos, len(content))
            content[pos:pos + len(src_seq)] = new_seq
        out[fname] = "\n".join(content)
    return out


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
        # SECURITY: model-generated patches may contain arbitrary code; run graded
        # tests in an isolated temp cwd with a hard timeout, never in the repo tree.
        import tempfile
        with tempfile.TemporaryDirectory(prefix="pqcly-grade-") as sandbox:
            for fname, content in patched.items():
                (pathlib.Path(sandbox) / fname).write_text(content)
            try:
                subprocess.run(task["tests"], shell=True, capture_output=True,
                               timeout=60, check=True, cwd=sandbox)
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
