#!/usr/bin/env python3
"""Failure-mode breakdown on the 19 public repo tasks.

Categorizes each of the 19 public tasks by why it failed pass@1:
  - wrong_location: diff syntax OK, but hunks don't match (line number/context mismatch)
  - incomplete_migration: patch applies but doesn't remove all classical crypto
  - hallucinated_api: uses non-existent liboqs/OpenSSL functions
  - malformed_diff: not valid unified diff syntax
  - no_pqc_added: applies cleanly but no PQC primitives introduced
  - other: apply succeeds but some other check fails

Output: JSON table with per-task mode + summary counts + insights.
"""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from verify_patch import apply_diff, CLASSICAL, PQC


def categorize_failure(task_id, generated_diff):
    """Return (failure_mode, details_str)."""
    
    # 1. Try to apply the diff
    result = apply_diff({}, generated_diff)  # Empty base; we're checking structure only
    
    # 2. Check diff structure
    if not generated_diff.strip().startswith("---"):
        return ("malformed_diff", "diff does not start with '---'")
    
    if "@@" not in generated_diff:
        return ("malformed_diff", "no @@ hunk headers found")
    
    # 3. If apply_diff returns None, it's a location/context mismatch
    if result is None:
        # Count how many hunk headers exist vs how many matched
        hunk_count = generated_diff.count("@@")
        return ("wrong_location", f"{hunk_count} hunks, none matched during apply")
    
    # 4. Check if PQC primitives are present
    if not PQC.search(generated_diff):
        return ("no_pqc_added", "diff generated but no ML-KEM/ML-DSA detected")
    
    # 5. Check for hallucinated APIs
    # Common hallucinations: functions that don't exist in liboqs/OpenSSL
    hallucinated_patterns = [
        r"\bliboqs\.\w+\(",  # liboqs.something() — should be OQS_ namespace
        r"\bOpenSSL_[a-z]+\(",  # OpenSSL_foo() — typically EVP_* or OPENSSL_* upper
        r"\bML_KEM_\d{3}\(",  # ML_KEM_768() as function call — should be OQS_KEM_alg_ml_kem_768
        r"\bOQS_\w+\(\)",  # OQS_something with no args to things that need args
    ]
    for pat in hallucinated_patterns:
        if re.search(pat, generated_diff):
            return ("hallucinated_api", f"detected: {pat}")
    
    # 6. Check if classical crypto is still referenced
    if CLASSICAL.search(generated_diff):
        # Count classical patterns that remain in the diff (in + or - lines)
        plus_lines = [l for l in generated_diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
        classical_in_additions = sum(1 for l in plus_lines if CLASSICAL.search(l))
        if classical_in_additions > 0:
            return ("incomplete_migration", f"{classical_in_additions} classical crypto refs remain in added lines")
    
    # 7. If all checks pass but it still fails, it's some other verifier issue
    return ("other", "passed all heuristic checks (may fail on actual apply or test)")


def main():
    p = Path(__file__).parent / "public_results.json"
    if not p.exists():
        print(f"[error] {p} not found", file=sys.stderr)
        sys.exit(1)
    
    results = json.loads(p.read_text())
    per_task = results.get("adapter_per_task", [])
    
    if not per_task:
        print("[error] no per_task results found", file=sys.stderr)
        sys.exit(1)
    
    failure_modes = {}
    task_modes = []
    
    for task in per_task:
        task_id = task.get("id", "unknown")
        passed = task.get("pass@1", False)
        generated = task.get("gen", "")
        
        if passed:
            mode = "passed"
            details = ""
        else:
            mode, details = categorize_failure(task_id, generated)
        
        task_modes.append({
            "id": task_id,
            "mode": mode,
            "details": details,
            "passed": passed,
            "diff_length": len(generated.splitlines()) if generated else 0,
        })
        
        failure_modes[mode] = failure_modes.get(mode, 0) + 1
    
    # Summary
    summary = {
        "total_tasks": len(per_task),
        "passed": failure_modes.get("passed", 0),
        "failed_breakdown": {k: v for k, v in sorted(failure_modes.items()) if k != "passed"},
    }
    
    # Percentages
    total_failed = summary["total_tasks"] - summary["passed"]
    if total_failed > 0:
        summary["failure_percentages"] = {
            k: f"{100.0 * v / total_failed:.1f}%"
            for k, v in sorted(summary["failed_breakdown"].items())
        }
    
    # Insights
    insights = []
    if failure_modes.get("wrong_location", 0) > total_failed * 0.3:
        insights.append("🔴 wrong_location dominates — model struggles with file structure/context lines. Fix: better retrieval of patch location (what file, what line).")
    if failure_modes.get("incomplete_migration", 0) > total_failed * 0.2:
        insights.append("🟡 incomplete_migration significant — model leaves classical crypto in place. Fix: multi-task learning to force classification of all call sites.")
    if failure_modes.get("hallucinated_api", 0) > total_failed * 0.15:
        insights.append("🟠 hallucinated_api present — model invents non-existent API calls. Fix: ground training with actual liboqs/OpenSSL API spec + constrained generation.")
    if failure_modes.get("no_pqc_added", 0) > total_failed * 0.1:
        insights.append("🟤 no_pqc_added detected — model generates syntactically correct diffs that don't migrate. Fix: ensure training data has clear PQC introduction signals.")
    
    # Output
    report = {
        "summary": summary,
        "insights": insights,
        "per_task_modes": task_modes,
    }
    
    # Print human-readable first
    print("=" * 80)
    print("FAILURE-MODE BREAKDOWN: Public Repo Tasks (19 total)")
    print("=" * 80)
    print(f"\nPassed: {summary['passed']}/19")
    print(f"Failed: {total_failed}/19")
    print("\nFailure mode distribution:")
    for mode, count in sorted(summary["failed_breakdown"].items(), key=lambda x: -x[1]):
        pct = 100.0 * count / total_failed if total_failed > 0 else 0
        print(f"  {mode:30s} {count:3d} ({pct:5.1f}%)")
    
    if insights:
        print("\nKey insights:")
        for insight in insights:
            print(f"  {insight}")
    
    print("\nPer-task breakdown:")
    for tm in sorted(task_modes, key=lambda t: (t["passed"], t["id"])):
        status = "✓" if tm["passed"] else "✗"
        print(f"  {status} {tm['id']:30s} → {tm['mode']:25s} ({tm['diff_length']:4d} lines)")
        if tm["details"]:
            print(f"      {tm['details']}")
    
    # Save JSON for writeup
    out_path = Path(__file__).parent / "public_failure_analysis.json"
    out_path.write_text(json.dumps(report, indent=2))
    print(f"\n→ detailed results saved to {out_path}")
    print("=" * 80)


if __name__ == "__main__":
    main()
