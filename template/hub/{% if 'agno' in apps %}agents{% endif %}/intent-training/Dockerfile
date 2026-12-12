FROM ghcr.io/astral-sh/uv:0.13.5 AS uv

FROM python:3.13-slim

ARG BASE_MODEL=sentence-transformers/all-MiniLM-L6-v2
ARG BASE_REVISION=1110a243fdf4706b3f48f1d95db1a4f5529b4d41

COPY requirements.txt /srv/training/requirements.txt
RUN --mount=from=uv,source=/uv,target=/usr/local/bin/uv \
    uv pip install --system --no-cache --index-strategy unsafe-best-match \
        --extra-index-url https://download.pytorch.org/whl/cpu -r /srv/training/requirements.txt

RUN python -c 'import sys; from huggingface_hub import snapshot_download; snapshot_download(sys.argv[1], revision=sys.argv[2], local_dir="/srv/training/base")' \
        "$BASE_MODEL" "$BASE_REVISION"

ENV HF_HUB_OFFLINE=1 \
    HF_HOME=/tmp/hf \
    HOME=/tmp \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

COPY train.py /srv/training/train.py
ENTRYPOINT ["python", "-I", "/srv/training/train.py"]
