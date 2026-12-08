#!/usr/bin/env python3
"""Base-vs-adapter pass rate on held-out migration tasks (mechanical + KAT/hybrid/side-channel grader).
Run: python eval/run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora
"""
import argparse, json
from pathlib import Path
from verify_patch import grade
from kat_verify import deep_grade


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--tasks", default=str(Path(__file__).parent / "held_out_tasks.json"))
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    tasks = json.loads(Path(args.tasks).read_text())
    tok = AutoTokenizer.from_pretrained(args.model)
    base = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")

    def pass_rate(m):
        ok = 0
        for t in tasks:
            files_txt = "\n\n".join(f"// {p}\n{c}" for p, c in t["files"].items())
            msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{files_txt}"}]
            inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(m.device)
            with torch.no_grad():
                out = m.generate(inp, max_new_tokens=2048, do_sample=False)
            diff = tok.decode(out[0][inp.shape[1]:], skip_special_tokens=True)
            ok += 1 if (grade(t, diff)["pass"] and all(deep_grade(t["files"], diff).values())) else 0
        return ok / len(tasks)

    b = pass_rate(base)
    print(json.dumps({"base_pass_rate": b}))
    if args.adapter:
        ft = PeftModel.from_pretrained(base, args.adapter)
        f = pass_rate(ft)
        print(json.dumps({"finetuned_pass_rate": f, "delta": f - b}))


if __name__ == "__main__":
    main()
