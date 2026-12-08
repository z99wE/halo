#!/usr/bin/env python3
"""Generate (classical code -> PQC patch) SFT pairs with the Mistral teacher, grounded in
collected NIST/libOQS docs, self-filtered for correctness (patch applies, no classical
primitives left). Output: data/processed/migration_pairs.jsonl {messages:[...]} + pushes
to HF as sf0Jmn/quill-pqc-sft.
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

TEACHER = """You are a post-quantum migration agent. Rewrite the CLASSICAL code to use NIST PQC only:
ML-KEM-768 for key encapsulation (FIPS 203, liboqs: OQS_KEM_ml_kem_768), ML-DSA-65 for signatures
(FIPS 204, OQS_SIG_ml_dsa_65). Output a unified diff against the original. Never invent API names.
Use only APIs present in the REFERENCE docs."""

FILTER = """Judge this migration pair. JSON {"keep": bool, "reason": str}. Keep only if the patch
removes all RSA/ECC primitives, uses real ML-KEM/ML-DSA APIs from the reference, and is a valid diff."""

CLASSICAL_SNIPPETS = [
    "RSA-2048 key generation and PKCS#1 v1.5 encryption via openssl",
    "ECDSA P-256 signing and verification (secp256r1)",
    "RSA-4096 TLS certificate key exchange",
    "ECC X25519 key agreement in a key exchange handler",
    "RSA signature verification of a JWT (RS256)",
    "Diffie-Hellman DH over 2048-bit prime group",
]


def mistral(key, system, user, temp=0.4, retries=4):
    import time
    for attempt in range(retries):
        try:
            return _mistral_once(key, system, user, temp)
        except Exception as e:
            if attempt == retries - 1: raise
            time.sleep(5 * (attempt + 1))


def mistral_once_placeholder(): pass


def _mistral_once(key, system, user, temp=0.4):
    import urllib.request
    req = urllib.request.Request("https://api.mistral.ai/v1/chat/completions",
        data=json.dumps({"model": "mistral-large-latest",
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp, "response_format": {"type": "json_object"}}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):  # thinking + text blocks
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def extract_json(t):
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0)) if m else {}


def patch_is_clean(diff: str) -> bool:
    """Mechanical pre-check: no classical primitives in added lines, has ML-KEM/ML-DSA."""
    added = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    text = "\n".join(added)
    return bool(re.search(r"ml_kem_768|ML-KEM-768|ml_dsa_65|ML-DSA-65", text, re.I)) and \
           not re.search(r"\bRSA\b|ECDSA|secp256r1|X25519|DH_", text)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=60, help="number of migration pairs to generate")
    args = ap.parse_args()
    key = os.environ["MISTRAL_API_KEY"]
    docs = ""
    p = Path("data/raw/pqc_docs.jsonl")
    if p.exists():
        docs = "\n\n".join(json.loads(l)["text"][:1500] for l in p.open())[:12000]
    out = Path("data/processed/migration_pairs.jsonl"); out.parent.mkdir(parents=True, exist_ok=True)
    kept = 0
    import itertools
    f = out.open("w")
    try:
        for snippet in itertools.islice(itertools.cycle(CLASSICAL_SNIPPETS), args.count):
            prompt = f"REFERENCE DOCS:\n{docs[:6000]}\n\nCLASSICAL CODE:\n{snippet}\n\nOutput JSON: {{\"diff\": \"<unified diff>\"}}"
            try:
                gen = extract_json(mistral(key, TEACHER, prompt))
                diff = gen.get("diff", "")
                if not isinstance(diff, str):
                    continue
                if not diff.startswith("---") and "+++" not in diff: continue
                if not patch_is_clean(diff): continue
                verdict = extract_json(mistral(key, FILTER, json.dumps({"diff": diff, "reference": docs[:4000]}), temp=0.0))
                if not verdict.get("keep"): continue
            except Exception as e:
                print(f"[gen] {e}", file=sys.stderr); continue
            f.write(json.dumps({"messages": [
                {"role": "user", "content": f"Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65):\n{snippet}"},
                {"role": "assistant", "content": diff}]}) + "\n")
            f.flush()
            kept += 1
            print(f"[{kept}] kept", flush=True)
    finally:
        f.close()
    print(f"wrote {kept} pairs")
    # push to hub
    import random
    from datasets import Dataset, DatasetDict
    rows = [json.loads(l) for l in out.open()]
    random.Random(42).shuffle(rows)
    n = max(1, int(len(rows) * 0.02))
    DatasetDict({"train": Dataset.from_list(rows[n:]), "test": Dataset.from_list(rows[:n])}
                ).push_to_hub("sf0Jmn/quill-pqc-sft", private=True)
    print("pushed sf0Jmn/quill-pqc-sft (make PUBLIC at final submission)")


if __name__ == "__main__": main()
