#!/usr/bin/env python3
"""
Bitcoin Recursive Transaction Analyzer

Fetches the last 5 transactions for a given Bitcoin wallet address,
then recursively fetches the last 5 transactions for each sender
wallet encountered in those transactions. Includes wallet balances.

Dependencies:
    pip install aiohttp

Usage:
    python bitcoin_analyzer.py <bitcoin_address>
    python bitcoin_analyzer.py 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa
    python bitcoin_analyzer.py --output json --json-file result.json <address>
"""

import argparse
import asyncio
import json
import logging
import sys
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional, Set

import aiohttp

# ---------------------------------------------------------------------------
# Logging Configuration
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
BLOCKCHAIN_API_BASE = "https://blockchain.info"
MAX_CONCURRENT_REQUESTS = 5
MAX_TX_PER_WALLET = 5
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
RATE_LIMIT_DELAY = 0.25  # Seconds between requests to stay polite

# ---------------------------------------------------------------------------
# Custom Exceptions
# ---------------------------------------------------------------------------


class BitcoinAddressError(Exception):
    """Raised when an invalid Bitcoin address is provided."""
    pass


class BlockchainAPIError(Exception):
    """Raised when the blockchain API returns an error or times out."""
    pass


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------


@dataclass
class Transaction:
    """Represents a single Bitcoin transaction."""

    tx_id: str
    inputs: List[str]          # Sender addresses
    outputs: List[Dict]          # Receiver address -> value mapping
    value: int                   # Total value in satoshis
    time: Optional[int] = None   # Unix timestamp
    block_height: Optional[int] = None

    def to_dict(self) -> Dict:
        return asdict(self)

    def format_time(self) -> str:
        if self.time is None:
            return "Unknown"
        return datetime.utcfromtimestamp(self.time).isoformat() + "Z"

    @property
    def value_btc(self) -> Decimal:
        return Decimal(self.value) / Decimal(10 ** 8)


@dataclass
class WalletData:
    """Holds fetched data for a Bitcoin wallet address."""

    address: str
    balance_satoshi: int = 0
    transactions: List[Transaction] = field(default_factory=list)

    @property
    def balance_btc(self) -> Decimal:
        return Decimal(self.balance_satoshi) / Decimal(10 ** 8)

    @property
    def transaction_count(self) -> int:
        return len(self.transactions)

    def to_dict(self) -> Dict:
        return {
            "address": self.address,
            "balance_satoshi": self.balance_satoshi,
            "balance_btc": f"{self.balance_btc:.8f}",
            "transaction_count": self.transaction_count,
            "transactions": [tx.to_dict() for tx in self.transactions],
        }


# ---------------------------------------------------------------------------
# Cache Layer
# ---------------------------------------------------------------------------


class WalletCache:
    """
    Thread-safe (async-safe) in-memory cache for WalletData.
    Prevents redundant API calls and duplicate concurrent fetches
    for the same address.
    """

    def __init__(self):
        self._store: Dict[str, WalletData] = {}
        self._locks: Dict[str, asyncio.Lock] = {}

    def _get_lock(self, address: str) -> asyncio.Lock:
        if address not in self._locks:
            self._locks[address] = asyncio.Lock()
        return self._locks[address]

    async def get(self, address: str) -> Optional[WalletData]:
        return self._store.get(address)

    async def set(self, address: str, data: WalletData) -> None:
        self._store[address] = data

    def get_lock(self, address: str) -> asyncio.Lock:
        return self._get_lock(address)

    def get_all(self) -> Dict[str, WalletData]:
        return self._store.copy()


# ---------------------------------------------------------------------------
# API Client
# ---------------------------------------------------------------------------


