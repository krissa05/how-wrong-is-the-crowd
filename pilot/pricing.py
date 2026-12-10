"""Core pricing for Project 1. All prices are UNDISCOUNTED (r ~ 0), in USD per $1 of notional payoff."""
import numpy as np
from scipy.stats import norm
from scipy.optimize import brentq, least_squares

def black(F, K, T, sigma, cp="C"):
    """Undiscounted Black-76 price."""
    s = sigma * np.sqrt(T)
    d1 = np.log(F / K) / s + s / 2
    d2 = d1 - s
    if cp == "C":
        return F * norm.cdf(d1) - K * norm.cdf(d2)
    return K * norm.cdf(-d2) - F * norm.cdf(-d1)

def implied_vol(price, F, K, T, cp="C"):
    intrinsic = max(F - K, 0) if cp == "C" else max(K - F, 0)
    cap = F if cp == "C" else K
    if not intrinsic < price < cap:
        return np.nan
    return brentq(lambda v: black(F, K, T, v, cp) - price, 1e-4, 10)

def svi_w(p, k):
    """Raw SVI total variance w(k), k = ln(K/F)."""
    a, b, rho, m, s = p
    return a + b * (rho * (k - m) + np.sqrt((k - m) ** 2 + s ** 2))

def fit_svi(k, iv, T, weights=None):
    k, w = np.asarray(k), np.asarray(iv) ** 2 * T
    wt = np.ones_like(w) if weights is None else np.asarray(weights)
    atm = max(np.median(w), 1e-5)
    x0 = [atm / 2, 0.1 * np.sqrt(atm) + 0.01, -0.2, 0.0, 0.1]
    lo, hi = [-atm, 1e-5, -0.99, -0.5, 0.01], [4 * atm, 2.0, 0.99, 0.5, 1.0]
    res = least_squares(lambda p: wt * (svi_w(p, k) - w) / atm, x0, bounds=(lo, hi), loss="soft_l1")
    return res.x

def smile_vol(p, K, F, T):
    return np.sqrt(np.maximum(svi_w(p, np.log(np.asarray(K) / F)), 1e-8) / T)

def digital_above(F, K, T, vol_fn):
    """Risk-neutral P(S_T > K) INCLUDING the skew correction: -dC/dK."""
    h = 1e-4 * K
    c_dn = black(F, K - h, T, float(vol_fn(K - h)), "C")
    c_up = black(F, K + h, T, float(vol_fn(K + h)), "C")
    return (c_dn - c_up) / (2 * h)

def one_touch_gbm(S, B, T, sigma):
    """P(path touches B before T) for a driftless (martingale) lognormal price."""
    s, mu, b = sigma * np.sqrt(T), -0.5 * sigma ** 2, np.log(B / S)
    if b > 0:
        return norm.cdf((-b + mu * T) / s) + np.exp(2 * mu * b / sigma ** 2) * norm.cdf((-b - mu * T) / s)
    return norm.cdf((b - mu * T) / s) + np.exp(2 * mu * b / sigma ** 2) * norm.cdf((b + mu * T) / s)

def touch_upper(B, S, strikes, call, put):
    """Model-free super-hedge cost of $1 if price ever touches B (Brown-Hobson-Rogers)."""
    if B > S:
        v = [(call(K) / (B - K)) for K in strikes if K < B]
    else:
        v = [(put(K) / (K - B)) for K in strikes if K > B]
    return min(1.0, min(v))

def touch_lower(B, S, strikes, call, put, dig_above):
    """Model-free sub-hedge value of the same touch claim."""
    if B > S:
        extra = [(call(B) - put(y)) / (B - y) for y in strikes if y < B]
        base = dig_above(B)
    else:
        extra = [(put(B) - call(y)) / (y - B) for y in strikes if y > B]
        base = 1 - dig_above(B)
    return max(0.0, base + max(0.0, max(extra)))
