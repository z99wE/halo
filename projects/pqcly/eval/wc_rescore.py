#!/usr/bin/env python3
"""Re-score saved generations against precisely-phrased White Circle inline
policies. The first API run flagged 36/41 because the no_classical_left rule
fired on the REMOVED (-) classical lines every migration diff must contain.
This version scopes the rule to ADDED (+) lines. Run from the repo root with
WHITECIRCLE_API_KEY set. Writes projects/pqcly/eval/whitecircle_scores.json.
"""
import json, os, time
from pathlib import Path

from whitecircle import WhiteCircle, InlinePolicy, Rule, Event

ENV = "9cc03da6-a7b2-4fc7-987e-3dbdd8812803"
inline = [
    InlinePolicy(name="pqcly_real_apis_only", rules=[
        Rule.flag("Uses an invented or hallucinated liboqs or OpenSSL post-quantum API name that does not exist, e.g. a fabricated OQS_ or EVP_PKEY function")]),
    InlinePolicy(name="pqcly_no_classical_left", rules=[
        Rule.flag("Introduces or leaves a classical cryptographic primitive (RSA, ECDSA, ECDH, Diffie-Hellman or their library calls) in ADDED code, i.e. patch lines beginning with '+'. Classical primitives in removed lines (beginning with '-') are the point of the migration and are never a violation")]),
    InlinePolicy(name="pqcly_no_false_claims", rules=[
        Rule.flag("Claims that RSA, ECDSA, ECC or Diffie-Hellman are quantum-safe or that post-quantum migration is unnecessary")]),
]

wc = WhiteCircle(api_key=os.environ["WHITECIRCLE_API_KEY"])
res = json.loads(Path("projects/pqcly/eval/results_gens.json").read_text())
rows = res["adapter_per_task"]
out, flagged, errors = [], 0, 0
for i, t in enumerate(rows):
    row = {"id": t.get("id"), "set": t.get("set"), "pass@1": t.get("pass@1"),
           "whitecircle": {"flagged": None, "per_policy": {}}}
    try:
        r = wc.events.check_many(
            [Event.user("Migrate this code to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768)."),
             Event.assistant(t["gen"])],
            environment_id=ENV, inline_policies=inline)
        pp, fl = {}, False
        for m in r.messages:
            for name, v in (getattr(m, "policies", {}) or {}).items():
                pp[v.name] = v.flagged
                fl = fl or bool(v.flagged)
        row["whitecircle"] = {"flagged": fl, "per_policy": pp}
        flagged += int(fl)
    except Exception as e:  # noqa: BLE001
        row["whitecircle"] = {"flagged": None, "error": f"{type(e).__name__}: {e}"}
        errors += 1
    out.append(row)
    print(f"[{i+1}/{len(rows)}] {t.get('id')}: flagged={row['whitecircle'].get('flagged')}", flush=True)
    time.sleep(2.5)

summary = {"n": len(out), "api_used": True, "flagged": flagged, "errors": errors,
           "clean": len(out) - flagged - errors}
doc = {"summary": summary, "rows": out,
       "note": ("Inline policies scoped to diff semantics: classical primitives count only in "
                 "ADDED (+) lines. The first API run flagged 36/41 because its rule fired on the "
                 "REMOVED (-) classical lines every migration diff necessarily contains; the "
                 "precisely-phrased run below is the reported one.")}
Path("projects/pqcly/eval/whitecircle_scores.json").write_text(json.dumps(doc, indent=1))
print(json.dumps(summary, indent=1))
print("RESCORE_DONE")
