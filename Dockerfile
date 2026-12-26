FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends nodejs npm ffmpeg git ca-certificates && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt bgutil-ytdlp-pot-provider==2.0.2
RUN git clone --depth 1 --branch 2.0.2 https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git /bgutil && cd /bgutil/server && npm ci && npx tsc
COPY bot.py .
CMD ["sh","-c","node /bgutil/server/build/main.js --port 4416 & python bot.py"]
