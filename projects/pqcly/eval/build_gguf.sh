#!/usr/bin/env bash
set -euo pipefail
cd /workspace
python3 -c "from huggingface_hub import snapshot_download; snapshot_download('sf0Jmn/pqcly-merged', local_dir='/workspace/merged', token='$HF_TOKEN')"
git clone --depth 1 https://github.com/ggml-org/llama.cpp.git /workspace/llama.cpp 2>&1 | tail -1 || true
python3 -m pip install -q ./gguf-py 2>&1 | tail -1 || true
python3 -m pip install -q -r /workspace/llama.cpp/requirements.txt 2>&1 | tail -1 || true
python3 -m pip install -q --force-reinstall --no-deps ./gguf-py 2>&1 | tail -1 || true
cd /workspace/llama.cpp
python3 convert_hf_to_gguf.py /workspace/merged --outfile /workspace/pqcly-f16.gguf --outtype f16
echo "f16 converted"
python3 -c "
from huggingface_hub import HfApi
import os
api = HfApi(token=os.environ['HF_TOKEN'])
api.upload_file(path_or_fileobj='/workspace/pqcly-f16.gguf', path_in_repo='pqcly-qwen3.6-35b-f16.gguf', repo_id='sf0Jmn/pqcly-gguf', repo_type='model')
print('f16 uploaded')
" || true
cmake -B build -DCMAKE_BUILD_TYPE=Release >/dev/null 2>&1 && cmake --build build --target llama-quantize -j 8 2>&1 | tail -1
echo "quantize built"
./build/bin/llama-quantize /workspace/pqcly-f16.gguf /workspace/pqcly-q8_0.gguf q8_0
python3 -c "
from huggingface_hub import HfApi
import os
api = HfApi(token=os.environ['HF_TOKEN'])
api.upload_file(path_or_fileobj='/workspace/pqcly-q8_0.gguf', path_in_repo='pqcly-qwen3.6-35b-q8_0.gguf', repo_id='sf0Jmn/pqcly-gguf', repo_type='model')
print('q8_0 uploaded')
" || true
./build/bin/llama-quantize /workspace/pqcly-f16.gguf /workspace/pqcly-q4_k_m.gguf q4_k_m
python3 -c "
from huggingface_hub import HfApi
import os
api = HfApi(token=os.environ['HF_TOKEN'])
api.upload_file(path_or_fileobj='/workspace/pqcly-q4_k_m.gguf', path_in_repo='pqcly-qwen3.6-35b-q4_k_m.gguf', repo_id='sf0Jmn/pqcly-gguf', repo_type='model')
print('q4_k_m uploaded')
"
