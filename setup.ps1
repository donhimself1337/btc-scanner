# Bitcoin Analyzer Bot — Quick Local Setup (Windows)
# Run this in PowerShell: .\setup.ps1

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Bitcoin Analyzer Bot — Local Setup" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# Check Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "ERROR: Python not found. Install Python 3.11+ from https://python.org" -ForegroundColor Red
    exit 1
}

Write-Host "Python found: $($py.Source)" -ForegroundColor Green

# Create virtual environment
if (-not (Test-Path ".venv")) {
    Write-Host "Creating virtual environment..." -ForegroundColor Yellow
    python -m venv .venv
}

# Activate
Write-Host "Activating virtual environment..." -ForegroundColor Yellow
& .\.venv\Scripts\Activate.ps1

# Install dependencies
Write-Host "Installing dependencies..." -ForegroundColor Yellow
pip install -r requirements.txt

# Check for .env
if (-not (Test-Path ".env")) {
    Write-Host ""
    Write-Host "--------------------------------------------" -ForegroundColor Magenta
    Write-Host "  TELEGRAM BOT TOKEN REQUIRED" -ForegroundColor Magenta
    Write-Host "--------------------------------------------" -ForegroundColor Magenta
    Write-Host ""
    Write-Host "1. Open Telegram and message @BotFather"
    Write-Host "2. Send /newbot"
    Write-Host "3. Name your bot and copy the API token"
    Write-Host ""
    $token = Read-Host "Paste your Telegram bot token here"
    
    if ($token -match "^\d+:[\w-]+$") {
        "TELEGRAM_BOT_TOKEN=$token" | Out-File -Encoding utf8 .env
        Write-Host ".env file created successfully!" -ForegroundColor Green
    } else {
        Write-Host "Invalid token format. Creating .env.example instead." -ForegroundColor Red
        Copy-Item .env.example .env
    }
} else {
    Write-Host ".env already exists." -ForegroundColor Green
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "  Setup complete!" -ForegroundColor Green
Write-Host "============================================" -ForegroundColor Green
Write-Host ""
Write-Host "To start the bot locally (polling mode):" -ForegroundColor Cyan
Write-Host "  python bitcoin_telegram_bot.py" -ForegroundColor White
Write-Host ""
Write-Host "To deploy to Railway (free public URL):" -ForegroundColor Cyan
Write-Host "  1. Push this folder to a GitHub repo" -ForegroundColor White
Write-Host "  2. Go to https://railway.app and deploy from GitHub" -ForegroundColor White
Write-Host "  3. Add TELEGRAM_BOT_TOKEN and WEBHOOK_URL as variables" -ForegroundColor White
Write-Host ""
