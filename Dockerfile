# The image Cloudflare runs as MikuQuest's container (wrangler.jsonc). All state is in Postgres.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
COPY web ./web
RUN useradd --create-home --uid 10001 mq && mkdir data && chown mq data
USER mq
EXPOSE 8080
CMD ["python", "run.py"]
