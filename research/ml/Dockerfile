FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .

# requirements.txt pulls CPU torch from the official CPU index. The import fails the build if it is broken.
RUN pip install --no-cache-dir -r requirements.txt \
    && python -c "import torch, numpy; print('torch', torch.__version__, 'numpy', numpy.__version__)"

COPY pytest.ini ./
COPY qcg_ml ./qcg_ml
COPY configs ./configs
COPY tests ./tests

# runs/ and data/ are bind-mounted by docker-compose.yml. They are world-writable so any
# --user (or no bind mount at all) can write to them.
RUN mkdir -p runs data && chmod 1777 runs data

ENTRYPOINT ["python", "-m", "qcg_ml"]
CMD ["--help"]
