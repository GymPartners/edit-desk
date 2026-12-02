FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg nodejs npm ca-certificates \
 && npm install -g @anthropic-ai/claude-code \
 && npm cache clean --force && rm -rf /var/lib/apt/lists/*

# Claude Code refuses to skip permission prompts as root, so the app runs as a normal user.
ARG UID=1000
RUN useradd -m -u ${UID} desk
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod +x run.sh bin/desk && mkdir -p /data && chown desk /data

ENV EDIT_DESK_DATA=/data MEDIA_ROOT=/media HF_HOME=/data/models PYTHONUNBUFFERED=1
USER desk
EXPOSE 4013
CMD ["./run.sh"]
