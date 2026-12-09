#!/usr/bin/env python3
"""Aggressive real-code harvest loop: Linkup discovers URLs, Firecrawl scrapes deep.

For each query (Stack Overflow / GitHub / tutorial targets across languages and
primitives), Linkup returns candidate URLs; Firecrawl scrapes each page and we
extract fenced classical-crypto code blocks, filter, dedupe, and append to the
Firecrawl real-snippet pool. State file allows resume; safe to re-run.

Output: data/processed/real_snippets_fc.jsonl (same pool, provenance retained)
Run:   python3 data/harvest_loop.py [--max-pages 400]
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import verify_patch as vp

LINKUP = "https://api.linkup.so/v1/search"
FC = "https://api.firecrawl.dev/v1/scrape"
STATE = Path("data/processed/.harvest_state.json")
FENCE = re.compile(r"```[a-zA-Z0-9+#]*\n(.*?)```", re.S)

QUERIES = [
    "site:stackoverflow.com python RSA encrypt cryptography", "site:stackoverflow.com python ECDSA sign verify",
    "site:stackoverflow.com java RSA Cipher example", "site:stackoverflow.com java ECDSA signature example",
    "site:stackoverflow.com c# RSA sign verify example", "site:stackoverflow.com go crypto rsa example",
    "site:stackoverflow.com go ecdsa sign example", "site:stackoverflow.com node.js crypto sign rsa",
    "site:stackoverflow.com php openssl sign example", "site:stackoverflow.com ruby openssl rsa sign",
    "site:stackoverflow.com swift RSA encryption SecKey", "site:stackoverflow.com rust rsa encrypt example",
    "site:stackoverflow.com openssl RSA encrypt C example", "site:stackoverflow.com diffie hellman key exchange code",
    "site:stackoverflow.com jwt RS256 sign verify code", "site:stackoverflow.com x509 certificate RSA verify",
    "github python RSA encryption example", "github go RSA encrypt example", "github java RSA signature example",
    "github nodejs RSA sign verify example", "github rust RSA encrypt demo", "github python ecdsa sign example",
    "github c openssl rsa example", "github c# RSA encryption sample", "github kubernetes tls cert example",
    "RSA encryption tutorial with full code", "ECDSA signing tutorial complete example",
    "diffie hellman key exchange implementation example", "RSA digital signature implementation tutorial",
    "X25519 key agreement code example", "RSA OAEP encryption example code",
    "RSA key generation and encryption sample project", "JWT RS256 implementation from scratch",
    "mTLS client certificate verification code example", "ssh RSA host key verification code",
    "python RS256 jwt sign example", "spring boot RSA encryption example code",
    "django encrypted field RSA example", "express jwt RS256 middleware example",
    "rails openssl rsa sign example", "android RSA encrypt example", "ios RSA encryption swift example",
    "postgres rsa encrypt example", "golang tls rsa certificate example",
    "python cryptography rsa oaep complete example", "bouncycastle RSA encrypt example java",
    "pycryptodome RSA example code", "openssl EVP RSA encrypt example code",
    "RS256 vs ES256 jwt sign example", "RSA file encryption example python",
    "RSA public key encrypt javascript example",
]
QUERIES += [
    # academic sources: arXiv + IACR ePrint papers carry real implementation listings
    "site:arxiv.org RSA implementation code",
    "site:arxiv.org ECDSA signature implementation",
    "site:arxiv.org diffie hellman key exchange implementation code",
    "site:arxiv.org RSA OAEP implementation listing",
    "site:arxiv.org X25519 implementation code",
    "site:eprint.iacr.org RSA implementation code",
    "site:eprint.iacr.org ECDSA implementation",
    "site:eprint.iacr.org RSA OAEP side channel implementation",
    "arxiv paper RSA encryption python implementation appendix",
    "arxiv paper ECDSA C implementation code listing",
    "arxiv lattice RSA comparison implementation code",
    "arxiv JWT RSA implementation evaluation code",
    "eprint.iacr.org post quantum migration implementation listing",
    "arxiv ML-KEM Kyber implementation benchmark code",
    "arxiv ML-DSA Dilithium implementation code listing",
    "arxiv hybrid X25519 Kyber implementation code",
]


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"scraped": [], "queries_done": []}


def save_state(st):
    STATE.write_text(json.dumps(st))


def linkup_search(key, q, depth="deep", retries=4):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                LINKUP, data=json.dumps({"q": q, "outputType": "searchResults", "depth": depth}).encode(),
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r).get("results", [])
        except Exception as e:
            if attempt == retries - 1:
                print(f"[linkup] {q[:40]}: {e}", file=sys.stderr, flush=True)
                return []
            time.sleep(5 * (attempt + 1))


def fc_scrape(key, url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                FC, data=json.dumps({"url": url, "formats": ["markdown"]}).encode(),
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r).get("data", {}).get("markdown", "") or ""
        except Exception:
            if attempt == retries - 1:
                return ""
            time.sleep(4)


def plausible(code):
    if not (120 <= len(code) <= 5000) or len(code.splitlines()) < 3:
        return False
    if not vp.CLASSICAL.search(code):
        return False
    hints = ["import", "from ", "func ", "def ", "void ", "public ", "fn ", "var ", "Cipher", "Signature", "Key", "="]
    return sum(1 for h in hints if h in code) >= 2


def guess_lang(url, text):
    u = url.lower()
    if "stackoverflow.com" in u:
        tags = re.findall(r"\b(python|java|c#|\.net|go|golang|node\.?js|javascript|php|ruby|swift|rust|c\+\+|c)\b", text[:3000], re.I)
        if tags:
            return tags[0].title()
    if "python" in u: return "Python"
    if "golang" in u or "/go/" in u: return "Go"
    if "java" in u: return "Java"
    if "csharp" in u or "c#" in u: return "C#"
    if "rust" in u: return "Rust"
    if "php" in u: return "PHP"
    if "ruby" in u: return "Ruby"
    if "swift" in u or "ios" in u: return "Swift"
    if "js" in u or "node" in u: return "JavaScript"
    if "openssl" in u: return "C"
    return "Unknown"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-pages", type=int, default=400)
    args = ap.parse_args()
    lkey = os.environ["LINKUP_API_KEY"]
    fkey = os.environ["FIRECRAWL_API_KEY"]

    pool = Path("data/processed/real_snippets_fc.jsonl")
    seen_code = set()
    for l in pool.open():
        try:
            seen_code.add(hash(json.loads(l)["code"]))
        except Exception:
            pass

    st = load_state()
    scraped = set(st["scraped"])
    pages = 0
    new_snippets = 0

    with pool.open("a") as f:
        for qi, q in enumerate(QUERIES):
            if q in st["queries_done"]:
                continue
            results = linkup_search(lkey, q)
            for res in results:
                url = res.get("url", "")
                if not url or url in scraped:
                    continue
                if pages >= args.max_pages:
                    break
                scraped.add(url)
                st["scraped"].append(url)
                pages += 1
                md = fc_scrape(fkey, url)
                if len(md) < 300:
                    continue
                lang = guess_lang(url, md)
                got = 0
                for m in FENCE.finditer(md):
                    code = m.group(1).strip()
                    if not plausible(code):
                        continue
                    h = hash(code)
                    if h in seen_code:
                        continue
                    seen_code.add(h)
                    f.write(json.dumps({"lang": lang, "prim": q[:40], "source_url": url, "code": code}) + "\n")
                    f.flush()
                    new_snippets += 1
                    got += 1
                print(f"[{qi + 1}/{len(QUERIES)}] {url[:60]} -> {got} snippets", flush=True)
                if pages % 25 == 0:
                    save_state(st)
            st["queries_done"].append(q)
            save_state(st)
            if pages >= args.max_pages:
                break
    save_state(st)
    print(f"done: {pages} pages scraped, {new_snippets} new snippets -> {pool}")


if __name__ == "__main__":
    main()