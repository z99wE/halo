#!/usr/bin/env python3
"""Fold the Halo MIXED (attention + EP expert) LoRA adapter into its base,
producing a standalone checkpoint that plain transformers can load.

Uses halo.checkpoint.tools.adapter_stream_merge.merge_adapter_streaming — the
same path scripts/after_training/merge_peft_adapters.py --streaming takes —
because stock PEFT refuses the LORA_WITH_EP_EXPERT_LORA peft_type by design
(see halo/checkpoint/adapters.py).

Run inside the Halo image:  python merge_adapter.py <adapter_dir> <output_dir>
"""
import sys

from halo.checkpoint.tools.adapter_stream_merge import merge_adapter_streaming


def main():
    adapter_dir = sys.argv[1] if len(sys.argv) > 1 else "/workspace/adapter_repo/adapter/checkpoint-166"
    output_dir = sys.argv[2] if len(sys.argv) > 2 else "/workspace/merged"
    print(f"streaming merge: {adapter_dir} -> {output_dir}", flush=True)
    merge_adapter_streaming(adapter_dir, output_dir, verbose=True)
    print("merge complete", flush=True)


if __name__ == "__main__":
    main()
