# Bitcoin Recursive Transaction Analyzer — Telegram Bot

Paste any Bitcoin wallet address in Telegram. Get back its last 5 transactions, every sender wallet's last 5 transactions, and all balances — instantly.

---

## 🚀 Deploy in 3 Minutes (Free)

I built the entire bot for you. You just need to click deploy and get a token.

### What You Need
1. A **Telegram bot token** from [@BotFather](https://t.me/botfather) (takes 30 seconds)
2. A **free Railway account** (takes 1 minute)

### Step 1: Get Your Telegram Bot Token

1. Open Telegram and message [@BotFather](https://t.me/botfather)
2. Send `/newbot`
3. Name your bot (e.g., `BitcoinAnalyzerBot`)
4. Set a username (must end in `bot`, e.g., `bitcoinanalyzer_xyz_bot`)
5. **Copy the API token** — it looks like `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`
6. Send `/setcommands` to BotFather and paste this to set the menu:
   ```
   start - Welcome message
   analyze - Analyze a Bitcoin address
   help - Show help
   ```

### Step 2: Create a GitHub Repo

1. Go to [github.com/new](https://github.com/new)
2. Name it `bitcoin-analyzer-bot`
3. Make it **Public**
4. Click **Create repository**

### Step 3: Upload These Files

Upload ALL of these files to your new repo (drag & drop or `git push`):

```
📁 bitcoin-analyzer-bot/
├── bitcoin_analyzer.py          ← (core engine)
├── bitcoin_telegram_bot.py      ← (Telegram interface)
├── requirements.txt             ← (dependencies)
├── Dockerfile                   ← (container config)
├── docker-compose.yml           ← (local run config)
├── railway.json                 ← (Railway deploy config)
├── Procfile                     ← (process definition)
├── .env.example                 ← (env template)
└── README.md                    ← (this file)
```

> 💡 **Quick way:** Create each file on GitHub directly (click "Add file → Create new file") and copy/paste the contents.

### Step 4: Deploy to Railway (Free)

**Option A — One-Click Button:**

If Railway supports your repo, click this after pushing:

<!-- This button will appear once Railway sees your repo. For now, use manual deploy below. -->

**Option B — Manual (Guaranteed):**

1. Go to [railway.app](https://railway.app) → Sign up with GitHub
2. Click **New** → **Project** → **Deploy from GitHub repo**
3. Select `bitcoin-analyzer-bot`
4. Click **Deploy**

### Step 5: Set Environment Variables

1. In Railway dashboard, click your deployed service
2. Go to **Variables** tab
3. Click **New Variable** and add:

   | Variable | Value |
   |----------|-------|
   | `TELEGRAM_BOT_TOKEN` | `123456789:ABC...xyz` *(your token from Step 1)* |
   | `WEBHOOK_PATH` | `/webhook` |

4. Click **Deploy** (Railway will rebuild)

### Step 6: Get Your URL + Finish Setup

1. Go to **Settings** tab in Railway
2. Under **Domains**, copy your public URL (e.g., `https://bitcoin-analyzer-bot.up.railway.app`)
3. Go back to **Variables**
4. Add one more variable:

   | Variable | Value |
   |----------|-------|
   | `WEBHOOK_URL` | `https://bitcoin-analyzer-bot.up.railway.app` *(your actual URL)* |

5. Railway will auto-redeploy

### Step 7: Start Using Your Bot 🎉

1. Open Telegram
2. Search for your bot by the username you set (e.g., `@bitcoinanalyzer_xyz_bot`)
3. Click **Start** or send `/start`
4. Paste any Bitcoin address:
   ```
   1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa
   ```
5. Get your analysis instantly!

---

## 📱 What the Bot Does

| You Send | Bot Replies With |
|----------|------------------|
| Any Bitcoin address | Auto-detected full analysis |
| `/analyze 1A1z...` | Explicit analysis command |
| `/start` | Welcome + instructions |
| `/help` | Command list |

### Analysis Includes:
- ✅ Origin wallet current balance
- ✅ Last 5 transactions with values, blocks, timestamps
- ✅ Sender wallets per transaction
- ✅ Each sender's last 5 transactions
- ✅ Each sender's current balance
- ✅ Full JSON file attachment

---

## 🐳 Alternative: Run Locally with Docker

If you just want to test locally:

```bash
# 1. Clone your repo
git clone https://github.com/YOURNAME/bitcoin-analyzer-bot.git
cd bitcoin-analyzer-bot

# 2. Create .env
cp .env.example .env
# Edit .env: set TELEGRAM_BOT_TOKEN, leave WEBHOOK_URL empty

# 3. Run
 docker-compose up --build
```

Or plain Python:
```bash
pip install -r requirements.txt
python bitcoin_telegram_bot.py
```

---

## 🛠️ Alternative: Deploy to Render

If you prefer Render over Railway:

1. Go to [render.com](https://render.com)
2. **New Web Service** → Build from GitHub
3. Select your repo
4. Settings:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python bitcoin_telegram_bot.py`
5. Add env vars:
   - `TELEGRAM_BOT_TOKEN`
   - `WEBHOOK_URL=https://your-service-name.onrender.com`
   - `WEBHOOK_PATH=/webhook`
6. Deploy

---

## 🧰 Tech Stack

| Component | Technology |
|-----------|------------|
| Language | Python 3.11 |
| Telegram Framework | aiogram 3.x |
| HTTP Client | aiohttp |
| Blockchain API | blockchain.info (free, no key needed) |
| Hosting | Railway / Render / Docker |

---

## 📂 File Reference

| File | Purpose |
|------|---------|
| `bitcoin_analyzer.py` | Core engine — fetches, parses, caches Bitcoin data |
| `bitcoin_telegram_bot.py` | Telegram interface + webhook/polling server |
| `requirements.txt` | Python dependencies |
| `Dockerfile` | Container image definition |
| `docker-compose.yml` | Local Docker orchestration |
| `railway.json` | Railway-specific deploy config |
| `Procfile` | Process definition for Railway/Render |
| `.env.example` | Environment variable template |
| `.github/workflows/deploy.yml` | GitHub Actions auto-deploy to Railway |

---

## 🔒 Built-in Safeguards

- **Rate limiting** — polite to Blockchain.com API (0.25s spacing, max 5 concurrent)
- **Smart cache** — never fetches the same wallet twice in one session
- **Auto-truncation** — respects Telegram's 4096-char message limit
- **Graceful errors** — API failures reported politely, bot never crashes
- **Markdown fallback** — if formatting fails, plain text is sent

---

## ❓ Troubleshooting

| Problem | Fix |
|---------|-----|
| "No token found" error | Check `TELEGRAM_BOT_TOKEN` is set in Railway Variables |
| Bot doesn't respond | Make sure `WEBHOOK_URL` matches your Railway domain exactly |
| "Rate limited" warnings | Normal — the bot auto-retries. Built-in delays handle this. |
| Long messages cut off | Expected — Telegram limit. The JSON file has full data. |

---

## 📝 License

MIT — use it, fork it, deploy it. Everything is free.
