# Stage 1: generate the sample PDFs. ReportLab lives only here - the
# runtime image has zero third-party dependencies, which is the point of
# a container that holds live TEM credentials.
FROM python:3.12-slim AS builder
RUN pip install --no-cache-dir "reportlab==4.2.5"
WORKDIR /build
COPY generate_documents.py .
RUN mkdir -p /build/documents && python generate_documents.py /build/documents

FROM python:3.12-slim AS runtime

RUN useradd --create-home --uid 10001 responder

WORKDIR /app
COPY practice_responder/ /app/practice_responder/
COPY --from=builder /build/documents /app/documents

# Writable volume for the SQLite queue; everything else stays read-only.
RUN mkdir -p /data && chown responder:responder /data
VOLUME ["/data"]

USER responder
ENV PYTHONUNBUFFERED=1 \
    DB_PATH=/data/practice.sqlite3 \
    DOCUMENTS_DIR=/app/documents \
    LISTEN_PORT=8090

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/healthz', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "practice_responder"]
