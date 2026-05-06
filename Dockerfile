FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bitcoin_analyzer.py .
COPY bitcoin_telegram_bot.py .

EXPOSE 8080

CMD ["python", "bitcoin_telegram_bot.py"]