class BlockchainAPIClient:
    """
    Async HTTP client for Blockchain.com Explorer API.
    Handles connection pooling, concurrency limits, and basic rate-limiting.
    """

    def __init__(self, session: aiohttp.ClientSession, cache: WalletCache):
        self.session = session
        self.cache = cache
        self.semaphore = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
        self._last_request_time: Optional[float] = None

    async def _request(self, endpoint: str) -> Dict:
        """Execute a rate-limited GET request."""
        async with self.semaphore:
            # Simple client-side rate limiting
            if self._last_request_time is not None:
                elapsed = asyncio.get_event_loop().time() - self._last_request_time
                if elapsed < RATE_LIMIT_DELAY:
                    await asyncio.sleep(RATE_LIMIT_DELAY - elapsed)

            url = f"{BLOCKCHAIN_API_BASE}{endpoint}"
            logger.debug(f"GET {url}")

            try:
                async with self.session.get(url, timeout=REQUEST_TIMEOUT) as resp:
                    self._last_request_time = asyncio.get_event_loop().time()

                    if resp.status == 429:
                        logger.warning("HTTP 429 - Rate limited. Backing off 5s...")
                        await asyncio.sleep(5)
                        raise BlockchainAPIError("Rate limited by API")

                    if resp.status == 404:
                        raise BlockchainAPIError(f"Address/tx not found ({endpoint})")

                    if resp.status >= 400:
                        text = await resp.text()
                        raise BlockchainAPIError(f"HTTP {resp.status}: {text}")

                    return await resp.json()

            except aiohttp.ClientConnectorError as e:
                raise BlockchainAPIError(f"Connection error: {e}")
            except asyncio.TimeoutError:
                raise BlockchainAPIError(f"Request timeout: {endpoint}")

    async def fetch_wallet(self, address: str, limit: int = MAX_TX_PER_WALLET) -> WalletData:
        """
        Retrieve wallet balance + last *limit* transactions.
        Cached and deduplicated for concurrent callers.
        """
        # 1. Fast-path: already in cache
        cached = await self.cache.get(address)
        if cached is not None:
            logger.debug(f"Cache HIT for {address}")
            return cached

        # 2. Slow-path: acquire per-address lock so only one coroutine fetches it
        lock = self.cache.get_lock(address)
        async with lock:
            # Double-check after acquiring lock
            cached = await self.cache.get(address)
            if cached is not None:
                return cached

            logger.info(f"Fetching wallet: {address}")
            try:
                data = await self._request(f"/rawaddr/{address}?limit={limit}")

                wallet = WalletData(
                    address=address,
                    balance_satoshi=data.get("final_balance", 0),
                )

                for raw_tx in data.get("txs", [])[:limit]:
                    wallet.transactions.append(self._parse_tx(raw_tx))

                await self.cache.set(address, wallet)
                logger.info(
                    f"Fetched {wallet.transaction_count} tx(s) for {address} "
                    f"(balance={wallet.balance_btc:.8f} BTC)"
                )
                return wallet

            except BlockchainAPIError as exc:
                logger.error(f"Failed to fetch {address}: {exc}")
                # Return empty wallet so analysis can continue gracefully
                wallet = WalletData(address=address)
                await self.cache.set(address, wallet)
                return wallet

    def _parse_tx(self, raw: Dict) -> Transaction:
        """Convert raw Blockchain.com tx JSON into a Transaction dataclass."""
        tx_id = raw.get("hash", "unknown")
        time_val = raw.get("time")
        block_height = raw.get("block_height")

        # --- Inputs (senders) ------------------------------------------------
        inputs: List[str] = []
        for inp in raw.get("inputs", []):
            prev_out = inp.get("prev_out", {})
            addr = prev_out.get("addr")
            # Skip coinbase inputs and duplicates
            if addr and addr not in inputs:
                inputs.append(addr)

        # --- Outputs (receivers + values) -----------------------------------
        outputs: List[Dict] = []
        total_value = 0
        for out in raw.get("out", []):
            addr = out.get("addr")
            val = out.get("value", 0)
            if addr is not None:
                total_value += val
                outputs.append({
                    "address": addr,
                    "value_satoshi": val,
                    "value_btc": f"{Decimal(val) / Decimal(10 ** 8):.8f}",
                })

        return Transaction(
            tx_id=tx_id,
            inputs=inputs,
            outputs=outputs,
            value=total_value,
            time=time_val,
            block_height=block_height,
        )


