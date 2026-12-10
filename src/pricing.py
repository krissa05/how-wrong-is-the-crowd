"""Step 3: price digitals and touch bets, and find their model-free limits.

Everything is in dollars, with no discounting and no drift. Bets last days to weeks,
so interest is tiny. `T` is in years and `sigma` is a yearly volatility (0.6 = 60%).
"""
from dataclasses import dataclass
from typing import Callable, Optional

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr as Phi          # cumulative normal distribution


# --- Ordinary options -------------------------------------------------------

def _d1_d2(S, K, T, sigma):
    s = sigma * np.sqrt(T)
    d1 = np.log(S / K) / s + s / 2
    return d1, d1 - s


def call(S, K, T, sigma):
    d1, d2 = _d1_d2(S, K, T, sigma)
    return S * Phi(d1) - K * Phi(d2)


def put(S, K, T, sigma):
    d1, d2 = _d1_d2(S, K, T, sigma)
    return K * Phi(-d2) - S * Phi(-d1)


def implied_vol(price, S, K, T, kind="C"):
    """The volatility that makes Black-Scholes match `price`. NaN if none does."""
    f = call if kind == "C" else put
    lo, hi = 1e-4, 20.0
    if not f(S, K, T, lo) < price < f(S, K, T, hi):
        return np.nan
    return brentq(lambda v: f(S, K, T, v) - price, lo, hi)


# --- "Above" bets: digitals -------------------------------------------------

def above(S, K, T, vol: Callable[[float], float]):
    """P(price ends above K), including the skew correction.

    `vol(K)` gives the volatility at each strike. We price a very tight call spread,
    which picks up the slope of the smile automatically.
    """
    h = 1e-4 * K
    spread = call(S, K - h, T, vol(K - h)) - call(S, K + h, T, vol(K + h))
    return float(np.clip(spread / (2 * h), 0, 1))


# --- "Reach" and "dip" bets: Black-Scholes answers --------------------------

def touch_reflection(S, B, T, sigma):
    """The simple formula used in earlier work. It leaves out the drift in log-price."""
    return 2 * Phi(-abs(np.log(B / S)) / (sigma * np.sqrt(T)))


def touch_black_scholes(S, B, T, sigma):
    """The exact Black-Scholes chance of touching B before T."""
    s, b, mu = sigma * np.sqrt(T), np.log(B / S), -0.5 * sigma ** 2
    if b == 0:
        return 1.0
    side = 1 if b > 0 else -1                  # +1 reach, -1 dip
    return float(Phi(side * (-b + mu * T) / s) + np.exp(2 * mu * b / sigma ** 2) * Phi(side * (-b - mu * T) / s))


# --- "Reach" and "dip" bets: model-free limits (Brown, Hobson and Rogers 2001) ---

@dataclass(frozen=True)
class Limit:
    value: float
    strike: Optional[float]                    # the option strike in the best hedge; None if no option is needed


def touch_upper(S, B, strikes, C, P):
    """The cheapest portfolio that always pays at least as much as the bet.

    C(K) and P(K) are today's call and put prices. No model is assumed.
      reach: buy 1/(B-K) calls at K < B.  When B is touched, sell that many units forward.
      dip:   buy 1/(K-B) puts  at K > B.  When B is touched, buy  that many units forward.
    """
    if B > S:
        costs = [(C(K) / (B - K), K) for K in strikes if K < B]
    else:
        costs = [(P(K) / (K - B), K) for K in strikes if K > B]
    value, K = min(costs, default=(1.0, None))
    return Limit(float(value), K) if value < 1 else Limit(1.0, None)


def touch_lower(S, B, strikes, C, P, prob_above):
    """The dearest portfolio that never pays more than the bet.

    `prob_above(B)` is the price of a digital. Assumes the price does not jump over B.
      reach: a digital, plus 1/(B-y) calls at B, minus 1/(B-y) puts at y < B.
             When B is touched, sell 1/(B-y) units forward.
      dip:   the mirror image.
    """
    if B > S:
        base = prob_above(B)
        extras = [((C(B) - P(y)) / (B - y), y) for y in strikes if y < B]
    else:
        base = 1 - prob_above(B)
        extras = [((P(B) - C(y)) / (y - B), y) for y in strikes if y > B]
    extra, y = max(extras, default=(0.0, None))
    return Limit(float(base + extra), y) if extra > 0 else Limit(float(base), None)
