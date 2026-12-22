"""Which month and which coin to work on. March 2026 Bitcoin is the design sample;
every other month, and every Ethereum month, is a holdout.

    MONTH=2026-02 python src/contracts.py        (PowerShell: $env:MONTH = "2026-02")
    ASSET=eth MONTH=2026-02 python src/contracts.py

Outputs for March Bitcoin keep their plain names (data/contracts.parquet); other months
get the month added (data/contracts_2026-02.parquet) and Ethereum gets "_eth"
(data/contracts_2026-02_eth.parquet), so nothing is overwritten.
"""
import datetime as dt
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESIGN = "2026-03"
MONTH = os.environ.get("MONTH", DESIGN)
# coin: name in titles, word in Polymarket bet names, Deribit currency, Binance symbol
ASSETS = {"btc": ("Bitcoin", "bitcoin", "BTC", "BTCUSDT"), "eth": ("Ethereum", "ethereum", "ETH", "ETHUSDT")}
ASSET = os.environ.get("ASSET", "btc")
COIN, SLUG, DERIBIT, BINANCE = ASSETS[ASSET]
SUFFIX = "" if ASSET == "btc" else "_" + ASSET
FIRST = dt.date.fromisoformat(MONTH + "-01")
NEXT = (FIRST + dt.timedelta(days=32)).replace(day=1)
TAG = ("" if MONTH == DESIGN else "_" + MONTH) + SUFFIX
NAME = FIRST.strftime("%B %Y")


def days(a, b):
    """Every date from a to b, both included."""
    return [a + dt.timedelta(i) for i in range((b - a).days + 1)]


def polymarket_days():
    return days(FIRST, NEXT)                                   # the month, plus the morning after


def deribit_days():
    return days(FIRST - dt.timedelta(1), NEXT)                 # one spare day each side for lookbacks


def daily_files(folder, wanted):
    return [ROOT / "data" / (folder + SUFFIX) / f"{d}.parquet" for d in wanted]


def data(name, ext="parquet"):
    return ROOT / "data" / f"{name}{TAG}.{ext}"


def result(name, ext="csv"):
    return ROOT / "results" / f"{name}{TAG}.{ext}"


def candles_path():
    """Binance one-minute candles for this coin and month."""
    return data(f"binance/{BINANCE.lower()}_1m")
