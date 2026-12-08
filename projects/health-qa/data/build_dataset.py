#!/usr/bin/env python3
"""Build and push the HuggingFace SFT dataset from generated Q&A pairs.

Splits train/eval, shuffles with a fixed seed, pushes to the hub as
<namespace>/openhealth-qa-sft (conversation_field: messages — what the Halo configs use).
Run:  python data/build_dataset.py --in data/processed/qa.jsonl
"""
import argparse
import json
import random
from pathlib import Path

HF_REPO = "z99wE/openhealth-qa-sft"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="data/processed/qa.jsonl")
    ap.add_argument("--repo", default=HF_REPO)
    ap.add_argument("--eval-frac", type=float, default=0.02)
    args = ap.parse_args()

    rows = [json.loads(l) for l in Path(args.inp).open()]
    # de-duplicate on the question text
    seen, unique = set(), []
    for r in rows:
        q = r["messages"][0]["content"].lower()
        if q not in seen:
            seen.add(q)
            unique.append({"messages": r["messages"]})
    random.Random(42).shuffle(unique)

    n_eval = max(1, int(len(unique) * args.eval_frac))
    ds = {"train": unique[n_eval:], "test": unique[:n_eval]}

    from datasets import Dataset, DatasetDict
    dsd = DatasetDict({k: Dataset.from_list(v) for k, v in ds.items()})
    dsd.push_to_hub(args.repo, private=True)
    print(f"pushed {len(unique)} rows ({len(ds['train'])} train / {len(ds['test'])} test) to {args.repo}")

    # agentic trajectories (user -> [search] -> tool -> cited answer) for SFT + GRPO prompts
    traj_path = Path("data/processed/trajectories.jsonl")
    if traj_path.exists():
        trajs = [json.loads(l) for l in traj_path.open()]
        random.Random(42).shuffle(trajs)
        n_eval = max(1, int(len(trajs) * args.eval_frac))
        td = DatasetDict({
            "train": Dataset.from_list(trajs[n_eval:]),
            "test": Dataset.from_list(trajs[:n_eval]),
        })
        td.push_to_hub("z99wE/openhealth-agent-trajectories", private=True)
        print(f"pushed {len(trajs)} trajectories to z99wE/openhealth-agent-trajectories")
    print("make them PUBLIC before the final submission cutoff")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
