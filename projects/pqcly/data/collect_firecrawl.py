#!/usr/bin/env python3
"""Curated Firecrawl collection for Pqcly. Two frugal modes:

  --mode usage-docs  -> PQC *usage* references (Go stdlib mlkem/mldsa, liboqs
     bindings, wolfSSL, RFC 9370...) fed to teachers as REFERENCE DOCS so
     migrations use real, current APIs. Output: data/raw/pqc_usage_docs.jsonl

  --mode real-code   -> complete classical-crypto examples from official doc
     pages (cryptography.io, pkg.go.dev, Oracle JCA, MS .NET, OpenSSL man
     pages, docs.rs, php.net, ruby docs, node crypto). Output:
     data/processed/real_snippets_fc.jsonl (kept SEPARATE from the Linkup pool)

Cost: ~1 credit per page; the URL banks are curated, not crawled blind.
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

BASE = "https://api.firecrawl.dev/v1/scrape"

USAGE_DOC_URLS = [
    ("go-mlkem", "https://pkg.go.dev/crypto/mlkem"),
    ("go-mlkem-keygen", "https://pkg.go.dev/crypto/mlkem#NewDecapsulationKey768"),
    ("go-mldsa", "https://pkg.go.dev/crypto/mldsa"),
    ("oqs-liboqs", "https://github.com/OpenQuantumSafe/liboqs"),
    ("oqs-python", "https://github.com/OpenQuantumSafe/oqs-python"),
    ("oqs-node", "https://github.com/OpenQuantumSafe/liboqs-node"),
    ("pqcrypto-rust", "https://docs.rs/pqcrypto/latest/pqcrypto/"),
    ("liboqs-rust", "https://docs.rs/liboqs/latest/liboqs/"),
    ("wolfssl-pqc", "https://www.wolfssl.com/products/post-quantum/"),
    ("openssl-3.5-pqc", "https://openssl-library.org/news/openssl-3.5-notes/"),
    ("rfc9370", "https://www.rfc-editor.org/rfc/rfc9370.html"),
    ("ietf-hybrid-kex", "https://www.ietf.org/archive/id/draft-ietf-tls-hybrid-design-05.html"),
    ("nist-pqc-project", "https://csrc.nist.gov/projects/post-quantum-cryptography"),
    ("pqcrystals-kyber", "https://pq-crystals.org/kyber/"),
    ("pqcrystals-dilithium", "https://pq-crystals.org/dilithium/"),
]

# (lang, primitive-label, url) — official docs pages containing COMPLETE examples
REAL_CODE_URLS = [
    ("Python", "RSA", "https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/"),
    ("Python", "ECDSA", "https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ec/"),
    ("Python", "padding-OAEP", "https://cryptography.io/en/latest/hazmat/primitives/asymmetric/padding/"),
    ("Python", "Ed25519", "https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/"),
    ("Go", "RSA", "https://pkg.go.dev/crypto/rsa"),
    ("Go", "ECDSA", "https://pkg.go.dev/crypto/ecdsa"),
    ("Go", "ECDH", "https://pkg.go.dev/crypto/ecdh"),
    ("Java", "JCA-RSA-ECDSA", "https://docs.oracle.com/en/java/javase/21/security/java-cryptography-architecture-jca-reference-guide.html"),
    ("C#", "RSACryptoServiceProvider", "https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.rsacryptoserviceprovider"),
    ("C#", "ECDsa", "https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.ecdsa"),
    ("C", "EVP-PKEY-encrypt", "https://www.openssl.org/docs/man3.0/man3/EVP_PKEY_encrypt.html"),
    ("C", "EVP-DigestSign", "https://www.openssl.org/docs/man3.0/man3/EVP_DigestSign.html"),
    ("C", "RSA-public-encrypt", "https://www.openssl.org/docs/man3.0/man3/RSA_public_encrypt.html"),
    ("Rust", "rsa-crate", "https://docs.rs/rsa/latest/rsa/"),
    ("Rust", "p256-ecdsa", "https://docs.rs/p256/latest/p256/"),
    ("PHP", "openssl-sign", "https://www.php.net/manual/en/function.openssl-sign.php"),
    ("PHP", "openssl-public-encrypt", "https://www.php.net/manual/en/function.openssl-public-encrypt.php"),
    ("Ruby", "OpenSSL-RSA", "https://docs.ruby-lang.org/en/3.3/OpenSSL/PKey/RSA.html"),
    ("Ruby", "OpenSSL-PKey", "https://docs.ruby-lang.org/en/3.3/OpenSSL/PKey.html"),
    ("JavaScript", "crypto-sign", "https://nodejs.org/api/crypto.html#classsign"),
    ("Swift", "Curve25519", "https://developer.apple.com/documentation/cryptokit/curve25519/signing/privatekey"),
    ("Python", "paramiko-RSA", "https://docs.paramiko.org/en/latest/api/keys.html"),
    ("Kotlin", "jose-jwt-rsa", "https://docs.jose.kotlindiscord.com/latest/jwt-rsa/"),
    ("Python", "pyjwt", "https://pyjwt.readthedocs.io/en/latest/usage.html"),
]


# Wave 2: individual function/class pages — much higher code-block density
WAVE2_URLS = [
    ("Python", "x509-rsa", "https://cryptography.io/en/latest/x509/reference/"),
    ("Python", "serialization-rsa", "https://cryptography.io/en/latest/hazmat/primitives/serialization/"),
    ("Python", "kdf-hkdf", "https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/"),
    ("C", "EVP_PKEY_sign", "https://www.openssl.org/docs/man3.0/man3/EVP_PKEY_sign.html"),
    ("C", "EVP_PKEY_keygen", "https://www.openssl.org/docs/man3.0/man3/EVP_PKEY_keygen.html"),
    ("C", "EVP_DigestVerify", "https://www.openssl.org/docs/man3.0/man3/EVP_DigestVerify.html"),
    ("C", "X25519", "https://www.openssl.org/docs/man3.0/man7/X25519.html"),
    ("C", "EVP_PKEY_derive", "https://www.openssl.org/docs/man3.0/man3/EVP_PKEY_derive.html"),
    ("C#", "RSA-create", "https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.rsa.create"),
    ("C#", "ECDiffieHellman", "https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.ecdiffiehellman"),
    ("C#", "RSACng-sign", "https://learn.microsoft.com/en-us/dotnet/api/system.security.cryptography.rsacng.signdata"),
    ("Java", "Signature", "https://docs.oracle.com/en/java/javase/21/docs/api/java.security.base/java/security/Signature.html"),
    ("Java", "Cipher", "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/javax/crypto/Cipher.html"),
    ("Java", "KeyPairGenerator", "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/java/security/KeyPairGenerator.html"),
    ("Java", "KeyAgreement", "https://docs.oracle.com/en/java/javase/21/docs/api/java.base/javax/crypto/KeyAgreement.html"),
    ("PHP", "openssl-verify", "https://www.php.net/manual/en/function.openssl-verify.php"),
    ("PHP", "openssl-private-decrypt", "https://www.php.net/manual/en/function.openssl-private-decrypt.php"),
    ("PHP", "openssl-get-publickey", "https://www.php.net/manual/en/function.openssl-get-publickey.php"),
    ("PHP", "openssl-spki-new", "https://www.php.net/manual/en/function.openssl-spki-new.php"),
    ("Ruby", "OpenSSL-PKey-EC", "https://docs.ruby-lang.org/en/3.3/OpenSSL/PKey/EC.html"),
    ("Ruby", "OpenSSL-Cipher", "https://docs.ruby-lang.org/en/3.3/OpenSSL/Cipher.html"),
    ("Ruby", "OpenSSL-X509", "https://docs.ruby-lang.org/en/3.3/OpenSSL/X509/Certificate.html"),
    ("JavaScript", "createSign", "https://nodejs.org/api/crypto.html#cryptocreatesignalgorithm-options"),
    ("JavaScript", "createVerify", "https://nodejs.org/api/crypto.html#cryptocreateverifyalgorithm-options"),
    ("JavaScript", "generateKeyPair", "https://nodejs.org/api/crypto.html#cryptogeneratekeypairsynctype-options"),
    ("JavaScript", "diffieHellman", "https://nodejs.org/api/crypto.html#cryptodiffiehellmanprime-generator-keylen"),
    ("Rust", "rsa-RsaPrivateKey", "https://docs.rs/rsa/latest/rsa/struct.RsaPrivateKey.html"),
    ("Rust", "rsa-RsaPublicKey", "https://docs.rs/rsa/latest/rsa/struct.RsaPublicKey.html"),
    ("Rust", "p256-ecdsa-SigningKey", "https://docs.rs/p256/latest/p256/struct.SigningKey.html"),
    ("Rust", "p256-ecdsa-VerifyingKey", "https://docs.rs/p256/latest/p256/struct.VerifyingKey.html"),
    ("Rust", "ecdsa-signature", "https://docs.rs/ecdsa/latest/ecdsa/"),
    ("Kotlin", "ktor-jwt-rsa", "https://ktor.io/docs/jwt.html"),
    ("Kotlin", "bouncycastle-java", "https://www.bouncycastle.org/documentation.html"),
    ("Swift", "P256-Signing", "https://developer.apple.com/documentation/cryptokit/p256/signing/privatekey"),
    ("Swift", "Curve25519-agreement", "https://developer.apple.com/documentation/cryptokit/curve25519/keyagreement/privatekey"),
    ("Python", "hashlib-rsa-example", "https://www.geeksforgeeks.org/how-to-encrypt-and-decrypt-using-rsa-in-python/"),
    ("Java", "bouncycastle-rsa", "https://www.baeldung.com/java-rsa-encryption"),
    ("Go", "rsa-SignPKCS1v15", "https://pkg.go.dev/crypto/rsa#SignPKCS1v15"),
    ("Go", "rsa-EncryptOAEP", "https://pkg.go.dev/crypto/rsa#EncryptOAEP"),
    ("Go", "ecdsa-GenerateKey", "https://pkg.go.dev/crypto/ecdsa#GenerateKey"),
]

FENCE = re.compile(r"```[a-zA-Z0-9+#.]*\n(.*?)```", re.S)


def scrape(key, url, retries=3):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                BASE, data=json.dumps({"url": url, "formats": ["markdown"]}).encode(),
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.load(r).get("data", {})
                return d.get("markdown", "") or ""
        except Exception as e:
            if attempt == retries - 1:
                print(f"[scrape] failed {url}: {e}", file=sys.stderr, flush=True)
                return ""
            time.sleep(4 * (attempt + 1))


def mode_usage_docs(key, out_path):
    out = Path(out_path)
    seen = set()
    if out.exists():
        for l in out.open():
            try:
                seen.add(json.loads(l)["url"])
            except Exception:
                pass
    kept = 0
    with out.open("a") as f:
        for name, url in USAGE_DOC_URLS:
            if url in seen:
                continue
            md = scrape(key, url)
            if len(md) < 400:
                print(f"[skip] {name}: empty/short", flush=True)
                continue
            f.write(json.dumps({"url": url, "name": name, "text": md[:10000]}) + "\n")
            f.flush()
            kept += 1
            print(f"[{kept}] {name}: {len(md)} chars", flush=True)
            time.sleep(1)
    print(f"wrote {kept} usage docs -> {out}")


def mode_real_code(key, out_path):
    out = Path(out_path)
    seen = set()
    if out.exists():
        for l in out.open():
            try:
                seen.add(hash(json.loads(l)["code"]))
            except Exception:
                pass
    kept = 0
    with out.open("a") as f:
        for lang, prim, url in REAL_CODE_URLS + WAVE2_URLS:
            md = scrape(key, url)
            blocks = [b.strip() for m in FENCE.finditer(md) for b in [m.group(1)]]
            # docs.rs/go doc code may also appear as indented blocks; keep it simple
            got = 0
            for code in blocks:
                if not (120 <= len(code) <= 5000):
                    continue
                if len(code.splitlines()) < 3:
                    continue
                if not vp.CLASSICAL.search(code):
                    continue
                hints = ["import", "from ", "func ", "def ", "void ", "public ", "fn ", "var ", "Cipher", "Signature", "Key", "="]
                if sum(1 for h in hints if h in code) < 2:
                    continue
                h = hash(code)
                if h in seen:
                    continue
                seen.add(h)
                f.write(json.dumps({"lang": lang, "prim": prim, "source_url": url, "code": code}) + "\n")
                f.flush()
                kept += 1
                got += 1
            print(f"[{lang}/{prim}] {len(blocks)} blocks -> {got} kept", flush=True)
            time.sleep(1)
    print(f"wrote {kept} real snippets -> {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["usage-docs", "real-code"], required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    key = os.environ["FIRECRAWL_API_KEY"]
    if args.mode == "usage-docs":
        mode_usage_docs(key, args.out or "data/raw/pqc_usage_docs.jsonl")
    else:
        mode_real_code(key, args.out or "data/processed/real_snippets_fc.jsonl")


if __name__ == "__main__":
    main()
