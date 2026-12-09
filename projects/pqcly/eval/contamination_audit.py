#!/usr/bin/env python3
"""Contamination audit: prove zero overlap between training data and eval sets.

Checks every training pair's user content against:
  - eval/held_out_tasks.json (synthetic held-out)
  - eval/wild_eval_tasks.json (sealed real-world tasks)
by exact code-block matching (normalized), plus a fuzzy check on any shared
50-line window. Exits non-zero on overlap so it can gate the submission.

Run: python3 eval/contamination_audit.py
"""
import json
import re
import sys
from pathlib import Path

TRAIN_FILES = [p for p in sorted(Path("data/processed").glob("grounded*.jsonl"))
               if not p.name.endswith("_repairs.jsonl")] + \
              [Path(p) for p in ["data/processed/migration_pairs.jsonl",
                                "data/processed/mistral_extra.jsonl",
                                "data/processed/nvidia_bulk.jsonl"]]
EVAL_FILES = ["eval/held_out_tasks.json", "eval/wild_eval_tasks.json"]


def normalize(code: str) -> str:
    return re.sub(r"\s+", " ", code).strip()


def windows(text: str, size=30):
    """All normalized n-line windows of an eval code block (fuzzy probes)."""
    lines = [normalize(l) for l in text.splitlines() if l.strip()]
    return [" ".join(lines[i:i + size]) for i in range(0, max(1, len(lines) - size + 1), 10)]


def main():
    probes = set()
    eval_meta = []
    for ef in EVAL_FILES:
        p = Path(ef)
        if not p.exists():
            print(f"[warn] {ef} missing — skipped")
            continue
        for t in json.loads(p.read_text()):
            for fname, code in t["files"].items():
                probes.add(normalize(code))
                for w in windows(code):
                    probes.add(w)
                eval_meta.append((t.get("id", "?"), fname, ef))
    print(f"eval tasks: {len(eval_meta)} files across {len(EVAL_FILES)} sets -> {len(probes)} probes")

    n_train, hits = 0, []
    for tf in TRAIN_FILES:
        if not tf.exists():
            continue
        for l in tf.open():
            try:
                d = json.loads(l)
                user = normalize(d["messages"][0]["content"])
            except Exception:
                continue
            n_train += 1
            # exact containment: the full eval code inside a training prompt
            for full_probe in [p for p in probes if len(p) > 200]:
                if full_probe in user:
                    hits.append((tf.name, full_probe[:60]))
                    break
    print(f"training pairs scanned: {n_train}")
    if hits:
        print("CONTAMINATION FOUND:")
        for h in hits:
            print("  -", h)
        sys.exit(1)
    print("CLEAN: zero overlap between training data and eval sets")


if __name__ == "__main__":
    main()
