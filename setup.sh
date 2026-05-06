#!/bin/bash
# Bitcoin Analyzer Bot — Quick Local Setup (Linux/Mac)
# Run: chmod +x setup.sh && ./setup.sh

echo "============================================"
echo "  Bitcoin Analyzer Bot — Local Setup"
echo "============================================"
echo ""

# Check Python
if ! command -v python3 &> /dev/null; then
    echo "ERROR: Python 3 not found. Install it first."
    exit 1
fi

echo "Python found: $(python3 --version)"

# Create virtual environment
if [ ! -d ".venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv .venv
fi

# Activate
echo "Activating virtual environment..."
source .venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Check for .env
if [ ! -f ".env" ]; then
    echo ""
    echo "--------------------------------------------"
    echo "  TELEGRAM BOT TOKEN REQUIRED"
    echo "--------------------------------------------"
    echo ""
    echo "1. Open Telegram and message @BotFather"
    echo "2. Send /newbot"
    echo "3. Name your bot and copy the API token"
    echo ""
    read -p "Paste your Telegram bot token here: " token
    
    if [[ $token =~ ^[0-9]+:[A-Za-z0-9_-]+$ ]]; then
        echo "TELEGRAM_BOT_TOKEN=$token" > .env
        echo ".env file created successfully!"
    else
        echo "Invalid token format. Copying .env.example instead."
        cp .env.example .env
    fi
else
    echo ".env already exists."
fi

echo ""
echo "============================================"
echo "  Setup complete!"
echo "============================================"
echo ""
echo "To start the bot locally (polling mode):"
echo "  python3 bitcoin_telegram_bot.py"
echo ""
echo "To deploy to Railway (free public URL):"
echo "  1. Push this folder to a GitHub repo"
echo "  2. Go to https://railway.app and deploy from GitHub"
echo "  3. Add TELEGRAM_BOT_TOKEN and WEBHOOK_URL as variables"
echo ""
