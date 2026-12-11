#!/usr/bin/env python3
"""Harvest PQCImplement-Bench (arXiv 2612.03088) proxy tasks from its named repos/PRs."""
import json, re, subprocess

ROOT = "/tmp/pqcbench"
MAX_FILE_BYTES = 150_000
MAX_FILES = 6

def git(repo, *args):
    return subprocess.run(["git", "-C", f"{ROOT}/{repo}", *args], capture_output=True, text=True).stdout

# (repo, url, [commit shas], tag)
TARGETS = [
    ("openssl", "https://github.com/openssl/openssl.git", ["0575755e", "1c2ac86"], "PQCImplement-Bench OpenSSL#26715 (ML-DSA/ML-KEM halves)"),
    ("openjdk", "https://github.com/openjdk/jdk.git", ["8b98f958", "13987b42"], "PQCImplement-Bench OpenJDK#21364/#21478"),
    ("circl", "https://github.com/cloudflare/circl.git", None, "PQCImplement-Bench CIRCL#470"),
    ("liboqs", "https://github.com/open-quantum-safe/liboqs.git", None, "PQCImplement-Bench liboqs#1919"),
    ("vlang", "https://github.com/vlang/v.git", None, "PQCImplement-Bench V#26711"),
]
KW = r"ml-?kem|ml-?dsa|slh-?dsa|fips ?20[345]|post-?quantum|pqc"

def files_at(repo, sha):
    stat = git(repo, "show", "--pretty=format:", "--numstat", sha)
    files = {}
    for l in stat.splitlines():
        p = l.split("\t")
        if len(p) < 3: continue
        if not re.search(r"\.(py|go|rs|java|c|h|cpp|cs|ts|js|v|scala|pas|d)$", p[2]): continue
        if p[0] == "-": continue
        c = git(repo, "show", f"{sha}^:{p[2]}")
        if 40 <= len(c.encode()) <= MAX_FILE_BYTES:
            files[p[2]] = c
        if len(files) >= MAX_FILES: break
    return files

tasks = []
for repo, url, shas, tag in TARGETS:
    if shas:
        for sha in shas:
            full = git(repo, "rev-parse", sha)
            full = full.strip()
            if not full: 
                print(repo, sha, "not found"); continue
            subj = git(repo, "log", "-1", "--format=%s", full).strip()
            files = files_at(repo, full)
            if files:
                tasks.append({"id": f"impl-{repo}-{sha[:8]}", "repo": url, "migration_commit": full,
                              "commit_subject": subj, "source": f"PQCImplement-Bench source (arXiv 2612.03088) — {tag}",
                              "files": files})
                print(f"impl-{repo}-{sha[:8]}: {len(files)} files | {subj[:60]}", flush=True)
    else:
        log = git(repo, "log", f"--grep={KW}", "--regexp-ignore-case", "--extended-regexp",
                  "--format=%H %s", "--all", "--since=2025-01-01")
        cands = [l.split(" ", 1) for l in log.splitlines() if l.strip()][:40]
        strong = re.compile(KW, re.I)
        best = None
        for sha, subj in cands:
            if not strong.search(subj): continue
            stat = git(repo, "show", "--pretty=format:", "--numstat", sha)
            n = sum(1 for l in stat.splitlines() if l.strip())
            if best is None or n > best[1]: best = (sha, n, subj)
        if best:
            sha, n, subj = best
            files = files_at(repo, sha)
            if files:
                tasks.append({"id": f"impl-{repo}", "repo": url, "migration_commit": sha,
                              "commit_subject": subj, "source": f"PQCImplement-Bench source (arXiv 2612.03088) — {tag}",
                              "files": files})
                print(f"impl-{repo}: {sha[:12]} ({len(files)} files) {subj[:60]}", flush=True)

json.dump(tasks, open(f"{ROOT}/impl_tasks.json", "w"), indent=1)
print("WROTE", len(tasks), "impl tasks")
