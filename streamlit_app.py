"""Dashboard: how wrong is the crowd?   streamlit run streamlit_app.py

Reads only the small files in app_data/ (made by src/export_app_data.py).
"""
import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "app_data"
REPO = "https://github.com/krissa05/how-wrong-is-the-crowd"
BLUE, ORANGE, GREY = "#3F7FD9", "#D1603D", "#8A8A8A"
WINDOWS = {"day": "Day", "week": "Week", "month": "Month", "deadline": "Long-dated"}

st.set_page_config(page_title="How wrong is the crowd?", layout="wide")


@st.cache_data
def load():
    hours = pd.read_parquet(DATA / "hours.parquet")
    bets = pd.read_parquet(DATA / "bets.parquet")
    summary = json.loads((DATA / "summary.json").read_text())
    return hours, bets, summary


hours, bets, summary = load()
POOLS = {"all": "All months together", "holdout": "All holdout months"}
MONTHS = {m: f"{pd.Timestamp(m):%B %Y}" + (" (design month)" if m == "2026-03" else "") for m in sorted(set(summary) - set(POOLS))}

# --- The answer, first ------------------------------------------------------

st.title("How wrong is the crowd?")
st.markdown(
    "Prediction markets let people bet on whether **Bitcoin will reach or dip to a price**. Earlier studies "
    "call these bets *mispriced* because they differ from a textbook formula. Here every bet is checked against "
    "what **Bitcoin options** imply, every hour.")
st.markdown("#### Almost none of the reported mispricing can be proven. Most of it could just be the formula being wrong.")

month = st.selectbox("Months shown", [*POOLS, *MONTHS], format_func={**POOLS, **MONTHS}.get)
s = summary[month]
iv = s["intervals"]


def interval(key, fmt):
    est, lo, hi = iv[key]
    return f"95% interval {fmt(lo)} to {fmt(hi)}"


pct = lambda x: f"{100 * x:.1f}%"


c = st.columns(4)
c[0].metric("Gap from textbook", f"{s['gap_simple_pts']:.1f} pts",
            help="Average distance between the market price and the simple formula, in cents per $1 bet.")
c[0].caption(interval("headline | average gap from simple formula (pts)", "{:.1f}".format))
c[1].metric("Gap that is provably real", f"{s['certainly_real_pts']:.3f} pts",
            help="How far prices sit outside what any no-jump model allows, after trading costs.")
c[1].caption(interval("headline | average gap certainly real (pts)", "{:.3f}".format))
c[2].metric("Outside model-free limits", f"{100 * s['outside_limits']:.1f}%",
            help="Share of bet-hours priced outside the limits after costs.")
c[2].caption(interval("headline | outside model-free limits", pct))
c[3].metric("Outside realistic models", f"{100 * s['outside_models']:.1f}%",
            help="Share of bet-hours outside the range of Heston, Bates and local volatility, after costs.")
c[3].caption(interval("headline | outside realistic models", pct))
st.caption(f"{s['bet_hours']:,} bet-hours across {s['bets']} bets. Intervals: moving-block bootstrap over days.")

# --- One bet through time ---------------------------------------------------

st.divider()
st.subheader("Look at one bet")
f0, f1, f2 = st.columns([1.3, 1, 3])
options = list(MONTHS) if month in POOLS else [month]
bet_month = f0.selectbox("Month of the bet", options, format_func=MONTHS.get,
                         index=options.index("2026-03") if "2026-03" in options else 0)
b = bets[bets.month == bet_month]
windows = [w for w in WINDOWS if w in set(b.window)]
window = f1.selectbox("Length", windows, format_func=WINDOWS.get, index=windows.index("month") if "month" in windows else 0)
b = b[b.window == window].sort_values(["kind", "level"])
default = int(b.reset_index(drop=True).outside_models.idxmax())
pick = f2.selectbox("Bet", b.condition_id, index=default, format_func=dict(zip(b.condition_id, b.title)).get)
bet = b.set_index("condition_id").loc[pick]
h = hours[(hours.month == bet_month) & (hours.condition_id == pick)].sort_values("H")
h = h.assign(**{c: 100 * h[c] for c in ["market", "lower", "upper", "band_low", "band_high", "simple"]})

swatch = ("<span style='display:inline-block;width:14px;height:10px;background:{};opacity:{};"
          "margin:0 6px 0 16px;border-radius:2px'></span>{}")
line = "<span style='display:inline-block;width:16px;border-top:{} {};margin:0 6px 3px 16px'></span>{}"
st.markdown(swatch.format(BLUE, 0.28, "Model-free limits") + swatch.format(BLUE, 0.55, "Range of three realistic models")
            + line.format("2px solid", ORANGE, "Market price") + line.format("2px dashed", GREY, "Textbook formula"),
            unsafe_allow_html=True)

