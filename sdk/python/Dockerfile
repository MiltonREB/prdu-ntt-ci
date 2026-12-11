FROM --platform=linux/amd64 python:3.13-slim-trixie@sha256:e123d49d13f666b842ae2b925bf30703910481c67c89edc0a6b42e09d2b2168d

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PRDU_NTT_THREADS=4 \
    PRDU_NTT_TABLE_BYTES=134217728

WORKDIR /app
COPY sdk/python/dist/*.whl /tmp/
COPY sdk/python/requirements-api.txt /tmp/requirements-api.txt
RUN python -m pip install --no-cache-dir --require-hashes -r /tmp/requirements-api.txt \
    && python -m pip install --no-cache-dir --no-deps /tmp/*.whl \
    && rm /tmp/requirements-api.txt \
    && rm /tmp/*.whl

USER 65532:65532
EXPOSE 8000
CMD ["uvicorn", "prdu_ntt.api:app", "--host", "0.0.0.0", "--port", "8000"]
