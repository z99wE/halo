#!/usr/bin/env python3
"""Seal the wild eval set and purge its code from ALL training data.

Picks the best complete real-world snippets (from both the Linkup and
Firecrawl pools), writes eval/wild_eval_tasks.json (never trained on), then:
  1. removes the sealed snippets from the snippet pools, and
  2. removes any existing training pair whose input contains sealed code.

Run: python3 eval/seal_wild_eval.py [--n 20]
"""
import argparse
import json
import time
from pathlib import Path

EXT = {"Python": "py", "Go": "go", "JavaScript": "js", "TypeScript": "ts", "Java": "java",
       "C": "c", "C#": "cs", "Rust": "rs", "PHP": "php", "Ruby": "rb", "Swift": "swift",
       "Kotlin": "kt", "Django": "py", "nginx": "conf", "Kubernetes": "yaml", "Postgres": "sql",
       "MongoDB": "yaml", "gRPC": "go", "OAuth": "py", "SAML": "xml", "Apache": "conf",
       "Envoy": "yaml", "RabbitMQ": "conf", "Kafka": "sh", "Vault": "sh", "AWS": "py",
       "GCP": "py", "Hardware": "c", "iOS": "swift", "Mobile": "kt", "JWT": "py", "SSH": "py",
       "TLS": "conf", "JS": "js"}

POOLS = ["data/processed/real_snippets.jsonl", "data/processed/real_snippets_fc.jsonl"]
PAIR_FILES = ["data/processed/grounded_real.jsonl", "data/processed/grounded_real_fc.jsonl",
              "data/processed/grounded_real_linkup.jsonl", "data/processed/migration_pairs.jsonl",
              "data/processed/mistral_extra.jsonl", "data/processed/nvidia_bulk.jsonl",
              "data/processed/grounded_nebius.jsonl", "data/processed/grounded_nvidia.jsonl",
              "data/processed/grounded_mistral.jsonl", "data/processed/grounded_claude.jsonl",
              "data/processed/grounded_fireworks.jsonl"]


def load_pool(path):
    rows = []
    if Path(path).exists():
        for l in Path(path).open():
            try:
                rows.append(json.loads(l))
            except Exception:
                pass
    return rows


def pick(candidates, n):
    """Score: prefer complete (long), multi-line, varied languages."""
    seen_lang, picked = {}, []
    for c in sorted(candidates, key=lambda r: -len(r["code"])):
        lang = c["lang"]
        if len(c["code"]) < 200 or len(c["code"].splitlines()) < 5:
            continue
        if seen_lang.get(lang, 0) >= 4:  # cap per language for spread
            continue
        picked.append(c)
        seen_lang[lang] = seen_lang.get(lang, 0) + 1
        if len(picked) >= n:
            break
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    args = ap.parse_args()

    candidates = []
    for p in POOLS:
        for r in load_pool(p):
            r["_pool"] = p
            candidates.append(r)
    sealed = pick(candidates, args.n)
    assert len(sealed) >= args.n, f"only {len(sealed)} sealable snippets found"

    # 1) write the wild eval set (task format matches held_out_tasks.json)
    tasks = []
    for i, c in enumerate(sealed):
        ext = EXT.get(c["lang"], "txt")
        tasks.append({
            "id": f"wild-{i+1:02d}",
            "lang": c["lang"], "prim": c["prim"],
            "source_url": c["source_url"],
            "collected_via": "linkup" if "real_snippets.jsonl" in c["_pool"] else "firecrawl",
            "sealed_at": time.strftime("%Y-%m-%d"),
            "files": {f"classical_{i+1:02d}.{ext}": c["code"]},
        })
    Path("eval/wild_eval_tasks.json").write_text(json.dumps(tasks, indent=1))
    print(f"sealed {len(tasks)} wild eval tasks -> eval/wild_eval_tasks.json")

    # 2) purge sealed code from the snippet pools
    sealed_codes = {c["code"] for c in sealed}
    for p in POOLS:
        rows = load_pool(p)
        kept = [r for r in rows if r["code"] not in sealed_codes]
        if len(kept) != len(rows):
            Path(p).write_text("".join(json.dumps(r) + "\n" for r in kept))
            print(f"purged {len(rows) - len(kept)} snippets from {p}")

    # 3) purge any training pair whose input contains sealed code
    #    (normalized containment + fuzzy 30-line window probes: catches pairs
    #    from sibling snippets that share boilerplate with the sealed code)
    import re as _re
    def _norm(t):
        return _re.sub(r"\s+", " ", t).strip()
    def _windows(text, size=30):
        lines = [_norm(l) for l in text.splitlines() if l.strip()]
        return [" ".join(lines[i:i + size]) for i in range(0, max(1, len(lines) - size + 1), 10)]
    probes = set()
    for code in sealed_codes:
        probes.update(w for w in _windows(code) if len(w) > 200)
        probes.add(_norm(code))
    for p in PAIR_FILES:
        path = Path(p)
        if not path.exists():
            continue
        rows = load_pool(p)
        kept = [r for r in rows
                if not any(pr in _norm(r["messages"][0]["content"]) for pr in probes)]
        if len(kept) != len(rows):
            path.write_text("".join(json.dumps(r) + "\n" for r in kept))
            print(f"purged {len(rows) - len(kept)} training pairs from {p}")

    print("wild eval sealed and purged. Re-run the HF push before training.")


if __name__ == "__main__":
    main()
