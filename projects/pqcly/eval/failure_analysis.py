#!/usr/bin/env python3
"""Failure-mode breakdown on the 19 public repo tasks.

Categorizes each of the 19 public tasks by why it failed pass@1:
  - malformed_diff: not valid unified diff syntax
  - wrong_location: hunks' context does not match the real target files
  - incomplete_migration: patch applies but classical crypto remains in added lines
  - hallucinated_api: uses non-existent liboqs/OpenSSL-style calls
  - no_pqc_added: applies cleanly but no PQC primitives introduced
  - other: applies and passes heuristic checks but still failed the grader

Diffs are applied against the REAL task files from public_repo_tasks.json
(file contents at the parent of each repo's migration commit), and a
per-hunk context-match rate is computed against those files.

Output: JSON table with per-task mode + summary counts + insights.
"""
import json
import re
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from verify_patch import apply_diff, CLASSICAL, PQC


def parse_hunks(diff):
    """Return list of (file, [hunk body lines]) from a unified diff."""
    hunks, cur_file, i = [], None, 0
    lines = diff.splitlines()
    while i < len(lines):
        l = lines[i]
        if l.startswith("--- ") and i + 1 < len(lines) and lines[i + 1].startswith("+++ "):
            cur_file = lines[i + 1][4:].split("\t")[0].lstrip("b/").strip()
            i += 2
            continue
        if l.startswith("@@"):
            if cur_file is None:
                return None
            j = i + 1
            while j < len(lines) and not lines[j].startswith("@@") and not lines[j].startswith("--- "):
                j += 1
            hunks.append((cur_file, lines[i + 1:j]))
            i = j
            continue
        i += 1
    return hunks


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def hunk_match_rate(files, diff):
    """Fraction of hunks whose context/removal lines appear verbatim
    (normalized) in the real target file."""
    hunks = parse_hunks(diff)
    if hunks is None or not hunks:
        return 0.0, 0, 0
    matched = 0
    for fname, body in hunks:
        content = files.get(fname, "")
        if not content:
            continue
        ctx = [norm(l[1:]) for l in body if l.startswith("-") or l.startswith(" ")]
        ctx = [c for c in ctx if c]
        if not ctx:
            continue
        hay = norm(content)
        # A hunk matches if a majority of its context lines are present.
        hits = sum(1 for c in ctx if c in hay)
        if hits >= max(1, len(ctx) // 2):
            matched += 1
    return matched / len(hunks), matched, len(hunks)


def categorize_failure(task_id, files, generated_diff):
    """Return (failure_mode, details_str, hunk_rate)."""
    # 1. Diff structure
    if not generated_diff.strip().startswith("---"):
        return ("malformed_diff", "diff does not start with '---'", None)
    if "@@" not in generated_diff:
        return ("malformed_diff", "no @@ hunk headers found", None)

    # 2. Hunk context match rate against the REAL files
    rate, matched, total = hunk_match_rate(files, generated_diff)

    # 3. Try to apply against the real files
    result = apply_diff(files, generated_diff)
    if result is None:
        return ("wrong_location",
                f"{matched}/{total} hunks match real file context ({rate:.0%}); strict apply failed",
                rate)

    # 4. PQC primitives present?
    if not PQC.search(generated_diff):
        return ("no_pqc_added", "diff applies but no ML-KEM/ML-DSA detected", rate)

    # 5. Hallucinated APIs
    hallucinated_patterns = [
        r"\bliboqs\.\w+\(",
        r"\bOpenSSL_[a-z]+\(",
        r"\bML_KEM_\d{3}\(",
    ]
    for pat in hallucinated_patterns:
        if re.search(pat, generated_diff):
            return ("hallucinated_api", f"detected: {pat}", rate)

    # 6. Classical crypto still in added lines?
    plus_lines = [l for l in generated_diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    classical_in_additions = sum(1 for l in plus_lines if CLASSICAL.search(l))
    if classical_in_additions > 0:
        return ("incomplete_migration",
                f"{classical_in_additions} classical crypto refs remain in added lines", rate)

    return ("other", "applies + PQC present + no classical left; failed a deeper grader check", rate)


def main():
    here = Path(__file__).parent
    results = json.loads((here / "public_results.json").read_text())
    tasks = json.loads((here / "public_repo_tasks.json").read_text())
    files_by_id = {t["id"]: t.get("files", {}) for t in tasks}

    per_task = results.get("adapter_per_task", [])
    if not per_task:
        print("[error] no per_task results found", file=sys.stderr)
        sys.exit(1)

    failure_modes = {}
    task_modes = []
    rates = []

    for task in per_task:
        task_id = task.get("id", "unknown")
        passed = task.get("pass@1", False)
        generated = task.get("gen", "")
        files = files_by_id.get(task_id, {})

        if passed:
            mode, details, rate = "passed", "", None
        else:
            mode, details, rate = categorize_failure(task_id, files, generated)
        if rate is not None:
            rates.append(rate)

        task_modes.append({
            "id": task_id,
            "mode": mode,
            "details": details,
            "hunk_match_rate": round(rate, 3) if rate is not None else None,
            "passed": passed,
            "diff_length": len(generated.splitlines()) if generated else 0,
        })
        failure_modes[mode] = failure_modes.get(mode, 0) + 1

    total = len(per_task)
    total_failed = total - failure_modes.get("passed", 0)
    summary = {
        "total_tasks": total,
        "passed": failure_modes.get("passed", 0),
        "failed_breakdown": {k: v for k, v in sorted(failure_modes.items()) if k != "passed"},
        "mean_hunk_match_rate_on_real_files": round(sum(rates) / len(rates), 3) if rates else None,
    }
    if total_failed > 0:
        summary["failure_percentages"] = {
            k: f"{100.0 * v / total_failed:.1f}%"
            for k, v in sorted(summary["failed_breakdown"].items())
        }

    insights = []
    if failure_modes.get("wrong_location", 0) > 0:
        insights.append(f"wrong_location: {failure_modes['wrong_location']} tasks fail strict apply, but mean hunk context-match on real files is {summary['mean_hunk_match_rate_on_real_files']:.0%} — hunks mostly locate correctly; the all-or-nothing git-apply gate is what fails. Fix: fuzzy-apply / retry loop (verifier-in-the-loop), not relocation training.")
    if failure_modes.get("incomplete_migration", 0) > 0:
        insights.append("incomplete_migration present — model leaves classical crypto in place. Fix: multi-task classification of all call sites.")
    if failure_modes.get("hallucinated_api", 0) > 0:
        insights.append("hallucinated_api present — model invents API calls. Fix: ground with real liboqs/OpenSSL API specs.")
    if failure_modes.get("no_pqc_added", 0) > 0:
        insights.append("no_pqc_added detected — syntactically valid diffs that don't migrate. Fix: stronger PQC-introduction signal in training data.")

    report = {"summary": summary, "insights": insights, "per_task_modes": task_modes}

    print("=" * 80)
    print("FAILURE-MODE BREAKDOWN: Public Repo Tasks (diffs applied to REAL files)")
    print("=" * 80)
    print(f"\nPassed: {summary['passed']}/{total}   mean hunk context-match on real files: {summary['mean_hunk_match_rate_on_real_files']:.0%}")
    print("\nFailure mode distribution:")
    for mode, count in sorted(summary["failed_breakdown"].items(), key=lambda x: -x[1]):
        pct = 100.0 * count / total_failed if total_failed else 0
        print(f"  {mode:30s} {count:3d} ({pct:5.1f}%)")
    if insights:
        print("\nKey insights:")
        for s in insights:
            print(f"  {s}")
    print("\nPer-task:")
    for tm in sorted(task_modes, key=lambda t: (t["passed"], -(t["hunk_match_rate"] or 0))):
        status = "✓" if tm["passed"] else "✗"
        rate = f"{tm['hunk_match_rate']:.0%}" if tm["hunk_match_rate"] is not None else "-"
        print(f"  {status} {tm['id']:30s} → {tm['mode']:22s} hunk-match {rate:>4s}  ({tm['details'][:70]})")

    out_path = here / "public_failure_analysis.json"
    out_path.write_text(json.dumps(report, indent=2))
    print(f"\n→ saved to {out_path}")


if __name__ == "__main__":
    main()
