"""Step 2: turn bet names into contracts (type, level, start, end).

    python src/contracts.py        builds data/contracts.parquet from the downloaded trades

Names give dates in New York time, so everything is converted to UTC here, once.
"""
import datetime as dt
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from period import SLUG, daily_files, data, polymarket_days

ROOT = Path(__file__).resolve().parents[1]
NEW_YORK, UTC = ZoneInfo("America/New_York"), dt.timezone.utc
MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}

MONTH = "(" + "|".join(MONTHS) + ")"
YEAR = r"(?:-(20\d\d))?"
LEVEL = r"(\d+(?:pt\d+)?)([km]?)"
JUNK = r"(?:-\d{3}|-[a-z0-9]{4})*"          # random endings such as -674-923 or -jy3n

COINS = "(?:bitcoin|ethereum)"
TOUCH = re.compile(rf"will-{COINS}-(reach|dip-to)-{LEVEL}-(.+)")
ABOVE = re.compile(rf"{COINS}-above-{LEVEL}-on-{MONTH}-(\d\d?){YEAR}(?:-(?:at-)?(\d\d?)(am|pm)-et)?{JUNK}")
WINDOWS = {
    "month": re.compile(rf"in-{MONTH}{YEAR}{JUNK}"),
    "day": re.compile(rf"on-{MONTH}-(\d\d?){YEAR}{JUNK}"),
    "deadline": re.compile(rf"by-{MONTH}-(\d\d?){YEAR}{JUNK}"),
    "week": re.compile(rf"{MONTH}-(\d\d?)-(?:{MONTH}-)?(\d\d?){YEAR}{JUNK}"),
    "joined": re.compile(rf"{MONTH}-(\d{{2,4}}){YEAR}{JUNK}"),    # september-814 means 8 to 14 September
}


@dataclass(frozen=True)
class Contract:
    kind: str                         # "reach", "dip" or "above"
    level: float                      # in dollars
    start: Optional[dt.datetime]      # first moment that counts (UTC); None if the name does not say
    end: dt.datetime                  # last moment that counts (UTC)
    window: str                       # "month", "week", "day", "deadline" or "instant"


def dollars(number, suffix):
    value = float(number.replace("pt", "."))         # 112pt5k means 112.5 thousand
    return round(value * {"": 1, "k": 1e3, "m": 1e6}[suffix], 2)


def ny(year, month, day, hour=0):
    """New York clock time as UTC. Handles daylight saving automatically."""
    return dt.datetime(year, month, day, hour, tzinfo=NEW_YORK).astimezone(UTC)


def next_midnight(year, month, day):
    d = dt.date(year, month, day) + dt.timedelta(1)
    return ny(d.year, d.month, d.day)


def week(kind, level, m1, d1, m2, d2, y2):
    y1 = y2 - 1 if m1 > m2 else y2                    # December to January
    start, end = ny(y1, m1, d1), next_midnight(y2, m2, d2)
    if dt.timedelta(0) < end - start <= dt.timedelta(days=15):
        return Contract(kind, level, start, end, "week")
    return None


def parse(slug, year):
    """Return a Contract, or None if this is not a bet we study. `year` is used when the name omits it."""
    try:
        if m := ABOVE.fullmatch(slug):
            num, suf, mon, day, y, hour, ampm = m.groups()
            h = 12 if hour is None else int(hour) % 12 + (12 if ampm == "pm" else 0)
            return Contract("above", dollars(num, suf), None, ny(int(y or year), MONTHS[mon], int(day), h), "instant")

        if not (m := TOUCH.fullmatch(slug)):
            return None
        kind, num, suf, rest = m.groups()
        kind, level = kind.split("-")[0], dollars(num, suf)

        if m := WINDOWS["month"].fullmatch(rest):
            y, mon = int(m[2] or year), MONTHS[m[1]]
            after = ny(y + mon // 12, mon % 12 + 1, 1)
            return Contract(kind, level, ny(y, mon, 1), after, "month")
        if m := WINDOWS["day"].fullmatch(rest):
            date = int(m[3] or year), MONTHS[m[1]], int(m[2])
            return Contract(kind, level, ny(*date), next_midnight(*date), "day")
        if m := WINDOWS["deadline"].fullmatch(rest):
            return Contract(kind, level, None, next_midnight(int(m[3] or year), MONTHS[m[1]], int(m[2])), "deadline")
        if m := WINDOWS["week"].fullmatch(rest):
            m1, d1, d2, y2 = MONTHS[m[1]], int(m[2]), int(m[4]), int(m[5] or year)
            m2 = MONTHS[m[3]] if m[3] else m1 % 12 + 1 if d2 < d1 else m1   # january-26-1 ends on 1 February
            return week(kind, level, m1, d1, m2, d2, y2)
        if m := WINDOWS["joined"].fullmatch(rest):
            digits, m1, y = m[2], MONTHS[m[1]], int(m[3] or year)
            for i in range(1, len(digits)):           # the split that gives a seven-day week
                d1, d2 = int(digits[:i]), int(digits[i:])
                if digits[i] != "0" and d2 - d1 == 6:
                    return week(kind, level, m1, d1, m1, d2, y)
    except ValueError:                                # impossible dates such as 31 February
        pass
    return None


def build():
    import pandas as pd
    cols = ["market_slug", "condition_id", "opens_at", "close_at", "outcome_seq", "outcome_label",
            "resolution_status", "winning_outcome_label"]
    files = [f for f in daily_files("polymarket", polymarket_days()) if f.exists()]
    if not files:
        sys.exit("No data found. Run: python src/download_data.py polymarket")
    t = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    m = t.groupby("condition_id").agg(slug=("market_slug", "first"), opens_at=("opens_at", "first"),
                                      close_at=("close_at", "first"), trades=("market_slug", "size"),
                                      winner=("winning_outcome_label", "first")).reset_index()
    parsed = [parse(s, c.tz_convert(NEW_YORK).year if pd.notna(c) else 0) for s, c in zip(m.slug, m.close_at)]
    for f in Contract.__dataclass_fields__:
        m[f] = [getattr(p, f) if p else None for p in parsed]
    for f in ("start", "end"):
        m[f] = pd.to_datetime(m[f], utc=True)

    wanted = m.slug.str.contains(rf"^(?:will-{SLUG}-(?:reach|dip-to)|{SLUG}-above)-\d")
    ok = m.kind.notna() & m.slug.str.startswith((f"will-{SLUG}-", f"{SLUG}-above-"))
    print(f"target bets {wanted.sum():,} | parsed {(wanted & ok).sum():,} ({(wanted & ok).sum() / wanted.sum():.1%})")
    for s in m.slug[wanted & ~ok]:
        print("  could not parse:", s)
    late = ok & (m.end != m.close_at)
    print(f"end time from the name differs from the platform's close time: {late.sum()}")
    print(m[late][["slug", "end", "close_at"]].head(10).to_string() if late.any() else "", end="")
    print("\nBets by type and window\n" + m[ok].pivot_table(index="kind", columns="window", values="trades",
                                                            aggfunc="size", fill_value=0).to_string())
    out = m[ok].reset_index(drop=True)
    out.to_parquet(data("contracts"), index=False)
    print(f"\nsaved {len(out):,} contracts")


if __name__ == "__main__":
    build()
