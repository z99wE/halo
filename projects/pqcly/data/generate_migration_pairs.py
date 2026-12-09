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


NVIDIA_BASE = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
NVIDIA_JUDGE = "z-ai/glm-5.3-flash"
LANGS = ["Python (cryptography lib)", "Python (pyca/pycryptodome)", "Go (crypto/* stdlib)", "JavaScript (node:crypto)", "TypeScript (jose)", "Rust (rsa crate)", "Java (JCA)", "C (OpenSSL EVP)", "C# (BouncyCastle)", "PHP (openssl ext)", "Ruby (openssl gem)", "Swift (CryptoKit)"]
PRIMS = ["RSA-2048 keygen + PKCS#1 v1.5 encrypt", "RSA-4096 OAEP encrypt/decrypt", "ECDSA P-256 sign/verify", "ECDSA P-384 sign/verify", "JWT RS256 sign or verify", "X25519 key agreement", "ECDH P-256 key exchange", "Diffie-Hellman 2048 MODP", "RSA TLS certificate + handshake", "ssh-rsa host key verification", "RSA-signed webhook verification", "RSA key wrap for file encryption"]
CTX = ["in a web backend auth flow", "in a CLI tool", "in an embedded/IoT device", "in a mobile app", "in a banking microservice", "in a healthcare records API", "in a CI/CD signing step", "in a K8s TLS secret", "in an email gateway", "in a payment processor", "in an IoT OTA update path", "in a VPN tunnel setup"]
def snippet_pool(n, seed=7):
    import random, itertools
    r = random.Random(seed)
    pool, seen = [], set()
    combos = list(itertools.product(LANGS, PRIMS, CTX))
    r.shuffle(combos)
    while len(pool) < min(n, len(combos) * 3):
        for (l, p_, c) in combos:
            key = (l, p_, c)
            if key in seen: continue
            seen.add(key)
            pool.append(f"{l}: {p_}, {c}")
            if len(pool) >= min(n, len(combos) * 3): break
        break
    # add randomized variants for scale beyond the cross-product
    while len(pool) < n:
        l, p_, c = combos[r.randrange(len(combos))]
        extra = r.choice(["session keys", "key rotation", "backup encryption", "audit log signing", "API token signing", "secure channel handshake", "device pairing", "envelope encryption"])
        pool.append(f"{l}: {p_} for {extra}, {c}")
    return pool


NEBIUS_BASE = "https://api.studio.nebius.com/v1/chat/completions"
NEBIUS_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def _nvidia_once(key, system, user, temp=0.4, model=NVIDIA_MODEL):
    import urllib.request
    req = urllib.request.Request(NVIDIA_BASE,
        data=json.dumps({"model": model,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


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
    ap.add_argument("--teacher", choices=["mistral", "nebius", "nvidia"], default="nvidia")
    ap.add_argument("--judge", choices=["mistral", "nebius", "nvidia"], default="nvidia",
                    help="judge teacher for bulk runs; mistral reserved for spot-checks")
    ap.add_argument("--workers", type=int, default=16)
    args = ap.parse_args()
    key = os.environ["MISTRAL_API_KEY"]
    nkey = os.environ.get("NEBIUS_API_KEY", "")
    vkey = os.environ.get("NVIDIA_API_KEY", "")
    import time as _t
    def _retry(fn, *a, **kw):
        for attempt in range(5):
            try:
                return fn(*a, **kw)
            except Exception:
                if attempt == 4: raise
                _t.sleep(6 * (attempt + 1))
    if args.teacher == "mistral":
        gen_fn = lambda sys_, usr_: _retry(mistral, key, sys_, usr_, 0.4)
    elif args.teacher == "nebius":
        gen_fn = lambda sys_, usr_: _retry(_nebius_once, nkey, sys_, usr_, 0.4)
    else:
        gen_fn = lambda sys_, usr_: _retry(_nvidia_once, vkey, sys_, usr_, 0.4)
    if args.judge == "mistral":
        judge_fn = lambda sys_, usr_: _retry(mistral, key, sys_, usr_, 0.0)
    elif args.judge == "nebius":
        judge_fn = lambda sys_, usr_: _retry(_nebius_once, nkey, sys_, usr_, 0.0)
    else:
        judge_fn = lambda sys_, usr_: _retry(_nvidia_once, vkey, sys_, usr_, 0.0, NVIDIA_JUDGE)

    docs = ""
    p = Path("data/raw/pqc_docs.jsonl")
    if p.exists():
        docs = "\n\n".join(json.loads(l)["text"][:1500] for l in p.open())[:12000]

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    kept = 0
    f = out.open("a" if args.append else "w")
    seen_users = set()
    if args.append and out.exists():
        for l in out.open():
            try:
                seen_users.add(hash(json.loads(l)["messages"][0]["content"]))
            except Exception:
                pass

    def work(snippet):
        prompt = f"REFERENCE DOCS:\n{docs[:6000]}\n\nCLASSICAL CODE:\n{snippet}\n\nOutput JSON: {{\"diff\": \"<unified diff>\"}}"
        try:
            gen = extract_json(gen_fn(TEACHER, prompt))
            diff = gen.get("diff", "")
            if not isinstance(diff, str): return None
            if not diff.startswith("---") and "+++" not in diff: return None
            if not patch_is_clean(diff): return None
            verdict = extract_json(judge_fn(FILTER, json.dumps({"diff": diff, "reference": docs[:4000]})))
            if not verdict.get("keep"): return None
            return {"messages": [
                {"role": "user", "content": f"Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768):\n{snippet}"},
                {"role": "assistant", "content": diff}]}
        except Exception as e:
            print(f"[gen] {e}", file=sys.stderr, flush=True)
            return None

    try:
        snippets = snippet_pool(args.count)
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            for row in ex.map(work, snippets):
                if row is None:
                    continue
                with lock:
                    if hash(row["messages"][0]["content"]) in seen_users:
                        continue
                    seen_users.add(hash(row["messages"][0]["content"]))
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
