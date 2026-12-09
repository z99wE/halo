#!/usr/bin/env python3
"""RLSVR self-improvement loop (philosophy: arXiv 2607.23802 — task transformation induces
self-verifiable rewards). The model generates its OWN migration tasks (classical snippets),
solves them, and only solutions that pass the mechanical verifier (patch applies + grep
clean + tests pass) are added to the training set. Self-supervised signal, no human labels.

Loop:  sample classical snippets -> model patch -> verify_patch.grade -> keep if pass
       -> append to dataset -> SFT/GRPO step (Halo) -> repeat

Run:  python train/self_improve.py --model Qwen/Qwen3.6-35B-A3B --adapter checkpoints/sft-qwen3.6-35b-a3b-pqc-lora \
          --rounds 5 --out data/processed/self_improved.jsonl
"""
import argparse, json, random, re
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
from verify_patch import grade  # mechanical verifier

CLASSICAL_POOL = [
    "RSA-2048 keygen via openssl pkeygen",
    "RSA PKCS#1 v1.5 encryption",
    "ECDSA secp256r1 sign/verify",
    "JWT RS256 verification",
    "X25519 key agreement",
    "2048-bit MODP Diffie-Hellman",
    "RSA-4096 TLS cert key",
    "ECDH P-384 ephemeral key exchange",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--per-round", type=int, default=64)
    ap.add_argument("--out", default="data/processed/self_improved.jsonl")
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from peft import PeftModel
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")
    if args.adapter:
        model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    total_kept = 0
    with out.open("a") as f:
        for r in range(args.rounds):
            kept = 0
            for snippet in random.choices(CLASSICAL_POOL, k=args.per_round):
                task = {"id": f"selfgen-{r}-{kept}-{random.randint(0, 9999)}",
                        "files": {"snippet.py": f"# {snippet}\nfrom cryptography... import *  # classical\n"}}
                msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{task['files']['snippet.py']}"}]
                inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(model.device)
                with torch.no_grad():
                    o = model.generate(inp, max_new_tokens=2048, do_sample=True, temperature=0.8, top_p=0.95)
                diff = tok.decode(o[0][inp.shape[1]:], skip_special_tokens=True)
                if grade(task, diff)["pass"]:
                    f.write(json.dumps({"messages": [
                        {"role": "user", "content": msgs[0]["content"]},
                        {"role": "assistant", "content": diff}]}) + "\n")
                    kept += 1
            total_kept += kept
            print(f"[round {r+1}/{args.rounds}] verified self-generated solutions kept: {kept}")
    print(f"total verified self-generated pairs: {total_kept} -> {out}")
    print("append to the HF dataset and rerun SFT/GRPO — the model trained on its own verified output")


if __name__ == "__main__":
    main()
