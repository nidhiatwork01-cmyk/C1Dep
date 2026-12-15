FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
COPY evals ./evals
COPY victim_repo ./victim_repo

RUN python -m pip install --no-cache-dir -e .

ENV HOST=0.0.0.0
ENV PORT=8765

EXPOSE 8765

CMD ["ci-doctor", "ui", "--no-browser"]
