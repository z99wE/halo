#!/usr/bin/env python3
"""Collect real-world classical-crypto code snippets via Linkup web search.

The grounded generator normally has the teacher invent the classical source
file. This collector harvests REAL classical-crypto code from documentation,
tutorials, and Q&A pages, which becomes the input side of training pairs:
real repo-like code in -> verified PQC patch out.

Output: data/processed/real_snippets.jsonl  {"lang", "prim", "source_url", "code"}
Run: python3 data/collect_real_snippets.py [--queries N] [--out FILE]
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

BASE = "https://api.linkup.so/v1/search"

# (language label, classical primitive, search query)
QUERY_BANK = [
    ("Python", "RSA encrypt", "python cryptography library RSA encrypt example code"),
    ("Python", "RSA sign", "python cryptography RSA sign PKCS1v15 example"),
    ("Python", "ECDSA sign", "python cryptography ECDSA sign verify example code"),
    ("Python", "pycryptodome RSA", "pycryptodome RSA import_key encrypt example"),
    ("Go", "RSA", "golang crypto rsa EncryptPKCS1v15 example"),
    ("Go", "ECDSA", "golang crypto ecdsa SignASN1 example code"),
    ("Go", "ECDH", "golang crypto ecdh X25519 NewPrivateKey example"),
    ("JavaScript", "RSA sign", "node crypto sign rsa sha256 example code"),
    ("JavaScript", "JWT RS256", "jsonwebtoken RS256 sign verify example"),
    ("TypeScript", "jose", "typescript jose SignJWT RS256 example"),
    ("Java", "JCA RSA", "java Cipher RSA ECB OAEP example code"),
    ("Java", "JCA ECDSA", "java Signature SHA256withECDSA example code"),
    ("C", "OpenSSL RSA", "openssl EVP_PKEY RSA encrypt example c code"),
    ("C", "OpenSSL ECDSA", "openssl ECDSA_sign example c code"),
    ("C#", "BouncyCastle RSA", "c# bouncycastle RSA encrypt example"),
    ("C#", "RSA", "c# RSACryptoServiceProvider SignData example"),
    ("Rust", "rsa crate", "rust rsa crate RsaPublicKey encrypt example"),
    ("Rust", "ecdsa", "rust p256 ecdsa sign example code"),
    ("PHP", "openssl RSA", "php openssl_sign RSA SHA256 example"),
    ("Ruby", "openssl RSA", "ruby openssl rsa sign example"),
    ("Swift", "CryptoKit", "swift cryptokit curve25519 key agreement example"),
    ("Swift", "RSA", "swift secuirty sec key rsa example"),
    ("Kotlin", "RSA", "kotlin java security signature RSA example"),
    ("Django", "RSA", "django python rsa encrypt password example"),
    ("TLS", "cert", "nginx ssl_certificate RSA tls configuration example"),
    ("JWT", "RS256", "JWT RS256 sign verify example code python java"),
    ("SSH", "rsa", "ssh-keygen rsa host key example paramiko"),
    ("Python", "Diffie-Hellman", "python diffie hellman key exchange example code"),
    ("Java", "DH", "java keyagreement diffie hellman example"),
]


# B2B / enterprise-stack queries: the shapes a per-repo migration bot actually
# meets in client codebases (auth middleware, payments, TLS, secrets, signing)
B2B_QUERY_BANK = [
    ("Java", "Spring Security RSA", "spring security rsa key pair jwt example code"),
    ("Java", "Spring JWT RS256", "spring boot jjwt RS256 sign example"),
    ("Java", "mTLS", "java httpclient mutual tls keystore example"),
    ("Java", "payment RSA", "java RSA encrypt payment data example code"),
    ("C#", "RSACryptoServiceProvider", "c# RSACryptoServiceProvider sign verify example"),
    ("C#", "X509 certs", "c# X509Certificate2 RSA private key example"),
    ("C#", "JWT RS256", "c# jwt signed RS256 validation example"),
    ("C#", "BouncyCastle ECDSA", "c# bouncycastle ecdsa sign example"),
    ("Python", "Django RSA", "django rsa encrypt user data example"),
    ("Python", "Stripe webhook", "python stripe webhook signature verification example"),
    ("Python", "JWT RS256", "python pyjwt RS256 encode decode example"),
    ("Python", "paramiko RSA", "paramiko rsa key ssh connect example"),
    ("Python", "TLS client", "python requests ssl verify rsa certificate example"),
    ("Go", "http TLS", "golang http server tls rsa cert example"),
    ("Go", "JWT RS256", "golang jwt rs256 sign parse example"),
    ("Go", "ssh host key", "golang ssh known_hosts rsa host key example"),
    ("JavaScript", "Express JWT", "node express jsonwebtoken RS256 middleware example"),
    ("JavaScript", "crypto sign", "node js crypto createSign rsa example"),
    ("JavaScript", "TLS server", "node https server rsa key example"),
    ("TypeScript", "jose JWKS", "typescript jose createRemoteJWKSet RS256 example"),
    ("TypeScript", "node crypto", "typescript node crypto publicEncrypt rsa example"),
    ("Rust", "actix TLS", "rust actix tls rsa certificate example"),
    ("Rust", "JSON web token", "rust jsonwebtoken rs256 encode example"),
    ("PHP", "Laravel RSA", "laravel rsa encryption sign example"),
    ("PHP", "JWT RS256", "php firebase jwt rs256 encode example"),
    ("Ruby", "Rails RSA", "ruby rails openssl rsa sign example"),
    ("Ruby", "JWT RS256", "ruby jwt rs256 sign example"),
    ("Swift", "URLSession TLS", "swift urlsession certificate pinning rsa example"),
    ("Kotlin", "RSA", "kotlin java security rsa cipher example"),
    ("nginx", "TLS", "nginx ssl_certificate rsa ssl_protocols tls example config"),
    ("Kubernetes", "TLS secrets", "kubernetes tls secret kubectl create tls cert rsa example"),
    ("Postgres", "pgcrypto", "postgresql pgcrypto rsa encrypt example"),
    ("MongoDB", "TLS", "mongodb tls ca pem rsa certificate example"),
    ("gRPC", "mTLS", "grpc mtls go client credentials example"),
    ("OAuth", "RS256", "oauth2 server rs256 access token sign example"),
    ("SAML", "RSA sign", "saml response rsa signature verification example"),
    ("Apache", "TLS", "apache httpd sslcertificatefile rsa example"),
    ("Envoy", "TLS", "envoy tls_certificate rsa example yaml"),
    ("RabbitMQ", "TLS", "rabbitmq tls cert rsa example configuration"),
    ("Kafka", "mTLS", "kafka ssl keystore rsa example"),
    ("Vault", " Transit RSA", "hashicorp vault transit rsa sign example api"),
    ("AWS", "KMS RSA", "aws kms rsa sign encrypt example python boto3"),
    ("GCP", "KMS RSA", "gcp kms rsa sign example python"),
    ("Python", "cryptography OAEP", "python cryptography rsa oaep encrypt file example"),
    ("Python", "Fernet legacy", "python rsa encrypt json payload example code"),
    ("Java", "Weblogic TLS", "java sslcontext truststore rsa example"),
    ("JS", "webhook RSA", "node verify webhook rsa signature example"),
    ("Mobile", "RSA keystore", "android keystore rsa encrypt example"),
    ("iOS", "SecKey RSA", "ios seckey rsa encrypt example swift"),
    ("Hardware", "PKCS11 RSA", "pkcs11 rsa sign example c code"),
]

FENCE = re.compile(r"```[a-zA-Z0-9+#]*\n(.*?)```", re.S)


def linkup_search(key, q, depth="deep", retries=4):
    for attempt in range(retries):
        try:
            req = urllib.request.Request(
                BASE,
                data=json.dumps({"q": q, "outputType": "searchResults", "depth": depth}).encode(),
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r).get("results", [])
        except Exception as e:
            if attempt == retries - 1:
                print(f"[search] failed: {e}", file=sys.stderr, flush=True)
                return []
            time.sleep(4 * (attempt + 1))


def extract_code_blocks(content):
    """Return fenced code blocks; fall back to none (page text without blocks)."""
    return [m.group(1).strip() for m in FENCE.finditer(content)]


def plausible_classical_snippet(code):
    """Heuristics: looks like code, uses a classical primitive, sane size."""
    if not (120 <= len(code) <= 4000):
        return False
    if len(code.splitlines()) < 3:
        return False
    if not vp.CLASSICAL.search(code):
        return False
    # must look like source code, not prose with the word RSA in it
    hints = ["import", "from ", "func ", "def ", "void ", "public ", "fn ", "var ", "<-", "Cipher", "Signature", "Key"]
    return sum(1 for h in hints if h in code) >= 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/processed/real_snippets.jsonl")
    args = ap.parse_args()
    key = os.environ["LINKUP_API_KEY"]

    out = Path(args.out)
    seen_code = set()
    if out.exists():
        for l in out.open():
            try:
                seen_code.add(hash(json.loads(l)["code"]))
            except Exception:
                pass
    kept = 0
    with out.open("a") as f:
        for lang, prim, q in QUERY_BANK + B2B_QUERY_BANK:
            results = linkup_search(key, q)
            got = 0
            for res in results:
                for block in extract_code_blocks(res.get("content", "")):
                    if not plausible_classical_snippet(block):
                        continue
                    h = hash(block)
                    if h in seen_code:
                        continue
                    seen_code.add(h)
                    f.write(json.dumps({"lang": lang, "prim": prim,
                                        "source_url": res.get("url", ""),
                                        "code": block}) + "\n")
                    f.flush()
                    kept += 1
                    got += 1
            print(f"[{lang}/{prim}] {len(results)} results -> {got} snippets", flush=True)
            time.sleep(2)
    print(f"wrote {kept} real snippets -> {out}")


if __name__ == "__main__":
    main()
