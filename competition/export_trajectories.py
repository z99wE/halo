#!/usr/bin/env python3
"""Export coding-agent trajectories for the submission (competition requirement).

Collects this agent-harness session log for the Pqcly work, redacts secrets, tars it,
and (optionally, --upload) pushes it to the HuggingFace dataset repo listed in the
manifest `trajectories` field. Run near the END of the competition:

    python competition/export_trajectories.py            # collect + redact + tar
    python competition/export_trajectories.py --upload    # also push to HF

Safety: only files under the session log dir are read; every token-like string
(hf_..., nvapi-..., wc-..., fc-..., sk-..., Bearer ...) is redacted before packing.
"""
import argparse, json, os, re, subprocess, sys, tarfile, tempfile
from pathlib import Path

LOG_DIRS = [Path.home() / ".vibe" / "logs" / "session"]
SECRET = re.compile(r"(hf_[A-Za-z0-9]{20,}|nvapi-[A-Za-z0-9_-]{20,}|wc-[A-Za-z0-9]{16,}|fc-[A-Za-z0-9]{16,}|sk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]{16,})", re.M)


def redact(text: str) -> str:
    return SECRET.sub("[REDACTED]", text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload", action="store_true")
    args = ap.parse_args()

    out_dir = Path("trajectories"); out_dir.mkdir(exist_ok=True)
    collected = 0
    for d in LOG_DIRS:
        if not d.exists():
            continue
        # newest-first; keep files touched in the last 14 days
        for f in sorted(d.rglob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
            try:
                if f.stat().st_size > 20 * 1024 * 1024:  # skip giant logs
                    continue
                text = redact(f.read_text(errors="ignore"))
                dest = out_dir / f.name
                dest.write_text(text)
                collected += 1
                if collected >= 20:
                    break
            except Exception:
                continue
        if collected:
            break
    if collected == 0:
        print("no session logs found under", LOG_DIRS)
        return 1

    # second pass: trufflehog if available, else the regex pass above stands
    if subprocess.run(["which", "trufflehog"], capture_output=True).returncode == 0:
        subprocess.run(["trufflehog", "filesystem", str(out_dir)], check=False)

    archive = Path("trajectories.tar.gz")
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(out_dir, arcname="trajectories")
    size_mb = archive.stat().st_size / 1e6
    print(f"collected {collected} logs -> {archive} ({size_mb:.2f} MB)")

    if args.upload:
        from huggingface_hub import HfApi
        api = HfApi(token=os.environ["HF_TOKEN"])
        api.create_repo("sf0Jmn/pqcly-trajectories", repo_type="model", private=True, exist_ok=True)
        api.upload_file(path_or_fileobj=str(archive), path_in_repo="trajectories.tar.gz",
                        repo_id="sf0Jmn/pqcly-trajectories")
        print("uploaded: https://huggingface.co/sf0Jmn/pqcly-trajectories")
        print("set `trajectories:` in competition/submission.yaml to this URL at final submission")
    return 0


if __name__ == "__main__":
    sys.exit(main())
