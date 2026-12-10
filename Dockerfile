FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY bot.py kb.json ./
ENV BOT_DB=/data/bot.sqlite
RUN mkdir -p /data
EXPOSE 8080
CMD ["python", "-u", "bot.py"]
