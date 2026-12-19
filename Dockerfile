FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir pypdf

COPY index.html /app/index.html
COPY schema.sql /app/schema.sql
COPY config /app/config
COPY data /app/data
COPY scripts /app/scripts

EXPOSE 80

CMD ["python", "scripts/local_server.py", "--host", "0.0.0.0", "--port", "80"]
