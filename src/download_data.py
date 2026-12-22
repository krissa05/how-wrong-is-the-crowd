"""Download one month (default March 2026, see period.py) of prediction-market trades and Deribit option trades
for one coin (default Bitcoin; ASSET=eth for Ethereum).

    python src/download_data.py polymarket
    python src/download_data.py deribit

Safe to stop and restart: finished days are skipped.
"""
import datetime as dt
import hashlib
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from period import ASSET, DERIBIT, SUFFIX, deribit_days, polymarket_days

ROOT = Path(__file__).resolve().parents[1]
POLY, DERI = ROOT / "data" / ("polymarket" + SUFFIX), ROOT / "data" / ("deribit" + SUFFIX)
WORDS = {"btc": "bitcoin|btc", "eth": "ethereum"}[ASSET]

# Pinned to one version of the dataset so results can be reproduced.
HF, REV = "datasets/TimeSeventeen/Polymarket-v1", "6d1bcd5279cbbd8e833feaeba9a56a0aee139144"
COLUMNS = ["market_slug", "condition_id", "block_timestamp", "maker", "taker", "p_event", "D", "outcome_seq", "outcome_label",
           "usdc_amount", "fee_usdc", "opens_at", "close_at", "resolved_at", "resolution_status",
           "winning_outcome_label"]


def get(url, body=None, tries=5):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, body, {"Content-Type": "application/json"} if body else {})
            return urllib.request.urlopen(req, timeout=120)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429 or i == tries - 1:
                raise
            time.sleep(2 ** i)


def get_json(url, body=None, tries=5):
    """Like get, but also retries when the connection drops while reading the reply."""
    for i in range(tries):
        try:
            with get(url, body) as r:
                return json.load(r)
        except (TimeoutError, ConnectionError, http.client.HTTPException, json.JSONDecodeError):
            if i == tries - 1:
                raise
            time.sleep(2 ** i)


def save(df, path):
    """Write to a temporary name first, so a crash never leaves a half-written file."""
    tmp = path.with_suffix(".tmp")
    df.to_parquet(tmp, index=False)
    os.replace(tmp, path)


def coin_rows(raw):
    """Keep this coin's bets, minus the 5-minute/hourly/daily 'up or down' coin-flips."""
    f, parts = pq.ParquetFile(raw), []
    for batch in f.iter_batches(columns=COLUMNS, batch_size=200_000):
        slug = batch.column("market_slug")
        keep = pc.and_(pc.match_substring_regex(slug, WORDS),
                       pc.invert(pc.match_substring_regex(slug, "up-or-down|updown")))
        parts.append(batch.filter(pc.fill_null(keep, False)).to_pandas())
    return pd.concat(parts, ignore_index=True), f.metadata.num_rows


def polymarket(days):
    POLY.mkdir(parents=True, exist_ok=True)
    paths = [f"daily_aligned/{d:%Y_%m_%d}.parquet" for d in days]
    info = get_json(f"https://huggingface.co/api/{HF}/paths-info/{REV}", json.dumps({"paths": paths}).encode())
    sha = {x["path"]: x["lfs"]["oid"] for x in info}
    for d, p in zip(days, paths):
        out, raw = POLY / f"{d}.parquet", POLY / f"{d}.raw.tmp"
        if out.exists():
            continue
        if p not in sha:                      # the dataset ends on 28 April 2026
            print(f"{d}  not in the dataset, skipped", flush=True)
            continue
        for attempt in range(4):
            h = hashlib.sha256()
            try:
                with get(f"https://huggingface.co/{HF}/resolve/{REV}/{p}") as r, open(raw, "wb") as w:
                    while chunk := r.read(1 << 20):
                        h.update(chunk)
                        w.write(chunk)
                if h.hexdigest() == sha[p]:
                    break
                print(f"{d}  bad checksum, retrying", flush=True)
            except (OSError, http.client.HTTPException) as e:
                print(f"{d}  {type(e).__name__}, retrying", flush=True)
                time.sleep(5 * (attempt + 1))
        else:
            raw.unlink(missing_ok=True)
            sys.exit(f"{d}: download failed. Run the command again to resume.")
        df, n = coin_rows(raw)
        save(df, out)
        raw.unlink()
        print(f"{d}  kept {len(df):>7,} of {n:>9,} rows", flush=True)


def deribit(days):
    DERI.mkdir(parents=True, exist_ok=True)
    for d in days:
        out = DERI / f"{d}.parquet"
        if out.exists():
            continue
        t0 = int(dt.datetime(d.year, d.month, d.day, tzinfo=dt.timezone.utc).timestamp() * 1000)
        start, end, seen = t0, t0 + 86_400_000 - 1, {}
        while True:
            u = (f"https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time?currency={DERIBIT}"
                 f"&kind=option&start_timestamp={start}&end_timestamp={end}&count=1000&sorting=asc")
            r = get_json(u)["result"]
            new = [t for t in r["trades"] if t["trade_id"] not in seen]
            seen.update((t["trade_id"], t) for t in new)
            if not r["has_more"]:
                break
            if not new:
                sys.exit(f"{d}: paging is stuck at {start}")
            start = r["trades"][-1]["timestamp"]      # inclusive: duplicates are dropped by trade_id
            time.sleep(0.1)
        save(pd.DataFrame(seen.values()), out)
        print(f"{d}  {len(seen):>6,} option trades", flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "deribit":
        deribit(deribit_days())
    elif what == "polymarket":
        polymarket(polymarket_days())
    else:
        sys.exit(__doc__)
