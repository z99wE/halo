#!/usr/bin/env python3
"""Purge eval-overlapping pairs from all training files (run before every push).

Uses the same probe logic as eval/contamination_audit.py: exact normalized
containment plus fuzzy 30-line window probes from the sealed wild eval tasks.
Idempotent; called automatically by push_dataset.py.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))


def norm(t):
    return re.sub(r"\s+", " ", t).strip()


def windows(text, size=30):
    lines = [norm(l) for l in text.splitlines() if l.strip()]
    return [" ".join(lines[i:i + size]) for i in range(0, max(1, len(lines) - size + 1), 10)]


def probes_from_eval():
    probes = set()
    p = Path("eval/wild_eval_tasks.json")
    if not p.exists():
        return probes
    for t in json.loads(p.read_text()):
        for code in t["files"].values():
            probes.update(w for w in windows(code) if len(w) > 200)
            probes.add(norm(code))
    return probes


def main():
    probes = probes_from_eval()
    if not probes:
        print("[purge] no wild eval set; nothing to do")
        return
    total = 0
    for pf in sorted(Path("data/processed").glob("grounded*.jsonl")):
        if pf.name.endswith("_repairs.jsonl"):
            continue
        rows = []
        for l in pf.open():
            try:
                rows.append(json.loads(l))
            except Exception:
                pass
        kept = [r for r in rows
                if not any(pr in norm(r["messages"][0]["content"]) for pr in probes)]
        if len(kept) != len(rows):
            pf.write_text("".join(json.dumps(r) + "\n" for r in kept))
            print(f"[purge] {pf.name}: removed {len(rows) - len(kept)} eval-overlapping pairs")
            total += len(rows) - len(kept)
    print(f"[purge] removed {total} pairs total")


if __name__ == "__main__":
    main()
