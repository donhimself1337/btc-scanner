#!/usr/bin/env python3
"""
Bitcoin Recursive Transaction Analyzer — Telegram Bot

A Telegram bot wrapper around the Bitcoin analyzer. Users can send a
Bitcoin address and receive a formatted analysis report directly in chat.

DEPLOYMENT MODES
================
1. LOCAL / TESTING (Polling)
   Leave WEBHOOK_URL empty in your .env file:
       WEBHOOK_URL=
   Then run:
       python bitcoin_telegram_bot.py

2. PRODUCTION (Webhook) — Railway, Render, VPS, etc.
   Set WEBHOOK_URL to your app's public URL:
       WEBHOOK_URL=https://your-app.up.railway.app
   The bot will register a webhook and start an aiohttp server on PORT.

SETUP
=====
    1. pip install -r requirements.txt
    2. Copy .env.example → .env and fill in TELEGRAM_BOT_TOKEN
       (Get a token from @BotFather on Telegram)
    3. python bitcoin_telegram_bot.py

COMMANDS
========
    /start          — Welcome message + usage hint
    /analyze <addr> — Run analysis on a Bitcoin address
    /help           — Show available commands

You can also simply paste a Bitcoin address (or send it as text) and the
bot will auto-detect and analyze it.
"""

import asyncio
import json
import logging
import os
import re
import sys
from datetime import datetime

import aiohttp
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject
from aiogram.types import BufferedInputFile
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from dotenv import load_dotenv

# Import local analyzer modules
from bitcoin_analyzer import (
    BlockchainAPIClient,
    RecursiveAnalyzer,
    WalletCache,
    WalletData,
    Transaction,
    validate_address,
    BLOCKCHAIN_API_BASE,
    MAX_TX_PER_WALLET,
)

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Environment & Bot Setup
# ---------------------------------------------------------------------------
load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").rstrip("/")
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/webhook").strip()
PORT = int(os.getenv("PORT", "8080"))

if not BOT_TOKEN:
    logger.error("TELEGRAM_BOT_TOKEN not found in environment or .env file.")
    logger.error("Get a token from @BotFather and set it before running.")
    sys.exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ---------------------------------------------------------------------------
# Shared Cache (persists across messages in this process)
# ---------------------------------------------------------------------------
_global_cache = WalletCache()


# ---------------------------------------------------------------------------
# Formatting Helpers
# ---------------------------------------------------------------------------

def _escape_md(text: str) -> str:
    """Escape Telegram MarkdownV2 special characters."""
    escape_chars = r"_[]()~`>#+-=|{}.!"
    return "".join(f"\\{ch}" if ch in escape_chars else ch for ch in str(text))


def _fmt_btc(value_satoshi: int) -> str:
    from decimal import Decimal
    return f"{Decimal(value_satoshi) / Decimal(10 ** 8):.8f}"


