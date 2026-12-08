#!/usr/bin/env python3
"""Collect authoritative public-health source passages.

Two tools, both with free competition credits:
  - Linkup (LINKUP_API_KEY)  — web search for pages on each topic.
  - Firecrawl (FIRECRAWL_API_KEY) — scrape the pages to clean markdown.

Output: data/raw/passages.jsonl  — one {"topic", "url", "title", "text"} per line.
Run:  python data/collect_sources.py --out data/raw/passages.jsonl
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

TOPICS = [
    "diabetes type 2 symptoms and prevention",
    "high blood pressure (hypertension) what to know",
    "vaccines how they work and common side effects",
    "antibiotics when they work and antibiotic resistance",
    "mental health anxiety and depression basics",
    "sleep hygiene and why sleep matters",
    "nutrition healthy eating plate basics",
    "exercise guidelines adults per week",
    "first aid burns cuts bleeding choking",
    "pregnancy prenatal care basics",
    "child fever when to see a doctor",
    "asthma triggers and inhaler use",
    "heart attack warning signs",
    "stroke FAST warning signs",
    "covid-19 and flu how they spread",
    "hand hygiene and infection prevention",
    "water sanitation and safe drinking water",
    "heat stroke and dehydration",
    "allergies common triggers and treatment",
    "dental hygiene and gum disease",
]

ALLOWED_HOSTS = (
    "medlineplus.gov", "nih.gov", "who.int", "cdc.gov", "mayoclinic.org",
    "wikipedia.org", "healthline.com", "clevelandclinic.org", "webmd.com",
)


def linkup_search(query: str, api_key: str, n: int = 5) -> list[dict]:
    import urllib.request
    req = urllib.request.Request(
        "https://api.linkup.so/v1/search",
        data=json.dumps({"q": query, "depth": "standard", "outputType": "searchResults",
                         "includeImages": False}).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    results = data.get("results", data if isinstance(data, list) else [])
    out = []
    for item in results[:n]:
        url = item.get("url") or item.get("link", "")
        if any(h in url for h in ALLOWED_HOSTS):
            out.append({"url": url, "title": item.get("name") or item.get("title", "")})
    return out


def firecrawl_scrape(url: str, api_key: str) -> dict:
    import urllib.request
    req = urllib.request.Request(
        "https://api.firecrawl.dev/v1/scrape",
        data=json.dumps({"url": url, "formats": ["markdown"],
                         "onlyMainContent": True}).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.load(r)
    md = (data.get("data") or {}).get("markdown", "")
    return {"url": url, "text": md}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/raw/passages.jsonl")
    ap.add_argument("--topics-per-page", type=int, default=5)
    args = ap.parse_args()

    linkup_key = os.environ["LINKUP_API_KEY"]
    fire_key = os.environ["FIRECRAWL_API_KEY"]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    seen = set()
    count = 0
    with out.open("w") as f:
        for topic in TOPICS:
            try:
                hits = linkup_search(topic, linkup_key, n=args.topics_per_page)
            except Exception as e:
                print(f"[linkup] {topic}: {e}", file=sys.stderr)
                continue
            for hit in hits:
                if hit["url"] in seen:
                    continue
                seen.add(hit["url"])
                try:
                    page = firecrawl_scrape(hit["url"], fire_key)
                except Exception as e:
                    print(f"[firecrawl] {hit['url']}: {e}", file=sys.stderr)
                    continue
                text = page["text"].strip()
                if len(text) < 800:  # too thin to be useful
                    continue
                f.write(json.dumps({"topic": topic, "url": hit["url"],
                                    "title": hit["title"], "text": text[:12000]}) + "\n")
                count += 1
                print(f"[{count}] {topic} <- {hit['url']} ({len(text)} chars)")
                time.sleep(1)  # be polite to the APIs
    print(f"wrote {count} passages to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