x = alt.X("H:T", title=None, axis=alt.Axis(format="%d %b", grid=False))
y_scale = alt.Scale(domain=[0, max(5.0, min(100.0, float(h[["market", "band_high", "simple"]].max().max()) * 1.3))],
                    clamp=True)
y = alt.Y("lower:Q", title="Price (cents per $1)", scale=y_scale)
nearest = alt.selection_point(nearest=True, on="pointerover", fields=["H"], empty=False)
tip = [alt.Tooltip("H:T", title="Hour (UTC)", format="%d %b %H:%M"),
       alt.Tooltip("market:Q", title="Market", format=".1f"),
       alt.Tooltip("band_low:Q", title="Models, low", format=".1f"),
       alt.Tooltip("band_high:Q", title="Models, high", format=".1f"),
       alt.Tooltip("lower:Q", title="Limit, low", format=".1f"),
       alt.Tooltip("upper:Q", title="Limit, high", format=".1f"),
       alt.Tooltip("simple:Q", title="Textbook", format=".1f")]
base = alt.Chart(h).encode(x=x)
chart = alt.layer(
    base.mark_area(color=BLUE, opacity=0.28, interpolate="step-after").encode(y=y, y2="upper:Q"),
    base.mark_area(color=BLUE, opacity=0.55, interpolate="step-after").encode(
        y=alt.Y("band_low:Q", scale=y_scale), y2="band_high:Q"),
    base.mark_line(color=GREY, strokeDash=[5, 4], strokeWidth=1.5).encode(y=alt.Y("simple:Q", scale=y_scale)),
    base.mark_line(color=ORANGE, strokeWidth=2).encode(y=alt.Y("market:Q", scale=y_scale)),
    base.mark_rule(color=GREY).encode(opacity=alt.condition(nearest, alt.value(0.6), alt.value(0)), tooltip=tip)
        .add_params(nearest),
    base.mark_point(color=ORANGE, filled=True, size=70, stroke="white", strokeWidth=2)
        .encode(y=alt.Y("market:Q", scale=y_scale), opacity=alt.condition(nearest, alt.value(1), alt.value(0))),
).properties(height=340)
st.altair_chart(chart, use_container_width=True)

result = {"Yes": "It **happened**.", "No": "It **did not happen**."}.get(bet.winner, "It had **not settled** yet.")
st.markdown(f"{result} Over {int(bet.hours)} hours with enough trading, the price sat outside the models' range "
            f"**{100 * bet.outside_models:.0f}%** of the time and outside the model-free limits "
            f"**{100 * bet.outside_limits:.0f}%** of the time, after costs.")

level = alt.Chart(pd.DataFrame({"level": [bet.level]})).mark_rule(color=ORANGE, strokeDash=[4, 3]).encode(y="level:Q")
spot = alt.Chart(h).mark_line(color=BLUE, strokeWidth=1.5).encode(
    x=x, y=alt.Y("spot:Q", title="Bitcoin (USD)", scale=alt.Scale(zero=False)),
    tooltip=[alt.Tooltip("H:T", title="Hour (UTC)", format="%d %b %H:%M"), alt.Tooltip("spot:Q", title="Bitcoin", format=",.0f")])
st.caption(f"Bitcoin's price, with the bet's level of ${bet.level:,.0f} dashed")
st.altair_chart((spot + level).properties(height=160), use_container_width=True)

with st.expander("Show the numbers as a table"):
    st.dataframe(h[["H", "market", "band_low", "band_high", "lower", "upper", "simple", "spot"]].rename(columns={
        "H": "hour (UTC)", "market": "market", "band_low": "models low", "band_high": "models high",
        "lower": "limit low", "upper": "limit high", "simple": "textbook", "spot": "Bitcoin"}).round(2),
        hide_index=True, use_container_width=True)

# --- How to read it ---------------------------------------------------------

st.divider()
st.subheader("How to read this")
st.markdown("""
- **Model-free limits (light band).** Using only option prices, you can build a portfolio that always pays at least
  as much as the bet, and another that never pays more. If a bet costs more than the first or less than the second,
  that is free money, whatever model is right. Prices almost never leave this band once trading costs are counted.
- **Realistic models (dark band).** Heston, Bates and local volatility, each fitted to the same options every hour.
  Prices outside this band are mispriced only if you trust these models. How often that happens, and whether prices
  are too high or too low, changes from month to month.
- **Can you make money?** Trading one hour later and paying the spread, no rule earns a profit that can be told apart
  from zero over all months together.
""")
st.caption(f"[Code, method and the full write-up]({REPO}). Data: Polymarket trades via the TimeSeventeen/Polymarket-v1 "
           "dataset (CC-BY 4.0), Deribit option trades, Binance prices. Not investment advice.")
