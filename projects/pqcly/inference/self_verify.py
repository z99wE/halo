#!/usr/bin/env python3
"""Self-verifying inference (S* test-time scaling, arXiv 2502.14382; self-verification
arXiv 2501.19306): generate k candidate patches, grade each with the EXECUTABLE verifier
(eval/verify_patch.py), return the first passing one (or best-scoring). Unlike LLM-judged
verification, the checker is exact — no reward hacking possible.

Run: python inference/self_verify.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora --k 8
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
from verify_patch import grade


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--tasks", default=str(Path(__file__).parent.parent / "eval" / "held_out_tasks.json"))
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

    def solve(files_txt: str):
        msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{files_txt}"}]
        inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(model.device)
        with torch.no_grad():
            outs = model.generate(inp, max_new_tokens=2048, do_sample=True, temperature=0.8, top_p=0.95,
                                  num_return_sequences=args.k)
        return [tok.decode(o[inp.shape[1]:], skip_special_tokens=True) for o in outs]

    pass1 = passk = 0
    for t in tasks:
        files_txt = "\n\n".join(f"// {p}\n{c}" for p, c in t["files"].items())
        cands = solve(files_txt)
        grades = [grade(t, d) for d in cands]
        if grades[0]["pass"]: pass1 += 1
        if any(g["pass"] for g in grades): passk += 1
    n = len(tasks)
    print(json.dumps({"pass@1": pass1 / n, f"self_verify_pass@{args.k}": passk / n, "tasks": n}))


if __name__ == "__main__":
    main()
