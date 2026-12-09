#!/usr/bin/env python3
"""Convert banked repair traces into multi-turn self-correction SFT pairs.

Reads every *_repairs.jsonl, matches failure entries to the success entry of
the same task, and emits chat pairs shaped:

  user:      Migrate this to NIST PQC ... File: <fname> <classical>
  assistant: <failed patch>
  user:      The mechanical grader rejected the migration: <feedback>.
             Produce a corrected full file with no classical crypto.
  assistant: <fixed patch>

This teaches the model the correction loop itself (RLSVR philosophy, SFT form).
Only repaired tasks (failure -> fix) become multi-turn pairs; the final fixed
file is mechanically re-verified before a pair is emitted.

Output: data/processed/grounded_repair_sft.jsonl
Run:   python3 data/build_repair_sft.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import verify_patch as vp

TRACE_FILES = sorted(Path("data/processed").glob("grounded*_repairs.jsonl"))
OUT = Path("data/processed/grounded_repair_sft.jsonl")


def synth_diff(fname, classical, patched):
    import difflib
    return "\n".join(difflib.unified_diff(
        classical.splitlines(), patched.splitlines(),
        fromfile=f"a/{fname}", tofile=f"b/{fname}", lineterm="")) + "\n"


def main():
    pairs, n_traces = 0, 0
    seen = set()  # idempotency: (task, last-failure hash) must be unique
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as out_f:  # rebuild from traces each run (append would duplicate)
        for tf in TRACE_FILES:
            tasks = {}  # task -> {"failures": [...], "success": {...}}
            for l in tf.open():
                try:
                    d = json.loads(l)
                except Exception:
                    continue
                n_traces += 1
                if d.get("repaired") and d.get("classical"):
                    tasks.setdefault(d["task"], {})["success"] = d
                elif d.get("failed_patch") and d.get("feedback"):
                    tasks.setdefault(d["task"], {}).setdefault("failures", []).append(d)
            for task, t in tasks.items():
                succ = t.get("success")
                fails = t.get("failures") or []
                if not succ or not fails:
                    continue
                last_fail = fails[-1]
                key = hash((task, last_fail["failed_patch"]))
                if key in seen:
                    continue
                seen.add(key)
                classical, fname = succ["classical"], succ.get("fname", "app.py")
                fixed = succ["patch"]
                # re-verify the final file mechanically before teaching it
                g = vp.grade({"id": task, "files": {fname: classical}},
                             synth_diff(fname, classical, fixed))
                if not (g.get("pass") and g.get("has_pqc") and g.get("no_classical")):
                    continue
                user1 = ("Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).\n"
                         f"File: {fname}\n\n{classical}")
                user2 = ("The mechanical grader rejected the migration: "
                         f"{last_fail['feedback']}\n"
                         "Produce a corrected full migrated file with no classical crypto anywhere.")
                out_f.write(json.dumps({"messages": [
                    {"role": "user", "content": user1},
                    {"role": "assistant", "content": last_fail["failed_patch"]},
                    {"role": "user", "content": user2},
                    {"role": "assistant", "content": fixed}]}) + "\n")
                pairs += 1
            print(f"{tf.name}: {len(tasks)} traced tasks -> {pairs} multi-turn pairs total", flush=True)
    print(f"wrote {pairs} repair-trace SFT pairs from {n_traces} trace records -> {OUT}")


if __name__ == "__main__":
    main()
