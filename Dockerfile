# Skrót = dokładnie ten obraz; nowsze podsuwa Dependabot w PR.
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14

WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir --require-hashes -r requirements.lock
COPY radar/ radar/
COPY config.yaml .

RUN useradd -r -u 10001 radar && mkdir -p data public && chown radar data public
USER 10001

VOLUME ["/app/data", "/app/public"]
ENTRYPOINT ["python", "-m", "radar"]
CMD ["--loop", "30"]
