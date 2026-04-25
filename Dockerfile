FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Seed DB and train models if they don't exist
RUN python seed_db.py
RUN python ml_model.py

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
