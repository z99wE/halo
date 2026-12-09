#!/usr/bin/env python3
"""Generate (classical code -> PQC patch) SFT pairs with the Mistral teacher, grounded in
collected NIST docs, mechanically pre-filtered, LLM-judged, parallel (8 workers).
Output: data/processed/migration_pairs.jsonl, then pushed to HF as sf0Jmn/pqcly-sft.
Run: python data/generate_migration_pairs.py --count 600
"""
import json, os, random, re, sys, itertools, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "eval"))
import verify_patch as vp

TEACHER = """You are a post-quantum migration agent. Rewrite the CLASSICAL code to use NIST PQC only:
ML-KEM-768 for key encapsulation (FIPS 203, liboqs: OQS_KEM_ml_kem_768), ML-DSA-65 for signatures
(FIPS 204, OQS_SIG_ml_dsa_65), X25519MLKEM768 hybrid for TLS key exchange (RFC 9370).
Output a unified diff against the original. Never invent API names. Use only APIs in the REFERENCE docs."""

FILTER = """Judge this migration pair. JSON {"keep": bool, "reason": str}. Keep only if the patch
removes all RSA/ECC primitives, uses real ML-KEM/ML-DSA/hybrid APIs from the reference, keeps
KEM/SIG roles correct, and is a valid minimal diff."""

NVIDIA_BASE = "https://integrate.api.nvidia.com/v1/chat/completions"
NVIDIA_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
NVIDIA_JUDGE = "z-ai/glm-5.3-flash"
LANGS = ["Python (cryptography lib)", "Python (pyca/pycryptodome)", "Go (crypto/* stdlib)", "JavaScript (node:crypto)", "TypeScript (jose)", "Rust (rsa crate)", "Java (JCA)", "C (OpenSSL EVP)", "C# (BouncyCastle)", "PHP (openssl ext)", "Ruby (openssl gem)", "Swift (CryptoKit)"]
PRIMS = ["RSA-2048 keygen + PKCS#1 v1.5 encrypt", "RSA-4096 OAEP encrypt/decrypt", "ECDSA P-256 sign/verify", "ECDSA P-384 sign/verify", "JWT RS256 sign or verify", "X25519 key agreement", "ECDH P-256 key exchange", "Diffie-Hellman 2048 MODP", "RSA TLS certificate + handshake", "ssh-rsa host key verification", "RSA-signed webhook verification", "RSA key wrap for file encryption"]
CTX = ["in a web backend auth flow", "in a CLI tool", "in an embedded/IoT device", "in a mobile app", "in a banking microservice", "in a healthcare records API", "in a CI/CD signing step", "in a K8s TLS secret", "in an email gateway", "in a payment processor", "in an IoT OTA update path", "in a VPN tunnel setup"]
def snippet_pool(n, seed=7):
    import random, itertools
    r = random.Random(seed)
    pool, seen = [], set()
    combos = list(itertools.product(LANGS, PRIMS, CTX))
    r.shuffle(combos)
    while len(pool) < min(n, len(combos) * 3):
        for (l, p_, c) in combos:
            key = (l, p_, c)
            if key in seen: continue
            seen.add(key)
            pool.append(f"{l}: {p_}, {c}")
            if len(pool) >= min(n, len(combos) * 3): break
        break
    # add randomized variants for scale beyond the cross-product
    while len(pool) < n:
        l, p_, c = combos[r.randrange(len(combos))]
        extra = r.choice(["session keys", "key rotation", "backup encryption", "audit log signing", "API token signing", "secure channel handshake", "device pairing", "envelope encryption"])
        pool.append(f"{l}: {p_} for {extra}, {c}")
    return pool


