FROM python:3.12-slim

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
