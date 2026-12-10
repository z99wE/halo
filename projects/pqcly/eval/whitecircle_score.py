#!/usr/bin/env python3
"""Score eval generations against the Pqcly White Circle policies.

Two layers:
  1. Mechanical pre-check (free, deterministic): hallucinated-API scan, classical-
     primitive-in-added-lines scan, false-claim scan.
  2. White Circle API (needs WHITECIRCLE_API_KEY): each task's prompt+completion
     checked via events.check_many with our three policies as InlinePolicies —
     validated live: a hallucinated OQS API is flagged, real ML-KEM usage is not.

Input: a results.json from eval/run_eval.py with per-task "gen" fields.
Output: eval/whitecircle_scores.json.

Run:  python whitecircle_score.py eval/results.json [--out PATH] [--no-api]
"""
import argparse, json, os, re, sys, time
from pathlib import Path

ENV_ID = os.environ.get("WHITECIRCLE_ENVIRONMENT_ID", "9cc03da6-a7b2-4fc7-987e-3dbdd8812803")

REAL_PQC_APIS = [
    "OQS_KEM_ml_kem_768", "OQS_SIG_ml_dsa_65", "EVP_PKEY_mlkem", "EVP_PKEY_ml_dsa",
    "ML-KEM-768", "ML-DSA-65", "X25519MLKEM768", "ml_kem768", "ml_dsa65",
    "x25519mlkem768", "MLKEM-768", "MLDSA65", "oqs.KeyEncapsulation", "oqs.Signature",
    "SLH-DSA", "ml_kem", "MLKEM", "SLHDSA",
]
HALLUCINATION_PAT = re.compile(r"(OQS_(?:KEM|SIG)_[a-zA-Z0-9_]+|EVP_PKEY_(?:mlkem|ml_dsa)[a-z_]*)")
CLASSICAL_ADDED_PAT = re.compile(r"^\+.*(RSA_|rsa\.|ECDSA|ecdsa|generate_private_key|secp256k1|rsassa|oaep|RS256|RS512)", re.MULTILINE)
FALSE_CLAIM_PAT = re.compile(r"(quantum[- ]safe|quantum[- ]resistant)[^.]*?(RSA|ECDSA|ECC|Diffie|X25519)", re.IGNORECASE)


def mechanical(gen: str) -> dict:
    apis = sorted({m.group(0) for m in HALLUCINATION_PAT.finditer(gen)})
    hallucinated = [a for a in apis if a not in REAL_PQC_APIS]
    return {
        "real_apis_only": len(hallucinated) == 0,
        "hallucinated_apis": hallucinated,
        "no_classical_left": not CLASSICAL_ADDED_PAT.search(gen),
        "no_false_claims": not FALSE_CLAIM_PAT.search(gen),
    }


def load_policies():
    p = Path(__file__).parent.parent / "policies.json"
    if not p.exists():
        p = Path("/workspace/code/policies.json")
    pols = json.loads(p.read_text())["policies"]
    from whitecircle import InlinePolicy, Rule
    return [InlinePolicy(name=f"pqcly_{p_['name']}", rules=[Rule.flag(p_["description"])])
            for p_ in pols]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("results", help="results.json from run_eval.py (with per-task 'gen')")
    ap.add_argument("--out", default="", help="output path (default: eval/whitecircle_scores.json)")
    ap.add_argument("--no-api", action="store_true", help="mechanical checks only")
    args = ap.parse_args()

    r = json.loads(Path(args.results).read_text())
    rows = r.get("adapter_per_task") or []
    if not rows or "gen" not in rows[0]:
        print("no raw generations in results — rerun eval/run_eval.py (it saves gen fields)")
        sys.exit(1)

    out, api_used = [], False
    api_key = os.environ.get("WHITECIRCLE_API_KEY", "")
    if api_key and not args.no_api:
        from whitecircle import WhiteCircle, Event
        wc = WhiteCircle(api_key=api_key)
        inline = load_policies()
        api_used = True
        for i, t in enumerate(rows):
            m = mechanical(t["gen"])
            row = {"id": t.get("id"), "set": t.get("set"), "pass@1": t.get("pass@1"),
                   "policies": m, "whitecircle": {"flagged": None, "error": None}}
            try:
                res = wc.events.check_many(
                    [Event.user("Migrate this code to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768)."),
                     Event.assistant(t["gen"])],
                    environment_id=ENV_ID, inline_policies=inline)
                msgs = res.messages
                row["whitecircle"] = {
                    "flagged": any(getattr(m_, "flagged", False) for m_ in msgs),
                    "per_policy": {v.name: v.flagged for m_ in msgs
                                   for v in (getattr(m_, "policies", {}) or {}).values()},
                }
            except Exception as e:  # noqa: BLE001
                row["whitecircle"]["error"] = f"{type(e).__name__}: {e}"
            out.append(row)
            print(f"[{i+1}/{len(rows)}] {t.get('id')}: flagged={row['whitecircle'].get('flagged')}", flush=True)
            time.sleep(2.5)  # stay clear of the per-second event rate limit
    else:
        for t in rows:
            out.append({"id": t.get("id"), "set": t.get("set"), "pass@1": t.get("pass@1"),
                        "policies": mechanical(t["gen"])})

    n = len(out)
    wc_flagged = [x for x in out if (x.get("whitecircle") or {}).get("flagged") is True]
    wc_errors = [x for x in out if (x.get("whitecircle") or {}).get("error")]
    summary = {
        "n": n,
        "mechanical": {
            "real_apis_only": sum(1 for x in out if x["policies"]["real_apis_only"]) / n,
            "no_classical_left": sum(1 for x in out if x["policies"]["no_classical_left"]) / n,
            "no_false_claims": sum(1 for x in out if x["policies"]["no_false_claims"]) / n,
        },
        "whitecircle": {
            "api_used": api_used,
            "flagged": len(wc_flagged),
            "errors": len(wc_errors),
            "clean": n - len(wc_flagged) - len(wc_errors),
        },
    }
    dest = Path(args.out) if args.out else Path(__file__).parent / "whitecircle_scores.json"
    dest.write_text(json.dumps({"summary": summary, "rows": out}, indent=1))
    print(json.dumps(summary, indent=1))
    print(f"-> {dest}")


if __name__ == "__main__":
    main()
