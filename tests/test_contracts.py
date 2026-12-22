import datetime as dt

from contracts import parse


def utc(*a):
    return dt.datetime(*a, tzinfo=dt.timezone.utc)


def check(slug, kind, level, start, end, window):
    c = parse(slug, 2026)
    assert c is not None, slug
    assert (c.kind, c.level, c.start, c.end, c.window) == (kind, level, start, end, window), (slug, c)


def test_month_crosses_daylight_saving():
    # New York is UTC-5 on 1 March but UTC-4 on 1 April
    check("will-bitcoin-reach-80k-in-march-2026", "reach", 80000, utc(2026, 3, 1, 5), utc(2026, 4, 1, 4), "month")

def test_december_rolls_into_next_year():
    check("will-bitcoin-reach-80k-in-december-2026", "reach", 80000, utc(2026, 12, 1, 5), utc(2027, 1, 1, 5), "month")

def test_week():
    check("will-bitcoin-dip-to-62k-march-16-22", "dip", 62000, utc(2026, 3, 16, 4), utc(2026, 3, 23, 4), "week")

def test_week_containing_the_clock_change_is_one_hour_short():
    c = parse("will-bitcoin-reach-74k-march-2-8", 2026)
    assert c.end - c.start == dt.timedelta(days=7) - dt.timedelta(hours=1)

def test_week_across_months_and_years():
    check("will-bitcoin-reach-72k-february-23-march-1", "reach", 72000, utc(2026, 2, 23, 5), utc(2026, 3, 2, 5), "week")
    check("will-bitcoin-reach-72k-december-28-january-3", "reach", 72000, utc(2025, 12, 28, 5), utc(2026, 1, 4, 5), "week")

def test_day_before_and_after_clock_change():
    check("will-bitcoin-dip-to-67000-on-march-6", "dip", 67000, utc(2026, 3, 6, 5), utc(2026, 3, 7, 5), "day")
    check("will-bitcoin-reach-70k-on-march-12", "reach", 70000, utc(2026, 3, 12, 4), utc(2026, 3, 13, 4), "day")

def test_deadline_ignores_random_ending():
    end = utc(2027, 1, 1, 5)
    check("will-bitcoin-reach-160000-by-december-31-2026-934-934-164", "reach", 160000, None, end, "deadline")
    check("will-bitcoin-dip-to-5000-by-december-31-2026-jy3n-991-141-345", "dip", 5000, None, end, "deadline")

def test_random_ending_is_not_a_year():
    check("will-bitcoin-dip-to-60000-in-february-694", "dip", 60000, utc(2026, 2, 1, 5), utc(2026, 3, 1, 5), "month")

def test_above_defaults_to_noon_new_york():
    check("bitcoin-above-70k-on-march-1", "above", 70000, None, utc(2026, 3, 1, 17), "instant")
    check("bitcoin-above-70k-on-march-16", "above", 70000, None, utc(2026, 3, 16, 16), "instant")

def test_above_with_a_time():
    check("bitcoin-above-70200-on-march-23-2026-6am-et", "above", 70200, None, utc(2026, 3, 23, 10), "instant")
    check("bitcoin-above-66800-on-april-1-2026-12am-et", "above", 66800, None, utc(2026, 4, 1, 4), "instant")
    check("bitcoin-above-112pt5k-on-august-21-at-4pm-et", "above", 112500, None, utc(2026, 8, 21, 20), "instant")
    check("bitcoin-above-68400-on-march-19-10pm-et", "above", 68400, None, utc(2026, 3, 20, 2), "instant")

def test_millions():
    assert parse("will-bitcoin-reach-1m-by-december-31-2026", 2026).level == 1_000_000

def test_other_bets_are_ignored():
    for s in ["bitcoin-etf-flows-on-march-12", "will-bitcoin-hit-60k-or-80k-first-965", "bitcoin-all-time-high-by-june-30-2026",
              "will-the-bitcoin-volatility-index-dip-to-40-by-april-30", "microstrategy-sells-any-bitcoin-by-june-30-2026",
              "will-bitcoin-reach-80k-on-february-31", "will-bitcoin-reach-80k-march-22-16", "will-bitcoin-dominance-hit-70-before-2027"]:
        assert parse(s, 2026) is None, s


def test_ethereum_bets_use_the_same_rules():
    check("will-ethereum-reach-3800-november-10-16", "reach", 3800, utc(2026, 11, 10, 5), utc(2026, 11, 17, 5), "week")
    check("will-ethereum-dip-to-1600-in-march-2026", "dip", 1600, utc(2026, 3, 1, 5), utc(2026, 4, 1, 4), "month")
    check("will-ethereum-reach-2150-on-march-9", "reach", 2150, utc(2026, 3, 9, 4), utc(2026, 3, 10, 4), "day")
    check("will-ethereum-dip-to-3000-by-december-31", "dip", 3000, None, utc(2027, 1, 1, 5), "deadline")
    assert parse("ethereum-above-2400-on-march-10", 2026).kind == "above"
    for s in ["ethereum-all-time-high-by-march-31-2026", "ethereum-etf-flows-on-november-12", "will-solana-reach-200-in-march"]:
        assert parse(s, 2026) is None, s


def test_joined_day_ranges_and_weeks_into_the_next_month():
    check("will-bitcoin-dip-to-102k-september-814", "dip", 102000, utc(2026, 9, 8, 4), utc(2026, 9, 15, 4), "week")
    check("will-bitcoin-dip-to-100k-september-17", "dip", 100000, utc(2026, 9, 1, 4), utc(2026, 9, 8, 4), "week")
    check("will-bitcoin-dip-to-100k-august-2531-292", "dip", 100000, utc(2026, 8, 25, 4), utc(2026, 9, 1, 4), "week")
    check("will-bitcoin-reach-90k-january-26-1", "reach", 90000, utc(2026, 1, 26, 5), utc(2026, 2, 2, 5), "week")
    assert parse("will-bitcoin-reach-80k-march-22-16", 2026) is None       # not a week
