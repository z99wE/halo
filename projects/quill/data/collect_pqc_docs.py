#!/usr/bin/env python3
"""Collect NIST PQC source material: FIPS 203/204/205, NIST migration guidance (IR 8547),
liboqs + OpenSSL PQC docs. Firecrawl scrapes, Linkup finds.
Output: data/raw/pqc_docs.jsonl  ({url, title, text})
Run: python data/collect_pqc_docs.py
"""
import json, os, sys, time, urllib.request
from pathlib import Path

QUERIES = [
    "NIST FIPS 203 ML-KEM module lattice key encapsulation standard",
    "NIST FIPS 204 ML-DSA module lattice digital signature standard",
    "NIST FIPS 205 SLH-DSA stateless hash digital signature",
    "NIST IR 8547 transition to post-quantum cryptography standards migration guidance",
    "liboqs ML-KEM-768 ML-DSA-65 API documentation example",
    "OpenSSL 3.5 post-quantum ML-KEM ML-DSA hybrid X25519MLKEM768 documentation",
    "NIST deprecated quantum-vulnerable algorithms after 2030 2035 disallow",
]
ALLOWED = ("nist.gov", "csrc.nist.gov", "github.com", "openssl.org", "openquantumsafe.org", "datatracker.ietf.org")


def linkup(q, key, n=5):
    req = urllib.request.Request("https://api.linkup.so/v1/search",
        data=json.dumps({"q": q, "depth": "standard", "outputType": "searchResults"}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.load(r)
    res = data.get("results", data if isinstance(data, list) else [])
    return [{"url": i.get("url", ""), "title": i.get("name", "")} for i in res[:n]
            if any(h in i.get("url", "") for h in ALLOWED)]


def firecrawl(url, key):
    req = urllib.request.Request("https://api.firecrawl.dev/v1/scrape",
        data=json.dumps({"url": url, "formats": ["markdown"], "onlyMainContent": True}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return (json.load(r).get("data") or {}).get("markdown", "")


def main():
    lk, fc = os.environ["LINKUP_API_KEY"], os.environ["FIRECRAWL_API_KEY"]
    out = Path("data/raw/pqc_docs.jsonl"); out.parent.mkdir(parents=True, exist_ok=True)
    seen, n = set(), 0
    with out.open("w") as f:
        for q in QUERIES:
            for hit in linkup(q, lk):
                if hit["url"] in seen: continue
                seen.add(hit["url"])
                try: text = firecrawl(hit["url"], fc)
                except Exception as e: print(f"[fc] {hit['url']}: {e}", file=sys.stderr); continue
                if len(text) < 500: continue
                f.write(json.dumps({"url": hit["url"], "title": hit["title"], "text": text[:12000]}) + "\n")
                n += 1; print(f"[{n}] {hit['url']}")
                time.sleep(1)
    print(f"wrote {n} docs")


if __name__ == "__main__": main()
