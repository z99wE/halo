#!/usr/bin/env python3
"""Frontier zero-shot baselines on the SEALED eval sets (same tasks, same prompt,
same mechanical grader as run_eval.py) — for the 'beats frontier zero-shot' table.

Teachers (OpenAI-compatible chat APIs, keys from .env):
  - Mistral     mistral-large-latest
  - Nebius      DeepSeek-V4.1-Flash-1017 (Token Factory credits)
  - NVIDIA      nemotron-3-ultra-550b-a55b (NIM credits)
  - bynara      muse-ember-1.1-free (free lower bound; needs browser User-Agent)

Greedy (temperature 0), max_tokens 4096, plain completion (no JSON mode —
the model must emit a unified diff). Results: eval/frontier_baselines.json.

Run:  python run_frontier_baselines.py [--only mistral,nebius] [--k 1]
"""
import argparse, json, os, sys, time, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from verify_patch import grade
from kat_verify import deep_grade

HERE = Path(__file__).parent
PROMPT = "Migrate this to NIST PQC (ML-KEM-768 / ML-DSA-65 / X25519MLKEM768)."

TEACHERS = {
    "mistral": ("https://api.mistral.ai/v1/chat/completions", "mistral-large-latest", "MISTRAL_API_KEY"),
    "nebius": ("https://api.studio.nebius.com/v1/chat/completions", "deepseek-ai/DeepSeek-V4.1-Flash-1017", "NEBIUS_API_KEY"),
    "nvidia": ("https://integrate.api.nvidia.com/v1/chat/completions", "nvidia/nemotron-3-ultra-550b-a55b", "NVIDIA_API_KEY"),
    "bynara": ("https://router.bynara.id/v1/chat/completions", "muse-ember-1.1-free", "OPENAI_API_KEY"),
    # Plug a top-up key in .env and it runs with --only:
    "openai": ("https://api.openai.com/v1/chat/completions", "gpt-5.2", "OPENAI_DIRECT_API_KEY"),
    "claude": ("https://openrouter.ai/api/v1/chat/completions", "anthropic/claude-sonnet-4-5", "OPENROUTER_API_KEY"),
    "gemini": ("https://openrouter.ai/api/v1/chat/completions", "google/gemini-3-pro-preview", "OPENROUTER_API_KEY"),
    "kimi": ("https://openrouter.ai/api/v1/chat/completions", "moonshotai/kimi-k3.1-pro", "OPENROUTER_API_KEY"),
    "claude-opus": ("https://openrouter.ai/api/v1/chat/completions", "anthropic/claude-opus-5.5", "OPENROUTER_API_KEY"),
    "claude-sonnet": ("https://openrouter.ai/api/v1/chat/completions", "anthropic/claude-sonnet-5.5", "OPENROUTER_API_KEY"),
    "gpt": ("https://openrouter.ai/api/v1/chat/completions", "openai/gpt-5.6-luna", "OPENROUTER_API_KEY"),
    "inkling": ("https://openrouter.ai/api/v1/chat/completions", "thinkingmachines/inkling", "OPENROUTER_API_KEY"),
    "glm": ("https://openrouter.ai/api/v1/chat/completions", "z-ai/glm-5.4", "OPENROUTER_API_KEY"),
}


def build_user(task):
    parts = []
    for fname, code in task["files"].items():
        parts.append(f"{PROMPT}\nFile: {fname}\n\n{code}")
    return "\n\n".join(parts)


SYSTEM = ("You are a cryptography migration engineer. Rewrite the given code to NIST post-quantum "
          "cryptography: replace RSA/ECDSA/ECDH/DH with ML-KEM-768 (kem), ML-DSA-65 (signatures) or "
          "X25519MLKEM768 (hybrid key agreement). Output ONLY a unified diff. No prose, no markdown fences.")


def passed(task, diff):
    g = grade(task, diff)
    if not g.get("pass"):
        return False
    d = deep_grade(task["files"], diff)
    return bool(d.get("has_pqc") and d.get("cbom_complete") and d.get("no_secret_dependent_branch"))


def once(base_url, model, key, user, temp=0.0, max_tokens=4096, retries=3):
    last = None
    for i in range(retries):
        try:
            payload = {"model": model,
                       "messages": [{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": user}],
                       "temperature": temp, "max_tokens": max_tokens}
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            if "bynara" in base_url:
                headers["User-Agent"] = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            req = urllib.request.Request(base_url, data=json.dumps(payload).encode(), headers=headers)
            with urllib.request.urlopen(req, timeout=300) as r:
                content = json.load(r)["choices"][0]["message"]["content"]
            if isinstance(content, list):
                content = "\n".join(b.get("text", "") for b in content
                                    if isinstance(b, dict) and b.get("type") == "text")
            if not content or not content.strip():
                raise ValueError("empty completion")
            return content
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(5 * (i + 1))
    print(f"    ! request failed after {retries} tries: {last}", flush=True)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma list of teachers (default: all with keys)")
    ap.add_argument("--k", type=int, default=1, help="samples per task (pass@k)")
    args = ap.parse_args()

    tasks = []
    for f in ("held_out_tasks.json", "wild_eval_tasks.json"):
        tasks.extend(json.loads((HERE / f).read_text()))
    print(f"{len(tasks)} sealed tasks; k={args.k}")

    only = [t.strip() for t in args.only.split(",") if t.strip()]
    out_path = HERE / "frontier_baselines.json"
    results = json.loads(out_path.read_text()) if out_path.exists() else {}

    for name in (only or list(TEACHERS)):
        base_url, model, env_var = TEACHERS[name]
        key = os.environ.get(env_var, "")
        if not key:
            print(f"- {name}: no {env_var}, skipped")
            continue
        if name in results and len(results[name].get("passes", [])) == len(tasks) * args.k:
            print(f"- {name}: already done, skipped")
            continue
        passes, details = [], []
        for i, t in enumerate(tasks):
            ok_any = False
            for s in range(args.k):
                txt = once(base_url, model, key, build_user(t), temp=(0.0 if args.k == 1 else 0.7))
                if txt is None:
                    details.append({"id": t["id"], "sample": s, "error": "request_failed"})
                    continue
                ok = passed(t, txt)
                ok_any = ok_any or ok
                details.append({"id": t["id"], "sample": s, "pass": ok})
            passes.append(ok_any)
            print(f"  [{name}] {i+1}/{len(tasks)} {t['id']}: {'PASS' if ok_any else 'fail'}", flush=True)
        rate = sum(passes) / max(1, len(passes))
        results[name] = {"model": model, "k": args.k, "pass@k": round(rate, 4),
                         "n": len(tasks), "passes": passes, "details": details}
        out_path.write_text(json.dumps(results, indent=2))
        print(f"== {name} ({model}) pass@{args.k}: {rate:.1%} on {len(tasks)} tasks — saved", flush=True)

    print(json.dumps({k: {kk: v[kk] for kk in ("model", "pass@k", "n")} for k, v in results.items()}, indent=2))


if __name__ == "__main__":
    main()
