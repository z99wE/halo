#!/usr/bin/env python3
"""Gradio demo for the writeup/X post: pick a classical snippet (or paste one),
the model emits a PQC migration patch, and the MECHANICAL grader shows PASS/FAIL live.
Host free on a HuggingFace Space (ZeroGPU). Not the judged eval — eval is eval/run_eval.py.
Run: python demo/app.py
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "eval"))
from verify_patch import grade

SAMPLES = {
    "RSA-2048 keygen": "from cryptography.hazmat.primitives.asymmetric import rsa\n\ndef make_key():\n    return rsa.generate_private_key(public_exponent=65537, key_size=2048)\n",
    "JWT RS256 verify": "import jwt\n\ndef verify(token, key):\n    return jwt.decode(token, key, algorithms=['RS256'])\n",
    "X25519 key exchange": "package kex\n\nimport \"crypto/ecdh\"\n\nfunc KeyExchange() { c := ecdh.X25519() }\n",
}

_model = None
def load(model_id="sf0Jmn/pqcly-qwen3.6-35b-a3b-lora", adapter=None):
    global _model
    if _model is None:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(model_id)
        m = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.bfloat16, device_map="auto")
        _model = (m, tok)
    return _model


def migrate(snippet: str) -> str:
    m, tok = load()
    import torch
    msgs = [{"role": "user", "content": f"Migrate to NIST PQC (ML-KEM-768/ML-DSA-65). Output ONLY a unified diff.\n\n{snippet}"}]
    inp = tok.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt").to(m.device)
    with torch.no_grad():
        o = m.generate(inp, max_new_tokens=2048, do_sample=False)
    return tok.decode(o[0][inp.shape[1]:], skip_special_tokens=True)


def run(sample_name: str, custom: str):
    code = custom.strip() or SAMPLES[sample_name]
    diff = migrate(code)
    task = {"id": "demo", "files": {"snippet": code}}
    result = grade(task, diff)
    verdict = "PASS — patch applies, zero classical primitives, PQC present" if result["pass"] else f"FAIL {result}"
    return code, diff, verdict


if __name__ == "__main__":
    import gradio as gr
    with gr.Blocks(title="PQC-Migrate-Agent") as demo:
        gr.Markdown("# PQC-Migrate-Agent\nAutonomous post-quantum migration agent (Halo, Qwen3.6-35B-A3B). Pick a sample or paste classical crypto code — get a NIST PQC patch, graded live by tests+grep.")
        sample = gr.Dropdown(list(SAMPLES.keys()), value=list(SAMPLES.keys())[0], label="Sample")
        custom = gr.Textbox(label="Or paste your own classical snippet", lines=6)
        btn = gr.Button("Migrate to PQC")
        out_code = gr.Code(label="Input")
        out_diff = gr.Code(label="Model patch", language="diff")
        out_verdict = gr.Textbox(label="Mechanical verifier")
        btn.click(run, [sample, custom], [out_code, out_diff, out_verdict])
    demo.launch()
