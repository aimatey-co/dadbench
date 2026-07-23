FROM python:3.12-slim
# pyqwest (tinker's rust HTTP transport) needs the system CA store; slim omits it
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
# tml_renderers imports torch at module load; CPU wheel is enough for tokenization-only use
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY main.py .
EXPOSE 8000
CMD uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}
