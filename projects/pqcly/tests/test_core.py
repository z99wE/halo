#!/usr/bin/env python3
"""Pqcly core test suite — fast, pure-function tests, no GPU/network needed.
Run: python tests/test_core.py   (exit 0 = all pass)
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
sys.path.insert(0, str(Path(__file__).parent.parent / "data"))

import verify_patch as vp
import kat_verify as kv
import cbom_scan as cb

PASS = FAIL = 0
def check(name, cond):
    global PASS, FAIL
    if cond: PASS += 1; print(f"  ok  {name}")
    else:   FAIL += 1; print(f"  FAIL {name}")

# --- apply_diff ---
files = {"a.py": "line1\nline2\nline3\n"}
diff = "--- a/a.py\n+++ b/a.py\n@@\n-line2\n+line2_pqc\n"
patched = vp.apply_diff(files, diff)
check("apply_diff returns dict", patched is not None)
check("apply_diff replaces removed line", patched and "line2_pqc" in patched["a.py"] and "line1\nline3" not in patched["a.py"].replace("line2_pqc",""))
check("apply_diff rejects unknown file", vp.apply_diff({"a.py": "x"}, "--- b/missing.py\n+++ b/missing.py\n@@\n-x\n") is None)
canon = "--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,4 @@\n line1\n-line2\n+import oqs\n+oqs.KeyEncapsulation('ML-KEM-768')\n line3\n"
p2 = vp.apply_diff(files, canon)
check("apply_diff removes deleted lines", p2 is not None and "line2" not in p2["a.py"] and "ML-KEM-768" in p2["a.py"])

# --- grade ---
task = {"id": "t", "files": files}
pqc_diff = "--- a/a.py\n+++ b/a.py\n@@\n-line2\n+from oqs import Kem; k = Kem('ML-KEM-768')\n"
g = vp.grade(task, pqc_diff)
check("grade passes on clean PQC patch", g["pass"] is True)
bad_diff = "--- a/a.py\n+++ b/a.py\n@@\n-line2\n+rsa_stays()\n"
check("grade fails on classical residue", vp.grade(task, bad_diff)["pass"] is False)
check("grade fails when patch does not apply", vp.grade(task, "not a diff")["pass"] is False)

# --- kat_verify.deep_grade ---
d = kv.deep_grade(files, diff)
check("deep_grade flags no-pqc patch", d["has_pqc"] is False)
pqc_diff = "--- a/a.py\n+++ b/a.py\n@@\n-line2\n+oqs.Kem('ML-KEM-768')\n"
d2 = kv.deep_grade(files, pqc_diff)
check("deep_grade has_pqc on ML-KEM-768", d2["has_pqc"] is True)
check("deep_grade cbom_complete", d2["cbom_complete"] is True)
leaky = "--- a/a.py\n+++ b/a.py\n@@\n+if secret_key: pass\n"
check("deep_grade rejects secret-branch", kv.deep_grade(files, leaky)["no_secret_dependent_branch"] is False)
check("kat structural pass on ML-KEM-768 params", kv.kat_check("+ Kem('ML-KEM-768')") is True)

# --- cbom_scan ---
import tempfile
with tempfile.TemporaryDirectory() as td:
    Path(td, "app.py").write_text("from cryptography... import rsa\nrsa.generate_private_key(key_size=2048)\n")
    report = cb.scan(td)
    check("cbom finds RSA", "RSA" in report["classical_primitives_found"])
    check("cbom timeline mapped", report["classical_primitives_found"]["RSA"]["nist_timeline"] != "")
    check("cbom names migration targets", "ML-KEM-768" in report["migration_target"])

# --- held-out tasks integrity ---
tasks = json.loads((Path(__file__).parent.parent / "eval" / "held_out_tasks.json").read_text())
check("held-out set non-trivial", len(tasks) >= 20)
check("all tasks have files", all(t.get("files") for t in tasks))
ids = [t["id"] for t in tasks]
check("held-out ids unique", len(ids) == len(set(ids)))

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
