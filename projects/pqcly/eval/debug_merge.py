#!/usr/bin/env python3
"""Debug the merged model: generate on one TRAINING pair (the fine-tune saw it
twice; a healthy merge must reproduce its diff) and one held-out task, print
the raw generations and grade them. Decides between 'merge broke the deltas'
vs 'eval/generalization problem' in one cheap run.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, "/workspace/code/eval")
from verify_patch import grade
from kat_verify import deep_grade

MERGED = sys.argv[1] if len(sys.argv) > 1 else "/workspace/merged"

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

# --- 1. pull one training pair from the private SFT dataset ---
from huggingface_hub import hf_hub_download
import os, pyarrow.parquet as pq
p = hf_hub_download("sf0Jmn/pqcly-sft", "data/train-00000-of-00001.parquet",
                    repo_type="dataset", token=os.environ["HF_TOKEN"])
tbl = pq.read_table(p, columns=["messages"]).slice(0, 1).to_pylist()[0]
train_user = next(m["content"] for m in tbl["messages"] if m["role"] == "user")
train_target = next(m["content"] for m in tbl["messages"] if m["role"] == "assistant")
print("=== TRAIN PAIR USER (first 200) ===", flush=True)
print(train_user[:200], flush=True)

# --- 2. one held-out task ---
tasks = json.loads(Path("/workspace/code/eval/held_out_tasks.json").read_text())
held = next(t for t in tasks if t["id"] == "heldout-rsa_oaep")

def build_user(task):
    parts = []
    for fname, code in task["files"].items():
        parts.append(f"Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).\nFile: {fname}\n\n{code}")
    return "\n\n".join(parts)

tok = AutoTokenizer.from_pretrained(MERGED)
model = AutoModelForCausalLM.from_pretrained(MERGED, torch_dtype=torch.bfloat16, device_map="auto")

def gen(user, enable_thinking=None):
    msgs = [{"role": "user", "content": user}]
    kw_tpl = dict(tokenize=True, add_generation_prompt=True, return_tensors="pt")
    if enable_thinking is not None:
        kw_tpl["enable_thinking"] = enable_thinking
    enc = tok.apply_chat_template(msgs, **kw_tpl)
    input_ids = enc["input_ids"] if hasattr(enc, "keys") and "input_ids" in enc else enc
    if hasattr(input_ids, "to"):
        input_ids = input_ids.to(model.device)
    kw = dict(input_ids=input_ids, max_new_tokens=2048, do_sample=False)
    if hasattr(enc, "keys") and "attention_mask" in enc:
        kw["attention_mask"] = enc["attention_mask"].to(model.device)
    with torch.no_grad():
        out = model.generate(**kw)
    return tok.decode(out[0][input_ids.shape[1]:], skip_special_tokens=True)

def difflib_ratio(a, b):
    import difflib
    return difflib.SequenceMatcher(None, a, b).ratio()


def report(label, task_or_files, user, diff):
    print(f"\n=== {label} RAW GENERATION (first 500 chars) ===", flush=True)
    print(diff[:500], flush=True)
    print(f"=== {label} TAIL (last 300) ===", flush=True)
    print(diff[-300:], flush=True)
    try:
        g = grade(task_or_files, diff)
        print(f"=== {label} grade: {g}", flush=True)
        if isinstance(task_or_files, dict) and task_or_files.get("files"):
            print(f"=== {label} deep: {deep_grade(task_or_files['files'], diff)}", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"=== {label} grade error: {type(e).__name__}: {e}", flush=True)

# training pair + held-out task, in BOTH thinking modes: default (thinking on)
# and enable_thinking=False (hybrid suppression — expected to match training render)
for mode, label in ((None, "THINK-DEFAULT"), (False, "NOTHINK")):
    d1 = gen(train_user, enable_thinking=mode)
    report(f"{label} TRAIN-PAIR", {"files": {"code.py": train_user}}, train_user, d1)
    print(f"=== {label} TRAIN-PAIR similarity to training target: {difflib_ratio(d1, train_target):.3f}", flush=True)
    d2 = gen(build_user(held), enable_thinking=mode)
    report(f"{label} HELDOUT-RSA_OAEP", held, build_user(held), d2)
print("DEBUG DONE", flush=True)
