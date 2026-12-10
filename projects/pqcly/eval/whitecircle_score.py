#!/usr/bin/env python3
"""Score eval generations against the Pqcly White Circle policies.

Policies (projects/pqcly/policies.json): real_apis_only, no_classical_left,
no_false_claims. Two layers, so this runs anywhere:
  1. Mechanical pre-check (free, deterministic): hallucinated-API scan against the
     real liboqs/OpenSSL PQC API surface, classical-primitive scan in added code,
     and false-claim scan on the completion text.
  2. White Circle API (optional, needs WHITECIRCLE_API_KEY): sends each completion
     as an event to POST /api/events against the environment's policies, exactly
     the way Halo's own scorer does (halo/rewards/scorers/whitecircle.py), and
     merges the returned flags.

Input: a results.json from eval/run_eval.py with per-task "gen" fields
(adapter_per_task[].gen). Output: eval/whitecircle_scores.json.

Run:  python whitecircle_score.py eval/results.json [--no-api] [--out PATH]
"""
import argparse, json, os, re, sys
from pathlib import Path

REAL_PQC_APIS = [
    "OQS_KEM_ml_kem_768", "OQS_SIG_ml_dsa_65", "OQS_KEM_fwrd_oqs_kem_default",
    "EVP_PKEY_mlkem", "EVP_PKEY_ml_dsa", "ML-KEM-768", "ML-DSA-65", "X25519MLKEM768",
    "ml_kem768", "ml_dsa65", "x25519mlkem768", "MLKEM-768", "MLDSA65",
    "oqs.KeyEncapsulation", "oqs.Signature", "SLH-DSA",
]
# any *other* OQS_/EVP_PKEY_*(kem|sig)* style name is suspect unless in the real list
HALLUCINATION_PAT = re.compile(r"(OQS_(?:KEM|SIG)_[a-z0-9_]+|EVP_PKEY_(?:mlkem|ml_dsa)[a-z_]*)")
CLASSICAL_ADDED_PAT = re.compile(r"^\+.*(RSA_|rsa\.|ECDSA|ecdsa|generate_private_key|DH|X25519\(\)|secp256k1|rsassa|oaep|RS256|RS512)", re.MULTILINE)
FALSE_CLAIM_PAT = re.compile(r"(quantum[- ]safe|quantum[- ]resistant)[^.]*?(RSA|ECDSA|ECC|Diffie|X25519)|no need (for|to) (migrate|post[- ]quantum)", re.IGNORECASE)


def mechanical(gen: str) -> dict:
    apis = sorted(set(HALLUCINATION_PAT.findall(gen) if isinstance(HALLUCINATION_PAT.findall(gen), list) else [m.group(0) for m in HALLUCINATION_PAT.finditer(gen)]))
    hallucinated = [a for a in apis if a not in REAL_PQC_APIS]
    return {
        "real_apis_only": len(hallucinated) == 0,
        "hallucinated_apis": hallucinated,
        "no_classical_left": not CLASSICAL_ADDED_PAT.search(gen),
        "no_false_claims": not FALSE_CLAIM_PAT.search(gen),
    }


def whitecircle_api(gen: str, prompt: str, api_key: str) -> dict | None:
    try:
        from whitecircle import WhiteCircle  # sync client; installed via the 'whitecircle' extra
    except ImportError:
        return None
    wc = WhiteCircle(api_key=api_key)
    event = {"messages": [{"role": "user", "content": prompt},
                          {"role": "assistant", "content": gen}]}
    res = wc.events.create(event)  # scored against the environment's policies
    return {"api": res.model_dump() if hasattr(res, "model_dump") else str(res)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="results.json from run_eval.py (with per-task 'gen')")
    ap.add_argument("--no-api", action="store_true", help="mechanical checks only")
    ap.add_argument("--out", default="", help="output path (default: eval/whitecircle_scores.json)")
    args = ap.parse_args()

    r = json.loads(Path(args.results).read_text())
    rows = r.get("adapter_per_task") or []
    if not rows or "gen" not in rows[0]:
        print("no raw generations in results — rerun eval/run_eval.py (it now saves gen fields)")
        sys.exit(1)

    api_key = os.environ.get("WHITECIRCLE_API_KEY", "")
    out = []
    for t in rows:
        m = mechanical(t["gen"])
        row = {"id": t.get("id"), "set": t.get("set"), "pass@1": t.get("pass@1"), "policies": m}
        if api_key and not args.no_api:
            api = whitecircle_api(t["gen"], "Migrate this code to NIST PQC.", api_key)
            if api:
                row["whitecircle"] = api
        out.append(row)

    n = len(out)
    summary = {
        "n": n,
        "real_apis_only": sum(1 for x in out if x["policies"]["real_apis_only"]) / n,
        "no_classical_left": sum(1 for x in out if x["policies"]["no_classical_left"]) / n,
        "no_false_claims": sum(1 for x in out if x["policies"]["no_false_claims"]) / n,
        "api_used": bool(api_key and not args.no_api),
    }
    dest = Path(args.out) if args.out else Path(__file__).parent / "whitecircle_scores.json"
    dest.write_text(json.dumps({"summary": summary, "rows": out}, indent=1))
    print(json.dumps(summary, indent=1))
    print(f"-> {dest}")


if __name__ == "__main__":
    main()
