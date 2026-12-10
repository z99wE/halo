#!/usr/bin/env python3
"""Find the real PQC migration commit in each cloned repo and emit tasks.

For each repo: git log --grep for PQC keywords, pick the commit touching the
most files (the migration commit), take the changed files' contents at the
parent commit as the task input, and record repo+sha so every task is
publicly citable. Emits /tmp/pqcbench/public_repo_tasks.json in the same
{files: {...}} shape as our sealed eval (graded by the same verifier).
"""
import json, os, re, subprocess, sys

ROOT = "/tmp/pqcbench"
KEYWORDS = r"ml-?kem|ml-?dsa|slh-?dsa|dilithium|kyber|sphincs|pqc|post-?quantum|hybrid.*x25519|x25519.*hybrid"
MAX_FILE_BYTES = 150_000
MAX_FILES_PER_TASK = 6

def git(repo, *args):
    return subprocess.run(["git", "-C", f"{ROOT}/{repo}", *args],
                          capture_output=True, text=True).stdout

tasks = []
for line in open(f"{ROOT}/repos.txt"):
    name, url = line.split()
    if not os.path.isdir(f"{ROOT}/{name}"):
        continue
    log = git(name, "log", f"--grep={KEYWORDS}", "--regexp-ignore-case", "--extended-regexp",
              "--format=%H %s", "--all", "--since=2024-06-01")
    cands = [l.split(" ", 1) for l in log.splitlines() if l.strip()]
    if not cands:
        print(f"{name}: NO PQC COMMITS FOUND", flush=True)
        continue
    # rank by files touched
    strong = re.compile(r"ml-?kem|ml-?dsa|slh-?dsa|kyber|dilithium|sphincs|post-?quantum|hybrid.*(kem|x25519)|x25519.*hybrid", re.I)
    best = None
    for sha, subj in cands[:60]:
        if not strong.search(subj):
            continue
        stat = git(name, "show", "--pretty=format:", "--numstat", sha)
        n = sum(1 for l in stat.splitlines() if l.strip())
        if best is None or n > best[1]:
            best = (sha, n, subj)
    if not best:
        print(f"{name}: no STRONG pqc commit in candidates", flush=True)
        continue
    sha, nfiles, subj = best
    print(f"{name}: {sha[:12]} ({nfiles} files) {subj[:70]}", flush=True)
    stat = git(name, "show", "--pretty=format:", "--numstat", sha)
    files = {}
    for l in stat.splitlines():
        parts = l.split("\t")
        if len(parts) < 3:
            continue
        added, deleted, path = parts[0], parts[1], parts[2]
        if not re.search(r"\.(py|go|rs|java|c|h|cpp|cs|ts|js|kt|swift|scala|rb|php|sh)$", path):
            continue
        if os.path.getsize(os.devnull) and added == "-":
            continue
        try:
            content = git(name, "show", f"{sha}^:{path}")
        except Exception:
            continue
        if len(content.encode()) > MAX_FILE_BYTES or len(content) < 40:
            continue
        files[path] = content
        if len(files) >= MAX_FILES_PER_TASK:
            break
    if not files:
        print(f"{name}: no usable source files", flush=True)
        continue
    tasks.append({
        "id": f"public-{name}",
        "repo": url,
        "migration_commit": sha,
        "commit_subject": subj,
        "source": "PQCMigrate-Bench source repo (arXiv 2612.06106 Table 1)",
        "files": files,
    })

out = f"{ROOT}/public_repo_tasks.json"
json.dump(tasks, open(out, "w"), indent=1)
print(f"WROTE {len(tasks)} tasks -> {out}")
