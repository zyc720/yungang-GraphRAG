#!/bin/bash
export HF_ENDPOINT="https://hf-mirror.com"
/home/haoyue/anaconda3/envs/vllm_env/bin/python -m vllm.entrypoints.openai.api_server \
    --model casperhansen/deepseek-r1-distill-qwen-32b-awq \
    --quantization awq \
    --port 8001 \
    --host 0.0.0.0 \
    --max-model-len 16384 \
    --gpu-memory-utilization 0.90