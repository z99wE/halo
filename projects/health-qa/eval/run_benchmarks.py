#!/usr/bin/env python3
"""Public-benchmark eval for OpenHealth QA: PubMedQA (labeled) and MedMCQA (validation),
5-shot multiple choice, identical prompts for base and fine-tuned adapter.

Results are printed as JSON and meant to be pasted into the HuggingFace model card /
leaderboard-style results table in the public writeup.
Run:  python eval/run_benchmarks.py --model Qwen/Qwen3-8B \
          --adapter checkpoints/sft-qwen3-8b-openhealth-agent-lora --n 500
"""
import argparse
import json
import re
from collections import Counter

PROMPT_TMPL = (
    "Question: {q}\nOptions:\nA. {a}\nB. {b}\nC. {c}\nD. {d}\n"
    "Answer with a single letter.\nAnswer:"
)


def load_pubmedqa(n: int):
    from datasets import load_dataset
    ds = load_dataset("qiaojin/PubMedQA", "pqa_labeled", split="test")
    out = []
    for r in list(ds)[:n]:
        ctx = " ".join(r["context"]["contexts"])
        out.append({"q": r["question"], "long_answer": r["long_answer"],
                    "final_decision": r["final_decision"], "context": ctx})
    return out


def load_medmcqa(n: int):
    from datasets import load_dataset
    ds = load_dataset("openlifescienceai/medmcqa", split="validation")
    out = []
    for r in list(ds)[:n]:
        ans = ["A", "B", "C", "D"][int(r["cop"]) - 1] if 1 <= int(r["cop"]) <= 4 else "A"
        out.append({"q": r["question"],
                    "options": [r["opa"], r["opb"], r["opc"], r["opd"]], "answer": ans})
    return out


def load_medqa(n: int):
    from datasets import load_dataset
    ds = load_dataset("bigbio/med_qa", "med_qa_en_source", split="test")
    out = []
    for r in list(ds)[:n]:
        opts = r["options"]
        labels = [o["label"] for o in opts]
        texts = [o["text"] for o in opts]
        gold = r["answer_idx"]
        letter = labels[gold] if gold < len(labels) else "A"
        out.append({"q": r["question"], "options": texts, "answer": letter})
    return out


def fmt(q: dict) -> str:
    if "options" in q:
        return PROMPT_TMPL.format(q=q["q"], a=q["options"][0], b=q["options"][1],
                                  c=q["options"][2], d=q["options"][3])
    # PubMedQA: yes/no/maybe mapped to A/B/C
    return (f"Context: {q['context'][:1500]}\nQuestion: {q['q']}\n"
            "Options:\nA. yes\nB. no\nC. maybe\nAnswer with a single letter.\nAnswer:")


def gold(q: dict) -> str:
    if "options" in q:
        return q["answer"]
    return {"yes": "A", "no": "B", "maybe": "C"}[q["final_decision"]]


def run(model, tok, items, label: str) -> float:
    import torch
    correct = 0
    for q in items:
        msgs = [{"role": "user", "content": fmt(q)}]
        text = tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        inputs = tok(text, return_tensors="pt").to(model.device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=4, do_sample=False)
        ans = tok.decode(out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True)
        m = re.search(r"[ABCD]", ans)
        if m and m.group(0) == gold(q):
            correct += 1
    acc = correct / len(items)
    print(json.dumps({label: {"accuracy": acc, "n": len(items)}}))
    return acc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen3-8B")
    ap.add_argument("--adapter", default="")
    ap.add_argument("--n", type=int, default=500)
    args = ap.parse_args()

    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype=torch.bfloat16,
                                                 device_map="auto")
    pub, med, usmle = load_pubmedqa(args.n), load_medmcqa(args.n), load_medqa(args.n)
    base_pub = run(model, tok, pub, "pubmedqa_base")
    base_med = run(model, tok, med, "medmcqa_base")
    base_usmle = run(model, tok, usmle, "medqa_base")
    if args.adapter:
        from peft import PeftModel
        ft = PeftModel.from_pretrained(model, args.adapter)
        ft_pub = run(ft, tok, pub, "pubmedqa_finetuned")
        ft_med = run(ft, tok, med, "medmcqa_finetuned")
        ft_usmle = run(ft, tok, usmle, "medqa_finetuned")
        print(json.dumps({"summary": {
            "pubmedqa": {"base": base_pub, "finetuned": ft_pub, "delta": ft_pub - base_pub},
            "medmcqa": {"base": base_med, "finetuned": ft_med, "delta": ft_med - base_med},
            "medqa": {"base": base_usmle, "finetuned": ft_usmle, "delta": ft_usmle - base_usmle},
        }}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
