"""One-day pilot: Polymarket BTC touch bets vs Deribit options, 16 Mar 2026. Public archives only."""
import io, json, re, sys, urllib.request, datetime as dt
import numpy as np, pandas as pd
from pricing import *
UTC = dt.timezone.utc; DAY = dt.datetime(2026, 3, 16, tzinfo=UTC); YEAR = 365 * 86400
get = lambda u: urllib.request.urlopen(u, timeout=200).read()

def polymarket():
    u = f"https://huggingface.co/datasets/TimeSeventeen/Polymarket-v1/resolve/main/daily_aligned/{DAY:%Y_%m_%d}.parquet"
    d = pd.read_parquet(io.BytesIO(get(u)), columns=["market_slug","block_timestamp","outcome_seq","outcome_label","p_event","usdc_amount","close_at"])
    m = d.market_slug.fillna("").str.extract(r"^will-bitcoin-(reach|dip-to)-(\d+)(?:pt(\d+))?k-(in-march-2026|march-\d+-\d+)")
    d["kind"], d["B"] = m[0], pd.to_numeric(m[1]+"."+m[2].fillna("0"))*1000
    return d[d.kind.notna()].copy()

def deribit(t1, hours=12):
    out, end, start = [], int(t1.timestamp()*1000), int((t1-dt.timedelta(hours=hours)).timestamp()*1000)
    while True:
        u = ("https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time?currency=BTC&kind=option"
             f"&start_timestamp={start}&end_timestamp={end}&count=1000&sorting=desc")
        r = json.loads(get(u))["result"]; out += r["trades"]
        if not r["has_more"] or not r["trades"]: break
        end = min(x["timestamp"] for x in r["trades"]) - 1
    d = pd.DataFrame(out).drop_duplicates("trade_id")
    p = d.instrument_name.str.split("-", expand=True)
    d["exp"] = pd.to_datetime(p[1], format="%d%b%y", utc=True) + pd.Timedelta(hours=8)
    d["K"], d["cp"] = pd.to_numeric(p[2]), p[3]
    return d

def surface(tr, now):
    """One SVI smile per expiry from the latest trade on each OTM instrument."""
    out = {}
    for e, g in tr.groupby("exp"):
        T = (e - now).total_seconds() / YEAR
        if T < 2/365: continue
        g = g[((g.cp=="C")&(g.K>=g.index_price))|((g.cp=="P")&(g.K<g.index_price))]
        g = g.sort_values("timestamp").groupby("instrument_name").tail(1)
        if len(g) < 7: continue
        S = tr.sort_values("timestamp").index_price.iloc[-1]
        q = fit_svi(np.log(g.K/S), g.iv/100, T)
        rmse = float(np.sqrt(np.mean((smile_vol(q,g.K,S,T)-g.iv/100)**2)))
        if rmse > 0.05: continue            # reject bad smile fits
        out[e] = dict(T=T, svi=q, K=np.sort(g.K.unique()), n=len(g), rmse=rmse)
    return out, S

if __name__ == "__main__":
    pm = polymarket(); print("touch trades", len(pm), "markets", pm.market_slug.nunique(), "seq/label", pm.groupby(["outcome_seq","outcome_label"]).size().to_dict())
    rows = []
    for h in (6, 10, 14, 18, 22):
        now = DAY + dt.timedelta(hours=h); tr = deribit(now); surf, S = surface(tr, now)
        print(now, "S", S, {f"{e:%d%b}": (v["n"], round(v["rmse"],3)) for e, v in surf.items()})
        kl = json.loads(get(f"https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&startTime={int(dt.datetime(2026,3,1,5,tzinfo=UTC).timestamp()*1000)}&endTime={int(now.timestamp()*1000)-1}&limit=1000"))
        for slug, g in pm[pm.block_timestamp <= now.timestamp()].groupby("market_slug"):
            g = g[g.block_timestamp >= now.timestamp()-3600]
            end = pd.Timestamp(g.close_at.iloc[0]) if len(g) else None
            if len(g) < 3 or end is None: continue
            if end.tzinfo is None: end = end.tz_localize("UTC")
            T = (end-now).total_seconds()/YEAR
            if T < 1/365: continue
            B = g.B.iloc[0]; p = np.average(g.sort_values("block_timestamp").p_event.tail(10))
            m = re.search(r"march-(\d+)-(\d+)$", slug)
            t0 = dt.datetime(2026,3,int(m[1]),4,tzinfo=UTC) if m and int(m[1])<32 and "2026" not in slug else dt.datetime(2026,3,1,5,tzinfo=UTC)
            k0 = [x for x in kl if x[0] >= t0.timestamp()*1000]
            hit = (max(float(x[2]) for x in k0) >= B) if g.kind.iloc[0]=="reach" else (min(float(x[3]) for x in k0) <= B)
            if hit or (B > S) != (g.kind.iloc[0]=="reach"): continue
            after = [e for e in surf if e >= end]; before = [e for e in surf if e <= end]
            if not after or not before: continue
            def fns(e):
                v = surf[e]; vf = lambda K: smile_vol(v["svi"], K, S, v["T"])
                return v, vf, (lambda K: black(S,K,v["T"],float(vf(K)),"C")), (lambda K: black(S,K,v["T"],float(vf(K)),"P"))
            up, lo = 1.0, 0.0
            for e in after:
                v, vf, c, pu = fns(e); up = min(up, touch_upper(B,S,v["K"],c,pu))
            for e in before:
                v, vf, c, pu = fns(e); lo = max(lo, touch_lower(B,S,v["K"],c,pu,lambda K: digital_above(S,K,v["T"],vf)))
            e1, e2 = max(before), min(after)      # interpolate total variance between expiries
            # never extrapolate a smile beyond strikes that actually traded
            if not all(surf[e]['K'].min() <= B <= surf[e]['K'].max() for e in (e1,e2)): continue
            w1, w2 = [float(smile_vol(surf[e]["svi"],B,S,surf[e]["T"]))**2*surf[e]["T"] for e in (e1,e2)]
            T1, T2 = surf[e1]["T"], surf[e2]["T"]; a = 0 if T2==T1 else (T-T1)/(T2-T1)
            sig = np.sqrt((w1+a*(w2-w1))/T)
            naive = 2*norm.cdf(-abs(np.log(B/S))/(sig*np.sqrt(T)))
            rows.append(dict(hour=h,slug=slug[13:],S=S,B=B,days=T*365,iv=sig,pm=p,naive=naive,gbm=one_touch_gbm(S,B,T,sig),lo=lo,up=up,usd=g.usdc_amount.sum()))
    r = pd.DataFrame(rows); r.to_csv("pilot_results.csv", index=False)
    pd.set_option("display.width",220); print(r.round(3).to_string())
    gap, out_lo, out_hi = r.pm - r.naive, (r.lo - r.pm).clip(lower=0), (r.pm - r.up).clip(lower=0)
    viol = out_lo + out_hi
    print(f"obs {len(r)} | markets {r.slug.nunique()} | median bound width {(r.up-r.lo).median():.3f}")
    print(f"|gap to textbook|>2pp: {(gap.abs()>.02).sum()}  mean gap {gap.mean():+.4f}  vs GBM one-touch {(r.pm-r.gbm).mean():+.4f}")
    print(f"outside model-free bounds: {(viol>0).sum()}  by >1pp: {(viol>.01).sum()}  max {viol.max():.4f}")
