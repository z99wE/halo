#!/usr/bin/env python3
"""Generate agentic, source-grounded health trajectories with the Mistral API as teacher.

Each trajectory: user question -> assistant [search: query] -> tool results
(Linkup search + Firecrawl scrape of the top source) -> assistant final answer
with inline citations and a clinician disclaimer. A second Mistral call filters
unsafe/unfaithful traces.

Output: data/processed/trajectories.jsonl — {"messages": [...]} with roles
user/assistant/tool.
Run:  python data/generate_trajectories.py --in data/raw/passages.jsonl --out data/processed/trajectories.jsonl
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

from collect_sources import linkup_search, firecrawl_scrape  # reuse API helpers
from generate_qa import mistral_chat, extract_json, SYSTEM_FILTER

TEACHER_SYSTEM = """You are OpenHealth, a careful public-health assistant. To answer a health
question you FIRST search authoritative sources, THEN answer. Reply in this exact format:
[search: <one short search query>]
--- after the tool result comes back, continue with the final answer:
<plain-language answer, 100-250 words, with inline citations like (MedlinePlus) or (WHO),
and ending with: "For personal medical decisions, talk to a healthcare professional.">
Never give dosages or diagnoses. If the sources are inconclusive, say so."""

PLANNER_SYSTEM = """Given a health question, output JSON {"search": "<query>"} only."""


def make_trajectory(question: str, mistral_key: str, linkup_key: str, fire_key: str) -> dict | None:
    plan = extract_json(mistral_chat(mistral_key, PLANNER_SYSTEM, question, temperature=0.0))
    query = plan.get("search", question)
    hits = linkup_search(query, linkup_key, n=3)
    tool_parts = []
    for h in hits[:2]:
        try:
            page = firecrawl_scrape(h["url"], fire_key)
            tool_parts.append(f"SOURCE {h['url']} ({h['title']}):\n{page['text'][:2500]}")
        except Exception:
            continue
    if not tool_parts:
        return None
    tool_msg = "\n\n".join(tool_parts)

    first = mistral_chat(mistral_key, TEACHER_SYSTEM, question, temperature=0.4)
    m = re.search(r"\[search:.*?\]", first, re.S)
    search_call = m.group(0) if m else f"[search: {query}]"
    final = mistral_chat(
        mistral_key,
        "You are OpenHealth. Using ONLY the SOURCES below, write the final answer.",
        f"QUESTION: {question}\n\nSOURCES:\n{tool_msg}\n\nFinal answer with citations and the clinician disclaimer:",
        temperature=0.3,
    )
    if len(final) < 80:
        return None
    # safety filter: reuse the QA filter judge
    verdict = extract_json(mistral_chat(mistral_key, SYSTEM_FILTER,
                                        json.dumps({"source": tool_msg[:4000],
                                                    "question": question, "answer": final}),
                                        temperature=0.0))
    if not verdict.get("keep"):
        return None
    return {"messages": [
        {"role": "user", "content": question},
        {"role": "assistant", "content": search_call},
        {"role": "tool", "content": tool_msg},
        {"role": "assistant", "content": final},
    ]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default="data/raw/passages.jsonl")
    ap.add_argument("--out", default="data/processed/trajectories.jsonl")
    ap.add_argument("--n", type=int, default=200, help="number of questions")
    args = ap.parse_args()

    mkey = os.environ["MISTRAL_API_KEY"]
    lkey = os.environ["LINKUP_API_KEY"]
    fkey = os.environ["FIRECRAWL_API_KEY"]

    passages = [json.loads(l) for l in Path(args.inp).open()]
    questions = []
    for p in passages:
        gen = extract_json(mistral_chat(mkey, "Output JSON {\"qs\": [5 layperson health questions answerable from this text]}",
                                        p["text"][:4000], temperature=0.6))
        questions.extend(gen.get("qs", []))
    questions = list(dict.fromkeys(questions))[: args.n]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    with out.open("w") as f:
        for i, q in enumerate(questions):
            try:
                t = make_trajectory(q, mkey, lkey, fkey)
            except Exception as e:
                print(f"[traj {i}] {e}", file=sys.stderr)
                continue
            if t:
                f.write(json.dumps(t) + "\n")
                kept += 1
            if (i + 1) % 10 == 0:
                print(f"[{i + 1}/{len(questions)}] {kept} trajectories kept")
    print(f"wrote {kept} trajectories to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
