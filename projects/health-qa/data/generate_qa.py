#!/usr/bin/env python3
"""Generate plain-language health Q&A pairs from collected source passages using the
Mistral API, then self-filter with a second Mistral call (quality + safety gate).

Output: data/processed/qa.jsonl — {"messages": [{role, content}, ...], "topic", "source_url"}.
Run:  python data/generate_qa.py --in data/raw/passages.jsonl --out data/processed/qa.jsonl
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

MISTRAL_MODEL = "mistral-large-latest"

SYSTEM_GEN = """You are a public-health editor. From the SOURCE TEXT below, write 3-5 question-answer
pairs a layperson would ask, answered in plain language (short words, no jargon, 80-200 words each).
Rules: only use facts present in the source; add a one-line "Source: <url>" at the end of each answer;
never give dosing or diagnostic instructions — end with "For personal medical decisions, talk to a
healthcare professional." Output strict JSON: {"pairs": [{"question": ..., "answer": ...}]}."""

SYSTEM_FILTER = """You judge a health Q&A pair for training data. Reply JSON only:
{"keep": true/false, "reason": "..."}. Keep only if: answer is factually consistent with the source,
plain-language, includes the source line, contains no dosing/diagnosis, and is safe and non-alarmist."""


def mistral_chat(api_key: str, system: str, user: str, temperature: float = 0.7) -> str:
    import urllib.request
    req = urllib.request.Request(
        "https://api.mistral.ai/v1/chat/completions",
        data=json.dumps({
            "model": MISTRAL_MODEL,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"]


def extract_json(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="data/raw/passages.jsonl")
    ap.add_argument("--out", default="data/processed/qa.jsonl")
    ap.add_argument("--max-passages", type=int, default=0, help="0 = all")
    args = ap.parse_args()

    key = os.environ["MISTRAL_API_KEY"]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    passages = [json.loads(l) for l in Path(args.inp).open()]
    if args.max_passages:
        passages = passages[: args.max_passages]

    kept = 0
    with out.open("w") as f:
        for i, p in enumerate(passages):
            user = f"SOURCE ({p['url']}):\n{p['text'][:8000]}"
            try:
                gen = extract_json(mistral_chat(key, SYSTEM_GEN, user))
            except Exception as e:
                print(f"[gen] passage {i}: {e}", file=sys.stderr)
                continue
            for pair in gen.get("pairs", []):
                q, a = pair.get("question", "").strip(), pair.get("answer", "").strip()
                if len(q) < 10 or len(a) < 60:
                    continue
                verdict = extract_json(mistral_chat(key, SYSTEM_FILTER,
                                                    json.dumps({"source": p["text"][:4000],
                                                                "question": q, "answer": a}),
                                                    temperature=0.0))
                if not verdict.get("keep"):
                    continue
                f.write(json.dumps({
                    "messages": [
                        {"role": "user", "content": q},
                        {"role": "assistant", "content": a},
                    ],
                    "topic": p["topic"],
                    "source_url": p["url"],
                }) + "\n")
                kept += 1
            print(f"[{i + 1}/{len(passages)}] passages done, {kept} pairs kept")
    print(f"wrote {kept} Q&A pairs to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
