FROM python:3.12-slim

# ffmpeg for merging/conversion; Deno is the JS runtime yt-dlp needs for YouTube
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg aria2 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
ENV PYTHONUNBUFFERED=1 DATA_DIR=/app/data DOWNLOAD_DIR=/app/downloads
CMD ["python", "main.py"]
