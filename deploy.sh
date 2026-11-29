#!/bin/bash
set -e

echo "=== TG Activation Bot v2.0 - Deploy ==="

APP_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$APP_DIR"
PORT=${1:-5600}

# Python venv
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
./venv/bin/pip install -r requirements.txt

# Build frontend if node/npm available
if command -v npm >/dev/null 2>&1 && [ -d "frontend" ]; then
    echo "Building frontend..."
    cd "$APP_DIR/frontend"
    npm install
    npm run build
    cd "$APP_DIR"
fi

# Systemd services (Web + Bot separated)
if command -v systemctl >/dev/null 2>&1; then
    sudo tee /etc/systemd/system/tg-activation-web.service > /dev/null <<EOF
[Unit]
Description=TG Activation Bot Web Admin (FastAPI)
After=network.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port $PORT
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

    sudo tee /etc/systemd/system/tg-activation-bot.service > /dev/null <<EOF
[Unit]
Description=TG Activation Bot Runner
After=network.target tg-activation-web.service

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=$APP_DIR
ExecStart=$APP_DIR/venv/bin/python -m backend.bot_runner
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

    sudo systemctl daemon-reload
    sudo systemctl enable tg-activation-web tg-activation-bot
    sudo systemctl restart tg-activation-web tg-activation-bot
    echo "Systemd services started: tg-activation-web & tg-activation-bot"
else
    echo "systemctl not found. You can run manually:"
    echo "  Web: $APP_DIR/venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port $PORT"
    echo "  Bot: $APP_DIR/venv/bin/python -m backend.bot_runner"
fi

IP=$(hostname -I | awk '{print $1}')
echo ""
echo "=== Deploy Complete ==="
echo "URL: http://${IP:-127.0.0.1}:$PORT/login"
echo "Default password: admin"
