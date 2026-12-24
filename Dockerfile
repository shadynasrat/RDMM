# Inference example for RDMM-8B (IROS 2025), the LoRA adapter released at
# https://huggingface.co/shadyy/RDMM on the base model named in its
# adapter_config.json (astronomer/Llama-3-8B-Instruct-GPTQ-4-Bit).
#
# Build:
#   docker build -t rdmm:demo .
# Fetch models and data (about 7.1 GB, no account needed; the base model is
# under the Meta Llama 3 Community License, read models/base/LICENSE.txt):
#   docker/fetch_models.sh "$PWD/data"
# Plans for your own instructions (NVIDIA GPU, about 10 GB of free memory):
#   docker run --rm --gpus all -v "$PWD/data":/data:ro rdmm:demo \
#       python /opt/rdmm/plan.py "follow Emma from the couch to the office"
# Evaluation (about 20 minutes, GPU with 24 GB):
#   mkdir -p "$PWD/out" && chmod 777 "$PWD/out"
#   docker run --rm --gpus all -v "$PWD/data":/data:ro -v "$PWD/out":/out rdmm:demo
#
# Library versions are those of July 2024, when the adapter was trained.
FROM python:3.10-slim-bookworm

ENV PIP_NO_CACHE_DIR=1 PIP_DEFAULT_TIMEOUT=120 PIP_RETRIES=20
RUN pip install torch==2.2.1
RUN pip install "numpy==1.26.4" transformers==4.41.2 tokenizers==0.19.1 \
        peft==0.11.1 accelerate==0.31.0 optimum==1.20.0 datasets==2.20.0 \
        safetensors==0.4.3 sentencepiece==0.2.0 auto-gptq==0.7.1

RUN useradd --create-home --uid 1000 demo && mkdir /out && chown demo /out
COPY docker/*.py /opt/rdmm/
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 TOKENIZERS_PARALLELISM=false \
    RDMM_DATA=/data RDMM_OUT=/out PYTHONUNBUFFERED=1
USER demo
WORKDIR /home/demo
CMD ["python", "/opt/rdmm/demo.py"]