NEBIUS_BASE = "https://api.studio.nebius.com/v1/chat/completions"
NEBIUS_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def _nvidia_once(key, system, user, temp=0.4, model=NVIDIA_MODEL):
    import urllib.request
    req = urllib.request.Request(NVIDIA_BASE,
        data=json.dumps({"model": model,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def _nebius_once(key, system, user, temp=0.4):
    import urllib.request
    req = urllib.request.Request(NEBIUS_BASE,
        data=json.dumps({"model": NEBIUS_MODEL,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def _mistral_once(key, system, user, temp=0.4):
    import urllib.request
    req = urllib.request.Request("https://api.mistral.ai/v1/chat/completions",
        data=json.dumps({"model": "mistral-large-latest",
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp, "response_format": {"type": "json_object"}}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):  # thinking + text blocks
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


FIREWORKS_BASE = "https://api.fireworks.ai/inference/v1/chat/completions"
FIREWORKS_MODEL = os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/glm-5p3")


def _fireworks_once(key, system, user, temp=0.4, model=None):
    import urllib.request
    req = urllib.request.Request(FIREWORKS_BASE,
        data=json.dumps({"model": model or FIREWORKS_MODEL,
                         "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                         "temperature": temp,
                         "response_format": {"type": "json_object"}}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.load(r)["choices"][0]["message"]["content"]
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


OPENROUTER_BASE = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.environ.get("OPENROUTER_MODEL", "google/gemini-3.0-flash")


def _openrouter_once(key, system, user, temp=0.4, model=None, json_mode=True):
    import urllib.request
    payload = {"model": model or OPENROUTER_MODEL,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "temperature": temp}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(OPENROUTER_BASE, data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "HTTP-Referer": "https://github.com/z99wE/halo-private", "X-Title": "pqcly"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            content = json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        if e.code == 400 and json_mode:  # some models lack JSON mode
            return _openrouter_once(key, system, user, temp, model, json_mode=False)
        raise
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


BYNARA_BASE = "https://router.bynara.id/v1/chat/completions"
BYNARA_MODEL = os.environ.get("BYNARA_MODEL", "muse-ember-1.1-free")
BYNARA_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
             "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36")  # WAF requires browser UA


def _bynara_once(key, system, user, temp=0.4, model=None):
    import urllib.request
    payload = {"model": model or BYNARA_MODEL,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "temperature": temp}
    try:
        payload["response_format"] = {"type": "json_object"}
    except Exception:
        pass
    req = urllib.request.Request(BYNARA_BASE, data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": BYNARA_UA})
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            content = json.load(r)["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as e:
        if e.code == 400:  # some models lack JSON mode
            del payload["response_format"]
            req = urllib.request.Request(BYNARA_BASE, data=json.dumps(payload).encode(),
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                         "User-Agent": BYNARA_UA})
            with urllib.request.urlopen(req, timeout=240) as r:
                content = json.load(r)["choices"][0]["message"]["content"]
        else:
            raise
    if isinstance(content, list):
        return "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
    return content


def mistral(key, system, user, temp=0.4, retries=4):
    import time
    for attempt in range(retries):
        try:
            return _mistral_once(key, system, user, temp)
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))


def extract_json(t):
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0)) if m else {}


GROUNDED_TEACHER = (
    "You are a post-quantum cryptography migration engineer. Given a short task "
    "description (language, classical primitive, deployment context), first WRITE a "
    "small realistic classical-crypto source file (15-40 lines, with a plausible "
    "filename, imports, and usage) that uses ONLY the classical primitive, then "
    "produce the FULL MIGRATED VERSION of that file using NIST PQC only "
    "(ML-KEM-768 / ML-DSA-65 / X25519MLKEM768, FIPS 203/204, RFC 9370 hybrid where "
    "a KEM is needed). The migrated file must contain ZERO classical crypto: no "
    "RSA/ECDSA/DH/X25519 imports, calls, variable names, or comments. Reply with "
    'ONLY JSON: {"filename": "<name>", "classical": "<full original file>", '
    '"patched": "<full migrated file>"}')


def strip_fences(t: str) -> str:
    """Remove markdown code fences a teacher may wrap file contents in."""
    t = t.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9+#.]*\n", "", t)
        if t.endswith("```"):
            t = t[:-3]
    return t.strip() + "\n"


def synth_diff(fname: str, classical: str, patched: str) -> str:
    """Build a canonical unified diff (always applies by construction)."""
    import difflib
    return "\n".join(difflib.unified_diff(
        classical.splitlines(), patched.splitlines(),
        fromfile=f"a/{fname}", tofile=f"b/{fname}", lineterm="")) + "\n"


def patch_is_clean(diff: str) -> bool:
    added = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    return bool(re.search(r"ml_kem_768|ML-KEM-768|ml_dsa_65|ML-DSA-65|X25519MLKEM768", added, re.I)) and \
           not re.search(r"\bRSA\b|ECDSA|secp256r1|X25519(?!MLKEM768)|DH_", added)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=600)
    ap.add_argument("--append", action="store_true", help="append to the dataset instead of overwriting")
    ap.add_argument("--out", default="data/processed/migration_pairs.jsonl")
    ap.add_argument("--teacher", choices=["mistral", "nebius", "nvidia", "fireworks", "openrouter", "bynara"], default="nvidia")
    ap.add_argument("--judge", choices=["mistral", "nebius", "nvidia", "fireworks"], default="nvidia",
                    help="judge teacher for bulk runs; mistral reserved for spot-checks")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--temp", type=float, default=0.4, help="teacher sampling temperature (re-passes at higher temp add diversity)")
    ap.add_argument("--real", action="store_true",
                    help="input side comes from real-world snippets collected via Linkup (data/processed/real_snippets.jsonl); teacher writes only the migration")
    ap.add_argument("--snippets", default="data/processed/real_snippets.jsonl")
    ap.add_argument("--grounded", action="store_true",
                    help="teacher also writes the classical file; pair kept ONLY if the diff mechanically applies and passes the grader")
    args = ap.parse_args()
    key = os.environ.get("MISTRAL_API_KEY", "")
    nkey = os.environ.get("NEBIUS_API_KEY", "")
    vkey = os.environ.get("NVIDIA_API_KEY", "")
    fwkey = os.environ.get("FIREWORKS_API_KEY", "")
    orkey = os.environ.get("OPENROUTER_API_KEY", "")
    bnkey = os.environ.get("OPENAI_API_KEY", "")  # bynara router key
    import time as _t
    def _retry(fn, *a, **kw):
        for attempt in range(5):
            try:
                return fn(*a, **kw)
            except Exception:
                if attempt == 4: raise
                _t.sleep(6 * (attempt + 1) + random.uniform(0, 2))  # jitter: avoid thundering herd
    if args.teacher == "mistral":
        gen_fn = lambda sys_, usr_: _retry(mistral, key, sys_, usr_, args.temp)
    elif args.teacher == "nebius":
        gen_fn = lambda sys_, usr_: _retry(_nebius_once, nkey, sys_, usr_, args.temp)
    elif args.teacher == "fireworks":
        gen_fn = lambda sys_, usr_: _retry(_fireworks_once, fwkey, sys_, usr_, args.temp)
    elif args.teacher == "openrouter":
        gen_fn = lambda sys_, usr_: _retry(_openrouter_once, orkey, sys_, usr_, args.temp)
    elif args.teacher == "bynara":
        gen_fn = lambda sys_, usr_: _retry(_bynara_once, bnkey, sys_, usr_, args.temp)
    else:
        gen_fn = lambda sys_, usr_: _retry(_nvidia_once, vkey, sys_, usr_, args.temp)
    if args.judge == "mistral":
        judge_fn = lambda sys_, usr_: _retry(mistral, key, sys_, usr_, 0.0)
    elif args.judge == "nebius":
        judge_fn = lambda sys_, usr_: _retry(_nebius_once, nkey, sys_, usr_, 0.0)
    elif args.judge == "fireworks":
        judge_fn = lambda sys_, usr_: _retry(_fireworks_once, fwkey, sys_, usr_, 0.0)
    else:
        judge_fn = lambda sys_, usr_: _retry(_nvidia_once, vkey, sys_, usr_, 0.0, NVIDIA_JUDGE)

    docs = ""
    for raw in ["data/raw/pqc_docs.jsonl", "data/raw/pqc_usage_docs.jsonl"]:
        p = Path(raw)
        if p.exists():
            docs += "\n\n".join(json.loads(l)["text"][:1500] for l in p.open())[:12000]

    out = Path(args.out)
    repair_log = out.parent / (out.stem + "_repairs.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = threading.Lock()
    kept = 0
    f = out.open("a" if args.append else "w")
    seen_users = set()
    if args.append and out.exists():
        for l in out.open():
            try:
                seen_users.add(hash(json.loads(l)["messages"][0]["content"]))
            except Exception:
                pass

    def work(item):
        try:
            if args.real:
                snippet, classical = item  # (task-desc, real code)
                prompt = (f"REFERENCE DOCS:\n{docs[:6000]}\n\nREAL CODE TO MIGRATE ({snippet}):\n{classical}\n\n"
                          "Write the full migrated file. Output JSON only.")
                gen = extract_json(gen_fn(GROUNDED_TEACHER, prompt))
                if not isinstance(gen, dict):
                    return None
                ext = {"Python": "py", "Go": "go", "JavaScript": "js", "TypeScript": "ts", "Java": "java",
                       "C": "c", "C#": "cs", "Rust": "rs", "PHP": "php", "Ruby": "rb", "Swift": "swift",
                       "Kotlin": "kt", "Django": "py", "TLS": "conf", "JWT": "py", "SSH": "py"}.get(snippet.split()[0], "py")
                fname = (gen.get("filename") or f"classical.{ext}").split("/")[-1].strip()
                patched_file = gen.get("patched", "")
                if not isinstance(patched_file, str) or len(patched_file) < 40:
                    return None
                patched_file = strip_fences(patched_file)
                if patched_file == classical:
                    return None
                g = vp.grade({"id": snippet, "files": {fname: classical}},
                             synth_diff(fname, classical, patched_file))
                if not (g.get("pass") and g.get("has_pqc") and g.get("no_classical")):
                    return None
                diff = synth_diff(fname, classical, patched_file)
                user = ("Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).\n"
                        f"File: {fname}\n\n{classical}")
                return {"messages": [{"role": "user", "content": user},
                                     {"role": "assistant", "content": diff}]}
            if args.grounded:
                snippet = item  # task description string
                prompt = (f"REFERENCE DOCS:\n{docs[:6000]}\n\nTASK:\n{snippet}\n\n"
                          "Write the classical file, then the full migrated file. Output JSON only.")
                gen, classical, fname = extract_json(gen_fn(GROUNDED_TEACHER, prompt)), None, None
                for attempt in range(3):  # self-repair: verifier feedback to the teacher
                    if not isinstance(gen, dict):
                        break
                    if classical is None:
                        fname = gen.get("filename", "")
                        classical = gen.get("classical", "")
                        if not (isinstance(fname, str) and isinstance(classical, str)):
                            break
                        fname = fname.split("/")[-1].strip() or "app.py"
                        classical = strip_fences(classical)
                        if len(classical) < 40:
                            break
                    patched_file = gen.get("patched", gen.get("diff", ""))
                    if not isinstance(patched_file, str) or len(patched_file) < 40:
                        break
                    patched_file = strip_fences(patched_file)
                    if patched_file == classical:
                        break
                    # MECHANICAL GATE on the migrated file, then a canonical diff
                    g = vp.grade({"id": snippet, "files": {fname: classical}},
                                 synth_diff(fname, classical, patched_file))
                    if g.get("pass") and g.get("has_pqc") and g.get("no_classical"):
                        diff = synth_diff(fname, classical, patched_file)
                        user = ("Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768).\n"
                                f"File: {fname}\n\n{classical}")
                        try:
                            with open(repair_log, "a") as rf:
                                rf.write(json.dumps({"task": snippet, "repaired": attempt > 0,
                                                     "fname": fname, "classical": classical[:8000],
                                                     "patch": patched_file[:8000],
                                                     "turns": attempt + 2}) + "\n")
                        except Exception:
                            pass
                        return {"messages": [{"role": "user", "content": user},
                                             {"role": "assistant", "content": diff}]}
                    residue = [m.group(0) for m in vp.CLASSICAL.finditer(patched_file)][:8]
                    fb = "classical residue found: " + (", ".join(residue) if residue else "none") \
                        + f"; has_pqc={g.get('has_pqc')}"
                    print(f"[repair {attempt + 1}/3] gate failed ({fb}) for: {snippet[:60]}", flush=True)
                    try:
                        with open(repair_log, "a") as rf:
                            rf.write(json.dumps({"task": snippet, "failed_patch": patched_file[:8000],
                                                 "feedback": fb, "attempt": attempt + 1}) + "\n")
                    except Exception:
                        pass
                    prompt = (f"Your migrated file was REJECTED. Grader: {fb}.\n"
                              f"Original file ({fname}):\n{classical}\n\nYour migrated file:\n{patched_file}\n\n"
                              "Write a corrected FULL migrated file with no classical crypto anywhere "
                              "(imports, calls, names, comments) that still keeps the same public API. "
                              'Output JSON: {"patched": "<full corrected file>"}')
                    gen = extract_json(gen_fn(GROUNDED_TEACHER, prompt))
                return None
            prompt = f"REFERENCE DOCS:\n{docs[:6000]}\n\nCLASSICAL CODE:\n{snippet}\n\nOutput JSON: {{\"diff\": \"<unified diff>\"}}"
            gen = extract_json(gen_fn(TEACHER, prompt))
            diff = gen.get("diff", "")
            if not isinstance(diff, str): return None
            if not diff.startswith("---") and "+++" not in diff: return None
            if not patch_is_clean(diff): return None
            verdict = extract_json(judge_fn(FILTER, json.dumps({"diff": diff, "reference": docs[:4000]})))
            if not verdict.get("keep"): return None
            return {"messages": [
                {"role": "user", "content": f"Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768):\n{snippet}"},
                {"role": "assistant", "content": diff}]}
        except Exception as e:
            print(f"[gen] {e}", file=sys.stderr, flush=True)
            return None

    try:
        if args.real:
            import random as _r
            items = []
            for l in open(args.snippets):
                try:
                    d = json.loads(l)
                    items.append((f"{d['lang']}: {d['prim']} (real-world code, source: {d['source_url']})", d["code"]))
                except Exception:
                    pass
            _r.Random(11).shuffle(items)
            items = items[:args.count]
            work_items = items
        else:
            work_items = snippet_pool(args.count)
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            for row in ex.map(work, work_items):
                if row is None:
                    continue
                with lock:
                    if hash(row["messages"][0]["content"]) in seen_users:
                        continue
                    seen_users.add(hash(row["messages"][0]["content"]))
                    f.write(json.dumps(row) + "\n")
                    f.flush()
                    kept += 1
                    print(f"[{kept}] kept", flush=True)
    finally:
        f.close()
    print(f"wrote {kept} pairs")

    from datasets import Dataset, DatasetDict
    # merge ALL processed files (full-pair hash dedupe) before pushing
    rows, seen = [], set()
    for jf in sorted(Path("data/processed").glob("*.jsonl")):
        for l in jf.open():
            try:
                d = json.loads(l)
                h = hash(json.dumps(d["messages"], sort_keys=True))
                if h in seen:
                    continue
                seen.add(h)
                rows.append(d)
            except Exception:
                pass
    random.Random(42).shuffle(rows)
    n = max(1, int(len(rows) * 0.02))
    DatasetDict({"train": Dataset.from_list(rows[n:]), "test": Dataset.from_list(rows[:n])}
                ).push_to_hub("sf0Jmn/pqcly-sft", private=True)
    print("pushed sf0Jmn/pqcly-sft (make PUBLIC at final submission)")


if __name__ == "__main__":
    main()