def build_telegram_report(data: dict) -> str:
    """
    Build a concise MarkdownV2 report suitable for Telegram messages.
    Telegram has a 4096-char message limit, so we cap detail per section.
    """
    meta = data["meta"]
    origin = data["origin_wallet"]
    senders = data.get("sender_wallets", [])

    lines = []
    lines.append(f"📊 *Bitcoin Analysis Report*")
    lines.append(f"`{_escape_md(meta['origin_address'])}`")
    lines.append(f"🕐 {meta['analysis_timestamp']}")
    lines.append("")

    # Origin summary
    bal = origin["balance_btc"]
    tx_count = origin["transaction_count"]
    lines.append(f"💼 *Origin Wallet*")
    lines.append(f"   Balance: `{_escape_md(bal)}` BTC")
    lines.append(f"   Last {min(tx_count, 5)} transactions shown")
    lines.append("")

    # Origin transactions (max 5)
    for idx, tx_raw in enumerate(origin.get("transactions", [])[:5], start=1):
        t = Transaction(**tx_raw)
        lines.append(
            rf"*{idx}\. * `{_escape_md(t.tx_id[:18])}…`  {_escape_md(str(t.value_btc))} BTC"
        )
        if t.block_height:
            lines.append(f"   Block: {t.block_height}")
        # Show up to 3 inputs
        inputs = t.inputs[:3]
        if inputs:
            lines.append(f"   Senders:")
            for inp in inputs:
                short = _escape_md(inp[:16] + "…" if len(inp) > 18 else inp)
                lines.append(f"   • `{short}`")
            if len(t.inputs) > 3:
                lines.append(f"   … and {len(t.inputs) - 3} more")
        lines.append("")

    # Sender wallets summary
    if senders:
        lines.append(f"🔄 *Sender Wallets* ({len(senders)} discovered)")
        for w_raw in senders[:10]:  # Cap to avoid wall-of-text
            w = WalletData(**{k: v for k, v in w_raw.items() if k != "transactions"})
            w.transactions = [Transaction(**t) for t in w_raw.get("transactions", [])]
            lines.append("")
            lines.append(
                f"`{_escape_md(w.address[:20])}…`  "
                f"Bal: `{_escape_md(str(w.balance_btc))}` BTC  "
                f"Tx: {w.transaction_count}"
            )
            for t in w.transactions[:3]:
                lines.append(
                    f"   • `{_escape_md(t.tx_id[:16])}…`  {_escape_md(str(t.value_btc))} BTC"
                )
            if w.transaction_count > 3:
                lines.append(f"   … and {w.transaction_count - 3} more tx")
        if len(senders) > 10:
            lines.append(f"\n_… and {len(senders) - 10} more sender wallets_")
    else:
        lines.append("🔄 *Sender Wallets*: None found (coinbase or no external inputs).")

    lines.append("")
    lines.append("_Report generated by Bitcoin Recursive Analyzer_")

    report = "\n".join(lines)
    # Telegram hard limit is 4096; truncate safely
    if len(report) > 4000:
        report = report[:3990] + "\n\n_… truncated_"
    return report


# ---------------------------------------------------------------------------
# Core Analysis Runner
# ---------------------------------------------------------------------------

async def run_analysis(address: str) -> tuple[dict, str]:
    """
    Perform the recursive analysis and return both the raw dict and a
    formatted Telegram MarkdownV2 report string.
    """
    async with aiohttp.ClientSession() as session:
        api = BlockchainAPIClient(session, _global_cache)
        analyzer = RecursiveAnalyzer(api)
        results = await analyzer.analyze(address)

    report_md = build_telegram_report(results)
    return results, report_md


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    welcome = (
        "👋 *Welcome to the Bitcoin Recursive Analyzer Bot*\n\n"
        "Send me a Bitcoin address and I'll fetch its last 5 transactions, "
        "then recursively analyze the sender wallets too.\n\n"
        "*Commands:*\n"
        "`/analyze <address>` — analyze a wallet\n"
        "`/help` — show help\n\n"
        "You can also just paste an address directly."
    )
    await message.answer(welcome, parse_mode=ParseMode.MARKDOWN_V2)


@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    help_text = (
        "*Available Commands*\n\n"
        "`/start` — Welcome message\n"
        "`/analyze <bitcoin_address>` — Run recursive transaction analysis\n"
        "`/help` — This message\n\n"
        "*Tips:*\n"
        "• Just paste a valid Bitcoin address and I'll auto-detect it.\n"
        "• Reports include balances and up to 5 latest transactions.\n"
        "• Large reports may be sent as a JSON file attachment."
    )
    await message.answer(help_text, parse_mode=ParseMode.MARKDOWN_V2)


