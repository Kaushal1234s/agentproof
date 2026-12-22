FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY agentproof ./agentproof
RUN pip install --no-cache-dir . && useradd --create-home app && mkdir data && chown app:app data
USER app
EXPOSE 8000
CMD ["uvicorn","agentproof.api:app","--host","0.0.0.0","--port","8000"]
