#!/usr/bin/env python3
"""Base-vs-adapter eval on the sealed task sets (mechanical + deep grader).

Measures, per task set (synthetic held-out + sealed wild real-world):
  - base model pass@1 (greedy)
  - adapter pass@1 (greedy)
  - adapter pass@k (sampled; verifier selects the first passing sample)

Prompts use the EXACT training format so the measurement is the fine-tune,
not a format shift. Results JSON is written for upload.

Run: python run_eval.py --model Qwen/Qwen3.6-35B-A3B --adapter <path> --k 4
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from verify_patch import grade
from kat_verify import deep_grade

PROMPT = "Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768)."


def build_user(task):
    parts = []
    for fname, code in task["files"].items():
        parts.append(f"{PROMPT}\nFile: {fname}\n\n{code}")
    return "\n\n".join(parts)


def passed(task, diff):
    g = grade(task, diff)
    if not g.get("pass"):
        return False
    d = deep_grade(task["files"], diff)
    # required: PQC present, CBOM complete, no secret-dependent branch
    return bool(d.get("has_pqc") and d.get("cbom_complete") and d.get("no_secret_dependent_branch"))


def gen(m, tok, task, max_new=3072, do_sample=False):
    import torch
    msgs = [{"role": "user", "content": build_user(task)}]
    # enable_thinking=False: Qwen3.6 is a hybrid reasoner; without suppression it
    # emits a reasoning preamble instead of the bare diff the grader needs
    # (verified by eval/debug_merge.py debug v2: heldout-rsa_oaep passes fully).
    enc = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True,
                                  return_tensors="pt", enable_thinking=False)
    # transformers may return a BatchEncoding (dict) or a raw tensor depending on version
    input_ids = enc["input_ids"] if hasattr(enc, "keys") and "input_ids" in enc else enc
    if hasattr(input_ids, "to"):
        input_ids = input_ids.to(m.device)
    attention_mask = None
    if hasattr(enc, "keys") and "attention_mask" in enc:
        attention_mask = enc["attention_mask"].to(m.device)
    kw = dict(max_new_tokens=max_new, do_sample=do_sample)
    if do_sample:
        kw.update(temperature=0.7, top_p=0.95)
    gen_kw = dict(input_ids=input_ids, **kw)
    if attention_mask is not None:
        gen_kw["attention_mask"] = attention_mask
    with torch.no_grad():
        out = m.generate(**gen_kw)
    return tok.decode(out[0][input_ids.shape[1]:], skip_special_tokens=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3.6-35B-A3B")
    ap.add_argument("--adapter", default="", help="PEFT adapter dir (stock peft load; NOT for Halo mixed expert-LoRA adapters)")
    ap.add_argument("--merged", default="", help="Merged model dir (from merge_peft_adapters --streaming); evaluated as 'adapter'")
    ap.add_argument("--tasks", default="held_out_tasks.json,wild_eval_tasks.json")
    ap.add_argument("--k", type=int, default=4)
    ap.add_argument("--max-new", type=int, default=3072)
    ap.add_argument("--out", default="eval_results.json")
    ap.add_argument("--skip-base", action="store_true", help="adapter-only pass (base already measured); result keys kept for compatibility")
    args = ap.parse_args()
    assert args.adapter or args.merged, "need --adapter or --merged"

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    sets = {}
    for name in args.tasks.split(","):
        p = Path(__file__).parent / name
        if p.exists():
            sets[name] = json.loads(p.read_text())
    all_tasks = [(name, t) for name, ts in sets.items() for t in ts]
    print(f"eval tasks: { {k: len(v) for k, v in sets.items()} }", flush=True)

    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16, device_map="auto")

    results = {"tasks": {k: len(v) for k, v in sets.items()}}

    def eval_model(m, label, sample_k=1):
        ok, per = 0, []
        for sname, t in all_tasks:
            trials = []
            first = gen(m, tok, t, max_new=args.max_new)
            trials.append(passed(t, first))
            for _ in range(sample_k - 1):
                trials.append(passed(t, gen(m, tok, t, max_new=args.max_new, do_sample=True)))
            p1 = trials[0]
            pk = any(trials)
            ok += p1
            per.append({"set": sname, "id": t.get("id"), "pass@1": p1, f"pass@{sample_k}": pk,
                        "gen": first})  # raw generation kept for White Circle policy scoring
            print(f"[{label}] {sname}:{t.get('id')} pass@1={p1}", flush=True)
        rate = ok / max(len(all_tasks), 1)
        results[label] = {"pass@1": rate}
        print(json.dumps({label: rate}), flush=True)
        return per

    if not args.skip_base:
        base_per = eval_model(model, "base", sample_k=1)
        results["base_per_task"] = base_per
    else:
        results["base"] = {"pass@1": 0.0, "note": "measured in the full run; skipped here"}
        del model
        import gc
        gc.collect()
        torch.cuda.empty_cache()

    if args.merged:
        ft = AutoModelForCausalLM.from_pretrained(args.merged, torch_dtype=torch.bfloat16, device_map="auto")
        ft_per = eval_model(ft, "adapter", sample_k=args.k)
        results["adapter_per_task"] = ft_per
        results["adapter"]["merged_from"] = args.merged
    else:
        from peft import PeftModel
        ft = PeftModel.from_pretrained(model, args.adapter)
        ft_per = eval_model(ft, "adapter", sample_k=args.k)
        results["adapter_per_task"] = ft_per
    b = results["base"]["pass@1"]
    a = results["adapter"]["pass@1"]
    results["adapter"]["pass@k"] = sum(1 for r in ft_per if r.get(f"pass@{args.k}")) / max(len(ft_per), 1)
    results["delta_pass@1"] = a - b

    Path(args.out).write_text(json.dumps(results, indent=1))
    print(f"results -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
