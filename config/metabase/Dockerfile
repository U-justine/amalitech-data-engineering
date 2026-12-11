FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
RUN pip install --no-cache-dir requests==2.32.3
COPY *.py ./

RUN useradd --create-home --uid 1000 mbsetup
USER 1000

ENTRYPOINT ["python", "setup_metabase.py"]
