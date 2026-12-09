#!/usr/bin/env python3
"""Merge all processed pair files (full-pair hash dedupe) and push to
HuggingFace as sf0Jmn/pqcly-sft (train/test split). Safe to run anytime;
bulk generation runs do the same push when they finish.

Run: python3 data/push_dataset.py
"""
import json, random
from pathlib import Path
from datasets import Dataset, DatasetDict

REPO = "sf0Jmn/pqcly-sft"


def main():
    # integrity gate: purge eval overlaps first, then let the audit speak
    import subprocess, sys as _sys
    subprocess.run([_sys.executable, "data/purge_eval_overlap.py"], check=False)
    subprocess.run([_sys.executable, "eval/contamination_audit.py"], check=True)
    rows, seen = [], set()
    for jf in sorted(Path("data/processed").glob("*.jsonl")):
        for line in jf.open():
            try:
                d = json.loads(line)
                h = hash(json.dumps(d["messages"], sort_keys=True))
                if h in seen:
                    continue
                seen.add(h)
                rows.append(d)
            except Exception:
                pass
    print(f"merged unique pairs: {len(rows)}")
    random.Random(42).shuffle(rows)
    n = max(8, int(len(rows) * 0.02))
    DatasetDict({"train": Dataset.from_list(rows[n:]),
                 "test": Dataset.from_list(rows[:n])}).push_to_hub(REPO, private=True)
    print(f"pushed {REPO}: train {len(rows) - n} / test {n}")


if __name__ == "__main__":
    main()
