FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONNOUSERSITE=1 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMEXPR_NUM_THREADS=1 \
    VECLIB_MAXIMUM_THREADS=1 \
    TORCH_NUM_THREADS=1

RUN groupadd -g 10001 sandbox \
    && useradd -u 10001 -g 10001 -m -s /usr/sbin/nologin sandbox

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
        numpy \
        scipy \
        pandas \
        scikit-learn \
    && pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu \
        torch

RUN mkdir -p /opt/sandbox /workspace \
    && chown root:root /opt/sandbox /workspace \
    && chmod 0555 /opt/sandbox /workspace

COPY runner_harness.py /opt/sandbox/runner_harness.py
RUN chown root:root /opt/sandbox/runner_harness.py \
    && chmod 0444 /opt/sandbox/runner_harness.py

USER 10001:10001
WORKDIR /workspace
