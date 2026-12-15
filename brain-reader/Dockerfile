# build context: repo root (see docker-compose.yml)
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY brain-reader/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lib/factory_lib /app/factory_lib
COPY brain-reader/policy.py brain-reader/server.py /app/
RUN useradd -r -u 10001 app
USER app
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import socket;socket.create_connection(('127.0.0.1',8080),2)"
CMD ["python", "server.py"]