@dp.message(Command("analyze"))
async def cmd_analyze(message: types.Message, command: CommandObject):
    address = (command.args or "").strip()
    if not address:
        await message.answer(
            "⚠️ Please provide a Bitcoin address.\n"
            "Example: `/analyze 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await _handle_address(message, address)


@dp.message(F.text)
async def on_text(message: types.Message):
    """Auto-detect Bitcoin addresses in plain text messages."""
    text = message.text or ""
    # Look for a bech32/p2pkh/p2sh-like token anywhere in the text
    match = re.search(
        r"\b(1[a-zA-HJ-NP-Z0-9]{25,34}|3[a-zA-HJ-NP-Z0-9]{25,34}|bc1[ac-hj-np-z02-9]{11,71})\b",
        text,
    )
    if match:
        address = match.group(1)
        # Only respond if the message is short (likely just the address)
        # or the user is explicitly addressing the bot in a group.
        if len(text) < 80 or message.chat.type == "private":
            await _handle_address(message, address)


async def _handle_address(message: types.Message, address: str):
    """Validate, analyze, and reply."""
    if not validate_address(address):
        await message.answer(
            f"❌ `{_escape_md(address)}` doesn't look like a valid Bitcoin address.\n"
            "Supported: P2PKH (1…), P2SH (3…), Bech32 (bc1…)",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    # Show typing action while working
    await bot.send_chat_action(chat_id=message.chat.id, action="typing")

    try:
        results, report_md = await run_analysis(address)
    except Exception as exc:
        logger.exception("Analysis failed")
        await message.answer(
            f"❌ Analysis failed for `{_escape_md(address)}`.\n"
            f"Error: `{_escape_md(str(exc))}`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    # Send the formatted report
    try:
        await message.answer(report_md, parse_mode=ParseMode.MARKDOWN_V2)
    except Exception as exc:
        # If MarkdownV2 fails (rare edge case with odd characters), fall back to plain text
        logger.warning(f"Markdown send failed: {exc}; falling back to plain text snippet.")
        await message.answer(
            f"Analysis complete for `{address}`.\n"
            f"Origin balance: {results['origin_wallet']['balance_btc']} BTC\n"
            f"Transactions: {results['origin_wallet']['transaction_count']}\n"
            f"Senders found: {len(results.get('sender_wallets', []))}"
        )

    # Also offer a JSON file if the user wants raw data
    json_bytes = json.dumps(results, indent=2).encode("utf-8")
    if len(json_bytes) < 2_000_000:  # Telegram doc limit safety
        file_name = f"btc_analysis_{address[:8]}.json"
        doc = BufferedInputFile(file=json_bytes, filename=file_name)
        await message.answer_document(
            document=doc,
            caption="📎 Full JSON report attached.",
        )


# ---------------------------------------------------------------------------
# Entry Point — Polling vs Webhook
# ---------------------------------------------------------------------------

async def on_startup() -> None:
    """Log startup info."""
    logger.info("Bot started.")
    if WEBHOOK_URL:
        logger.info(f"Webhook mode: {WEBHOOK_URL}{WEBHOOK_PATH} (port={PORT})")
    else:
        logger.info("Polling mode (local/testing).")


async def main():
    await on_startup()

    if WEBHOOK_URL:
        # ===== WEBHOOK MODE (Production / Railway / Render / VPS) =====
        webhook_full_url = f"{WEBHOOK_URL}{WEBHOOK_PATH}"

        # Register webhook with Telegram
        await bot.set_webhook(webhook_full_url)
        logger.info(f"Webhook registered: {webhook_full_url}")

        # Build aiohttp app and attach aiogram webhook handler
        app = web.Application()

        webhook_requests_handler = SimpleRequestHandler(
            dispatcher=dp,
            bot=bot,
        )
        # Add healthcheck endpoint for Railway/Render monitoring
        async def health_handler(request: web.Request) -> web.Response:
            return web.json_response({"status": "ok", "bot": "running"})

        app.router.add_get("/health", health_handler)

        webhook_requests_handler.register(app, path=WEBHOOK_PATH)

        # Register startup/shutdown hooks so aiogram cleans up properly
        setup_application(app, dp, bot=bot)

        # Start the HTTP server
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, host="0.0.0.0", port=PORT)
        await site.start()

        logger.info(f"Server listening on 0.0.0.0:{PORT}")
        logger.info("Press Ctrl+C to stop.")

        # Keep the process alive forever
        while True:
            await asyncio.sleep(3600)

    else:
        # ===== POLLING MODE (Local / Testing) =====
        logger.info("Starting polling… Press Ctrl+C to stop.")
        await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
