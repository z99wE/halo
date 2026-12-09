#!/usr/bin/env python3
"""Generate (classical code -> PQC patch) SFT pairs with the Mistral teacher, grounded in
collected NIST docs, mechanically pre-filtered, LLM-judged, parallel (8 workers).
Output: data/processed/migration_pairs.jsonl, then pushed to HF as sf0Jmn/pqcly-sft.
Run: python data/generate_migration_pairs.py --count 600
"""
import json, os, re, sys, itertools, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TEACHER = """You are a post-quantum migration agent. Rewrite the CLASSICAL code to use NIST PQC only:
ML-KEM-768 for key encapsulation (FIPS 203, liboqs: OQS_KEM_ml_kem_768), ML-DSA-65 for signatures
(FIPS 204, OQS_SIG_ml_dsa_65), X25519MLKEM768 hybrid for TLS key exchange (RFC 9370).
Output a unified diff against the original. Never invent API names. Use only APIs in the REFERENCE docs."""

FILTER = """Judge this migration pair. JSON {"keep": bool, "reason": str}. Keep only if the patch
removes all RSA/ECC primitives, uses real ML-KEM/ML-DSA/hybrid APIs from the reference, keeps
KEM/SIG roles correct, and is a valid minimal diff."""

CLASSICAL_SNIPPETS = [
    "Python: RSA-2048 keygen + PKCS#1 v1.5 encrypt (cryptography lib)",
    "Python: ECDSA P-256 sign/verify (cryptography lib)",
    "Python: JWT RS256 verification (pyjwt)",
    "Go: crypto/ecdh X25519 key agreement",
    "Go: crypto/rsa 4096 GenerateKey + PKCS1v15Encrypt",
    "JS: node:crypto RSA-OAEP encrypt/decrypt",
    "JS: jose RS256 JWT sign/verify",
    "Rust: rsa crate 2048-bit keygen + pkcs1v15 encrypt",
    "Java: RSA/ECB/PKCS1Padding Cipher, java.security",
    "C: OpenSSL RSA_public_encrypt / EVP_PKEY_sign with EVP_sha256",
    "TLS server config: ssl_ciphers with ECDHE-RSA-AES128-GCM, rsa 2048 cert",
    "SSH: ssh-rsa host key verification",
    "Python: Diffie-Hellman 2048-bit MODP group exchange",
    "Go: ecdsa P-384 signature in x509 certificate verify",
    "K8s TLS secret: tls.key is RSA 2048",
    "Python: itsdangerous signer with RSA",
]


NEBIUS_BASE = "https://api.studio.nebius.com/v1/chat/completions"
NEBIUS_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def _nebius_once(key, system, user, temp=0.4):
    import urllib.request
    req = urllib.request.Request(NEBIUS_BASE,
        data=json.dumps({"model": NEBIUS_MODEL,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def _mistral_once(key, system, user, temp=0.4):
    import urllib.request
    req = urllib.request.Request("https://api.mistral.ai/v1/chat/completions",
        data=json.dumps({"model": "mistral-large-latest",
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp, "response_format": {"type": "json_object"}}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):  # thinking + text blocks
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def mistral(key, system, user, temp=0.4, retries=4):
    import time
    for attempt in range(retries):
        try:
            return _mistral_once(key, system, user, temp)
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def extract_json(t):
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0)) if m else {}


def patch_is_clean(diff: str) -> bool:
    added = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    return bool(re.search(r"ml_kem_768|ML-KEM-768|ml_dsa_65|ML-DSA-65|X25519MLKEM768", added, re.I)) and \
           not re.search(r"\bRSA\b|ECDSA|secp256r1|X25519(?!MLKEM768)|DH_", added)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=600)
    ap.add_argument("--append", action="store_true", help="append to the dataset instead of overwriting")
    ap.add_argument("--out", default="data/processed/migration_pairs.jsonl")
    ap.add_argument("--teacher", choices=["mistral", "nebius"], default="nebius",
                    help="generation teacher; judge is always Mistral")
    args = ap.parse_args()
    key = os.environ["MISTRAL_API_KEY"]
    nkey = os.environ.get("NEBIUS_API_KEY", "")
    gen_fn = (lambda sys_, usr_, t: mistral(key, sys_, usr_, t)) if args.teacher == "mistral" \
        else (lambda sys_, usr_, t: mistral(nkey, sys_, usr_, t))  # mistral() is just retry-wrapped call; swap endpoint below
    if args.teacher == "nebius":
        import time as _t
        def gen_fn(sys_, usr_, temp=0.4):
            for attempt in range(4):
                try:
                    return _nebius_once(nkey, sys_, usr_, temp)
                except Exception:
                    if attempt == 3: raise
                    _t.sleep(5 * (attempt + 1))

    docs = ""
    p = Path("data/raw/pqc_docs.jsonl")
    if p.exists():
        docs = "\n\n".join(json.loads(l)["text"][:1500] for l in p.open())[:12000]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    kept = 0
    f = out.open("a" if args.append else "w")

    def work(snippet):
        prompt = f"REFERENCE DOCS:\n{docs[:6000]}\n\nCLASSICAL CODE:\n{snippet}\n\nOutput JSON: {{\"diff\": \"<unified diff>\"}}"
        try:
            gen = extract_json(gen_fn(TEACHER, prompt))
            diff = gen.get("diff", "")
            if not isinstance(diff, str): return None
            if not diff.startswith("---") and "+++" not in diff: return None
            if not patch_is_clean(diff): return None
            verdict = extract_json(mistral(key, FILTER, json.dumps({"diff": diff, "reference": docs[:4000]}), temp=0.0))
            if not verdict.get("keep"): return None
            return {"messages": [
                {"role": "user", "content": f"Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768):\n{snippet}"},
                {"role": "assistant", "content": diff}]}
        except Exception as e:
            print(f"[gen] {e}", file=sys.stderr, flush=True)
            return None

    try:
        snippets = list(itertools.islice(itertools.cycle(CLASSICAL_SNIPPETS), args.count))
        with ThreadPoolExecutor(max_workers=8) as ex:
            for row in ex.map(work, snippets):
                if row is None:
                    continue
                with lock:
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    kept += 1
                    print(f"[{kept}] kept", flush=True)
    finally:
        f.close()
    print(f"wrote {kept} pairs")

    import random
    from datasets import Dataset, DatasetDict
    rows = [json.loads(l) for l in out.open() if l.strip()]
    if str(out) != "data/processed/migration_pairs.jsonl":
        # side file (parallel run): merge with the primary dataset before pushing
        primary = Path("data/processed/migration_pairs.jsonl")
        if primary.exists():
            rows += [json.loads(l) for l in primary.open() if l.strip()]
    random.Random(42).shuffle(rows)
    n = max(1, int(len(rows) * 0.02))
    DatasetDict({"train": Dataset.from_list(rows[n:]), "test": Dataset.from_list(rows[:n])}
                ).push_to_hub("sf0Jmn/pqcly-sft", private=True)
    print("pushed sf0Jmn/pqcly-sft (make PUBLIC at final submission)")


if __name__ == "__main__":
    main()
