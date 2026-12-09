FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY *.py ./

RUN useradd --create-home --uid 1000 generator
USER 1000

ENTRYPOINT ["python", "generate_sales.py"]
CMD ["--files", "1", "--rows", "500"]