# ---------------------------------------------------------------------------
# Analyzer (Business Logic)
# ---------------------------------------------------------------------------


class RecursiveAnalyzer:
    """
    Orchestrates the recursive transaction analysis.

    Flow:
      1. Fetch origin wallet (last 5 tx).
      2. Collect every unique sender address across those 5 tx.
      3. Concurrently fetch each sender wallet (last 5 tx).
      4. Return structured results.
    """

    def __init__(self, api: BlockchainAPIClient):
        self.api = api

    async def analyze(self, address: str) -> Dict:
        logger.info(f"=== Starting recursive analysis for {address} ===")

        # Step 1 — Origin wallet
        origin = await self.api.fetch_wallet(address)

        # Step 2 — Gather unique sender addresses (excluding origin itself)
        senders: Set[str] = set()
        for tx in origin.transactions:
            for sender in tx.inputs:
                if sender and sender != address:
                    senders.add(sender)

        logger.info(f"Discovered {len(senders)} unique sender wallet(s)")

        # Step 3 — Fetch all sender wallets concurrently
        sender_tasks = [self.api.fetch_wallet(addr) for addr in senders]
        sender_results = await asyncio.gather(*sender_tasks, return_exceptions=True)

        sender_wallets: List[WalletData] = []
        for result in sender_results:
            if isinstance(result, Exception):
                logger.warning(f"Skipping failed sender fetch: {result}")
                continue
            sender_wallets.append(result)

        # Step 4 — Build response payload
        return {
            "meta": {
                "analysis_timestamp": datetime.utcnow().isoformat() + "Z",
                "origin_address": address,
                "api_source": BLOCKCHAIN_API_BASE,
            },
            "origin_wallet": origin.to_dict(),
            "sender_wallets": [w.to_dict() for w in sender_wallets],
        }


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------


def validate_address(address: str) -> bool:
    """
    Basic format validation for main-net Bitcoin addresses.
    Covers:
      * P2PKH  (1...)
      * P2SH   (3...)
      * Bech32 (bc1...)
    """
    p2pkh = re.fullmatch(r"1[a-zA-HJ-NP-Z0-9]{25,34}", address)
    p2sh = re.fullmatch(r"3[a-zA-HJ-NP-Z0-9]{25,34}", address)
    bech32 = re.fullmatch(r"bc1[ac-hj-np-z02-9]{11,71}", address)
    return bool(p2pkh or p2sh or bech32)


