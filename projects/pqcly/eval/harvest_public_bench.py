#!/usr/bin/env python3
"""Harvest up to N strong PQC migration commits per repo -> tasks v2 (~20)."""
import json, os, re, subprocess

ROOT = "/tmp/pqcbench"
KEYWORDS = r"ml-?kem|ml-?dsa|slh-?dsa|dilithium|kyber|sphincs|post-?quantum|hybrid"
MAX_FILE_BYTES = 150_000
MAX_FILES_PER_TASK = 6
PER_REPO = 2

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
    strong = re.compile(r"ml-?kem|ml-?dsa|slh-?dsa|kyber|dilithium|sphincs|post-?quantum|hybrid", re.I)
    scored = []
    for sha, subj in cands[:80]:
        if not strong.search(subj):
            continue
        stat = git(name, "show", "--pretty=format:", "--numstat", sha)
        n = sum(1 for l in stat.splitlines() if l.strip())
        if n >= 2:
            scored.append((n, sha, subj))
    scored.sort(reverse=True)
    picked = []
    for n, sha, subj in scored:
        if any(sha.startswith(p[:12]) for p, _, _ in picked):
            continue
        picked.append((sha, n, subj))
        if len(picked) >= PER_REPO:
            break
    if not picked:
        print(f"{name}: NO strong commit", flush=True)
        continue
    for sha, n, subj in picked:
        stat = git(name, "show", "--pretty=format:", "--numstat", sha)
        files = {}
        for l in stat.splitlines():
            parts = l.split("\t")
            if len(parts) < 3:
                continue
            added, path = parts[0], parts[2]
            if not re.search(r"\.(py|go|rs|java|c|h|cpp|cc|cs|ts|js|kt|swift|scala|rb|php|sh)$", path):
                continue
            if added == "-":
                continue
            content = git(name, "show", f"{sha}^:{path}")
            if len(content.encode()) > MAX_FILE_BYTES or len(content) < 40:
                continue
            files[path] = content
            if len(files) >= MAX_FILES_PER_TASK:
                break
        if not files:
            continue
        tid = f"public-{name}" if len([t for t in tasks if t['repo']==url]) == 0 else f"public-{name}-{len([t for t in tasks if t['repo']==url])+1}"
        tasks.append({
            "id": tid, "repo": url, "migration_commit": sha, "commit_subject": subj,
            "source": "PQCMigrate-Bench source repo (arXiv 2612.06106 Table 1)",
            "paper_task": subj[:80], "files": files,
        })
        print(f"{tid}: {sha[:12]} ({len(files)} files) {subj[:60]}", flush=True)

json.dump(tasks, open(f"{ROOT}/public_repo_tasks_v2.json", "w"), indent=1)
print(f"WROTE {len(tasks)} tasks")
