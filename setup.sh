#!/usr/bin/env bash
# Edit Desk setup for Linux or macOS (no Docker): checks the tools, makes the Python venv and .env.
#   ./setup.sh             set up, then start with ./run.sh
#   ./setup.sh --service   also install systemd user services so it runs in the background (Linux)
set -e
cd "$(dirname "$(readlink -f "$0")")"
ok() { printf '  \033[32m✓\033[0m %s\n' "$1"; }
bad() { printf '  \033[31m✗\033[0m %s\n' "$1"; MISSING=1; }
MISSING=0
echo "Checking tools"
command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' && ok "python3 $(python3 -V | cut -d' ' -f2)" || bad "python3 3.9 or newer (apt install python3 python3-venv / brew install python)"
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null && ok "ffmpeg" || bad "ffmpeg (apt install ffmpeg / brew install ffmpeg)"
if command -v claude >/dev/null; then ok "claude (Claude Code)"; else
  bad "claude: install Node.js 18+, then: npm install -g @anthropic-ai/claude-code   and run 'claude' once to sign in"; fi
[ "$MISSING" = 1 ] && { echo; echo "Install the missing tools above, then run ./setup.sh again."; exit 1; }

echo "Python packages"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt
ok "faster-whisper, numpy, pillow"

if [ ! -f .env ]; then cp .env.example .env; ok "made .env (open it to set notifications etc.)"; else ok ".env already there"; fi
mkdir -p data
chmod +x run.sh bin/desk

if [ "$1" = "--service" ]; then
  command -v systemctl >/dev/null || { echo "systemd not found; use ./run.sh instead"; exit 1; }
  mkdir -p ~/.config/systemd/user
  cat > ~/.config/systemd/user/edit-desk.service <<UNIT
[Unit]
Description=Edit Desk (web page + worker)
After=network-online.target

[Service]
WorkingDirectory=$PWD
ExecStart=$PWD/run.sh
Environment=PATH=$(dirname "$(command -v claude)"):/usr/local/bin:/usr/bin:/bin
Restart=on-failure

[Install]
WantedBy=default.target
UNIT
  systemctl --user daemon-reload
  systemctl --user enable --now edit-desk
  loginctl enable-linger "$USER" 2>/dev/null || true
  ok "service started: systemctl --user status edit-desk"
fi
PORT=$(grep -E '^DESK_PORT=' .env | cut -d= -f2); PORT=${PORT:-4013}
echo
echo "Done. Start it with ./run.sh and open http://localhost:$PORT"
