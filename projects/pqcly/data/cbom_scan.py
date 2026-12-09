#!/usr/bin/env python3
"""CBOM-style crypto inventory (AdaptivePQC, arXiv 2612.09245): scan a repo for every
classical public-key primitive and emit a migration manifest. Pqcly's first step on any
repo — deep tech, auditable, maps to the NIST 2030/2035 deprecation timeline.

Run: python data/cbom_scan.py --repo /path/to/repo
"""
import argparse, json, re
from pathlib import Path

PRIMITIVES = {
    "RSA": r"\bRSA[-_]?(2048|3072|4096)?\b|generate_private_key|PKCS1v15|PKCS1_OAEP",
    "ECDSA": r"\bECDSA\b|secp256r1|secp384r1|prime256v1|SigningKey.*ecdsa",
    "X25519": r"X25519(?!MLKEM768)",
    "ECDH": r"ecdh\.|ECDH\b",
    "DH": r"DiffieHellman|dh2048|MODP",
    "DSA": r"\bDSA\b",
}
DEADLINE = {  # NIST IR 8547 / NIST 2026 timeline
    "RSA": "deprecated after 2030, disallowed after 2035",
    "ECDSA": "deprecated after 2030, disallowed after 2035",
    "X25519": "hybrid X25519MLKEM768 recommended now (RFC 9370)",
    "ECDH": "hybrid recommended now",
    "DH": "deprecated after 2030, disallowed after 2035",
    "DSA": "disallowed",
}


def scan(repo: str) -> dict:
    out = {}
    for path in Path(repo).rglob("*"):
        if path.suffix not in {".py", ".go", ".js", ".ts", ".c", ".h", ".rs", ".java", ".yaml", ".yml", ".toml", ".json"}:
            continue
        if any(p in str(path) for p in ("node_modules", ".git", "vendor")):
            continue
        try:
            text = path.read_text(errors="ignore")
        except Exception:
            continue
        for name, pat in PRIMITIVES.items():
            if re.search(pat, text, re.I):
                out.setdefault(name, []).append(str(path))
    return {
        "repo": repo,
        "classical_primitives_found": {k: {"files": v, "nist_timeline": DEADLINE[k]} for k, v in out.items()},
        "migration_target": "ML-KEM-768 (FIPS 203) for KEM, ML-DSA-65 (FIPS 204) for signatures, X25519MLKEM768 hybrid for TLS (RFC 9370)",
        "fallback": "HQC (NIST-selected backup KEM) if ML-KEM is compromised; SLH-DSA (FIPS 205) for stateless signatures",
        "hndl": "harvest-now-decrypt-later: re-encrypt long-lived stored data, not just live code paths",
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=".")
    args = ap.parse_args()
    print(json.dumps(scan(args.repo), indent=2))
