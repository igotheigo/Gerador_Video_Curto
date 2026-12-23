# Crecrole. Tudo vem do PyPI, inclusive o FFmpeg: nao precisa de apt e a versao e sempre a testada.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CRECROLE_DADOS=/data HOME=/tmp ORT_DISABLE_TELEMETRY=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY crecrole ./crecrole
RUN python -m compileall -q crecrole
EXPOSE 8000
HEALTHCHECK --interval=60s --timeout=5s --start-period=30s --retries=3 \
  CMD ["python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4)"]
CMD ["python", "-m", "uvicorn", "crecrole.servidor:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