def render_console(data: Dict) -> str:
    """Pretty-print analysis results to the terminal."""
    lines: List[str] = []
    meta = data["meta"]
    origin = data["origin_wallet"]
    senders = data["sender_wallets"]

    # Header
    lines.append("=" * 80)
    lines.append("  BITCOIN RECURSIVE TRANSACTION ANALYZER")
    lines.append("=" * 80)
    lines.append(f"Analyzed at : {meta['analysis_timestamp']}")
    lines.append(f"Origin addr : {meta['origin_address']}")
    lines.append(f"API source  : {meta['api_source']}")
    lines.append("")

    # Origin wallet
    lines.append("-" * 80)
    lines.append(f"ORIGIN WALLET  ▸  {origin['address']}")
    lines.append(f"  Balance     : {origin['balance_btc']} BTC  ({origin['balance_satoshi']} sat)")
    lines.append(f"  Transactions: {origin['transaction_count']}")
    lines.append("-" * 80)

    for idx, tx in enumerate(origin["transactions"], start=1):
        t = Transaction(**tx)
        lines.append("")
        lines.append(f"  [Tx {idx}] {t.tx_id}")
        lines.append(f"    Time       : {t.format_time()}")
        lines.append(f"    Value      : {t.value_btc:.8f} BTC")
        lines.append(f"    Block      : {t.block_height or 'Unconfirmed'}")
        lines.append(f"    Inputs     : {len(t.inputs)} sender(s)")
        for inp in t.inputs:
            lines.append(f"                 → {inp}")
        lines.append(f"    Outputs    : {len(t.outputs)} receiver(s)")
        for out in t.outputs:
            lines.append(f"                 → {out['address']}  ({out['value_btc']} BTC)")

    # Sender wallets
    lines.append("")
    lines.append("=" * 80)
    lines.append("  SENDER WALLETS (Recursive Analysis)")
    lines.append("=" * 80)

    if not senders:
        lines.append("  None found (likely coinbase or self-transfer tx).")

    for wallet_dict in senders:
        w = WalletData(**{k: v for k, v in wallet_dict.items() if k != "transactions"})
        w.transactions = [Transaction(**t) for t in wallet_dict["transactions"]]

        lines.append("")
        lines.append("-" * 80)
        lines.append(f"SENDER WALLET  ▸  {w.address}")
        lines.append(f"  Balance     : {w.balance_btc:.8f} BTC  ({w.balance_satoshi} sat)")
        lines.append(f"  Transactions: {w.transaction_count}")
        lines.append("-" * 80)

        for idx, tx in enumerate(w.transactions, start=1):
            t = tx
            lines.append("")
            lines.append(f"  [Tx {idx}] {t.tx_id}")
            lines.append(f"    Time       : {t.format_time()}")
            lines.append(f"    Value      : {t.value_btc:.8f} BTC")
            lines.append(f"    Block      : {t.block_height or 'Unconfirmed'}")
            if t.inputs:
                lines.append(f"    Inputs     : {len(t.inputs)} sender(s)")
                for inp in t.inputs[:5]:  # Cap display to avoid spam
                    lines.append(f"                 → {inp}")
                if len(t.inputs) > 5:
                    lines.append(f"                 … and {len(t.inputs) - 5} more")

    # Footer
    lines.append("")
    lines.append("=" * 80)
    lines.append("  ANALYSIS COMPLETE")
    lines.append("=" * 80)

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------


async def run():
    parser = argparse.ArgumentParser(
        description="Recursive Bitcoin Transaction Analyzer",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python bitcoin_analyzer.py 1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa
  python bitcoin_analyzer.py bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh
  python bitcoin_analyzer.py -o json -j result.json <address>
  python bitcoin_analyzer.py -v <address>          # verbose logging
        """,
    )
    parser.add_argument(
        "address",
        nargs="?",
        help="Bitcoin wallet address to analyze",
    )
    parser.add_argument(
        "--output", "-o",
        choices=["console", "json"],
        default="console",
        help="Output format (default: console)",
    )
    parser.add_argument(
        "--json-file", "-j",
        metavar="PATH",
        help="Also write JSON output to the specified file",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable DEBUG-level logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Resolve address
    address = args.address
    if not address:
        try:
            address = input("Enter Bitcoin wallet address: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit(0)

    if not address:
        logger.error("No address provided.")
        sys.exit(1)

    if not validate_address(address):
        logger.error(f"Invalid Bitcoin address: {address}")
        sys.exit(1)

    # Execute analysis
    cache = WalletCache()
    async with aiohttp.ClientSession() as session:
        api = BlockchainAPIClient(session, cache)
        analyzer = RecursiveAnalyzer(api)
        try:
            results = await analyzer.analyze(address)
        except Exception as exc:
            logger.exception("Unhandled exception during analysis")
            sys.exit(1)

    # Render / persist output
    if args.output == "json" or args.json_file:
        json_payload = json.dumps(results, indent=2)
        if args.json_file:
            with open(args.json_file, "w", encoding="utf-8") as fh:
                fh.write(json_payload)
            logger.info(f"JSON written to {args.json_file}")
        if args.output == "json":
            print(json_payload)
    else:
        print(render_console(results))


if __name__ == "__main__":
    asyncio.run(run())
