"""Check the downloaded data. Exits with an error if anything essential is wrong.

    python src/check_data.py
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DAY0, DAY1 = dt.date(2026, 3, 1), dt.date(2026, 4, 1)
problems = []


def check(ok, message):
    print(("ok    " if ok else "FAIL  ") + message)
    if not ok:
        problems.append(message)


def days(a, b):
    return [a + dt.timedelta(i) for i in range((b - a).days + 1)]


def load(folder, wanted, unit, column):
    frames, missing, wrong = [], [], []
    for d in wanted:
        f = ROOT / "data" / folder / f"{d}.parquet"
        if not f.exists():
            missing.append(str(d))
            continue
        x = pd.read_parquet(f)
        x["time"] = pd.to_datetime(x[column], unit=unit, utc=True)
        if len(x) == 0 or set(x.time.dt.date) != {d}:
            wrong.append(str(d))
        frames.append(x)
    check(not missing, f"{folder}: all {len(wanted)} days present {missing or ''}")
    check(not wrong, f"{folder}: every row is on the right UTC day {wrong or ''}")
    return pd.concat(frames, ignore_index=True)


pm = load("polymarket", days(DAY0, DAY1), "s", "block_timestamp")
op = load("deribit", days(DAY0 - dt.timedelta(1), DAY1), "ms", "timestamp")

print("\nPolymarket")
check(pm.p_event.between(0, 1).all(), "prices are between 0 and 1")
check((pm.usdc_amount >= 0).all(), "no negative trade sizes")
TARGET = r"^(?:will-bitcoin-(?:reach|dip-to)|bitcoin-above)-\d"
ours = pm[pm.market_slug.str.contains(TARGET)]            # the bets we study; side bets may be messier
core = ours[["market_slug", "block_timestamp", "taker", "p_event", "close_at"]]
check(core.isna().sum().sum() == 0, "no missing values in the essential columns")
axis = ours.groupby("condition_id")[["outcome_seq", "outcome_label"]].apply(
    lambda g: g.drop_duplicates().set_index("outcome_seq").outcome_label.get(1, "Yes"))
check((axis == "Yes").all(), "p_event always refers to the 'Yes' side")
conflict = pm.groupby("condition_id").winning_outcome_label.nunique().max()
check(conflict <= 1, "no market has two different winners")

print("\nDeribit")
check(not op.trade_id.duplicated().any(), "no duplicate trades")
check(op[["instrument_name", "iv", "price", "index_price"]].notna().all().all(), "no missing values")
check((op.price > 0).all() and (op.index_price > 0).all(), "prices are positive")
check(op.instrument_name.str.fullmatch(r"BTC-\d{1,2}[A-Z]{3}\d{2}-\d+-[CP]").all(), "instrument names all parse")
bad_iv = (~op.iv.between(5, 400)).sum()
print(f"note  {bad_iv} trades ({bad_iv / len(op):.2%}) have an implied volatility outside 5-400%")

touch = pm[pm.market_slug.str.contains(r"^will-bitcoin-(?:reach|dip-to)-")]
above = pm[pm.market_slug.str.contains(r"^bitcoin-above-")]
daily = pd.DataFrame({
    "polymarket": pm.groupby(pm.time.dt.date).size(),
    "touch bets": touch.groupby(touch.time.dt.date).size(),
    "options": op.groupby(op.time.dt.date).size(),
}).fillna(0).astype(int)
gap = pd.DataFrame({
    "polymarket": pm.sort_values("time").groupby(pm.time.dt.date).time.apply(lambda t: t.diff().max()),
    "options": op.sort_values("time").groupby(op.time.dt.date).time.apply(lambda t: t.diff().max()),
})
print("\nTrades per day\n" + daily.to_string())
print("\nLongest gap without a trade\n" + gap.max().to_string())
orders = pm.drop_duplicates(["condition_id", "block_timestamp", "taker", "D"])
print(f"\nPolymarket rows {len(pm):,} | distinct orders {len(orders):,} | fully identical rows {pm.duplicated().mean():.1%}")
print(f"touch bets: {touch.condition_id.nunique()} markets, {len(touch):,} rows | 'above' bets: {above.condition_id.nunique()} markets, {len(above):,} rows")
print(f"Deribit trades {len(op):,} | Bitcoin index {op.index_price.min():,.0f} to {op.index_price.max():,.0f}")
sys.exit(1 if problems else 0)
