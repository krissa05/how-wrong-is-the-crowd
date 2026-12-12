"""Step 6: three realistic models, each fitted to the same options.

  Heston            volatility itself moves randomly
  Bates             Heston plus sudden jumps
  Local volatility  volatility depends on price and time; fits every option exactly (Dupire)

Heston and Bates are fitted with Fourier pricing; all three price touches by Monte Carlo.
Prices are in units of the forward (F = 1), so log-moneyness k = ln(K / F).
"""
import numpy as np
from scipy.optimize import least_squares

from pricing import call, implied_vol
from surface import svi


# --- Characteristic functions of x = ln(S_T / F) ----------------------------

def cf_heston(u, T, v0, kappa, theta, xi, rho):
    iu = 1j * u
    b = kappa - rho * xi * iu
    d = np.sqrt(b * b + xi * xi * (iu + u * u))
    g = (b - d) / (b + d)
    e = np.exp(-d * T)
    C = kappa * theta / xi ** 2 * ((b - d) * T - 2 * np.log((1 - g * e) / (1 - g)))
    D = (b - d) / xi ** 2 * (1 - e) / (1 - g * e)
    return np.exp(C + D * v0)


def cf_bates(u, T, v0, kappa, theta, xi, rho, lam, mu, delta):
    """Heston plus jumps of normal size (mean mu, sd delta) arriving lam times a year."""
    iu = 1j * u
    mean_jump = np.exp(mu + 0.5 * delta ** 2) - 1             # keeps the price a martingale
    jumps = lam * T * (np.exp(iu * mu - 0.5 * delta ** 2 * u * u) - 1 - iu * mean_jump)
    return cf_heston(u, T, v0, kappa, theta, xi, rho) * np.exp(jumps)



def cf_term(u, T, v0, kappa, xi, rho, knots, thetas, lam=0.0, mu=0.0, delta=0.01):
    """Heston (or Bates) whose long-run variance theta steps to a new value at each knot.

    theta_i applies up to knots[i]; the last value carries on. Solved backwards interval by
    interval (Mikhailov and Noegel 2003); with one theta it is exactly cf_heston / cf_bates.
    T may be an array (shape (n, 1)) to price several expiries at once.
    """
    iu = 1j * u
    b = kappa - rho * xi * iu
    d = np.sqrt(b * b + xi * xi * (iu + u * u))
    lows = np.concatenate([[0.0], knots[:-1]])
    highs = np.concatenate([knots[:-1], [np.inf]])
    C, D = 0.0, 0.0
    for i in range(len(thetas) - 1, -1, -1):                   # from the last interval back to today
        tau = np.maximum(np.minimum(highs[i], T) - np.minimum(lows[i], T), 0.0)   # 0 leaves C, D unchanged
        g = (b - d - xi ** 2 * D) / (b + d - xi ** 2 * D)
        e = np.exp(-d * tau)
        C = C + kappa * thetas[i] / xi ** 2 * ((b - d) * tau - 2 * np.log((1 - g * e) / (1 - g)))
        D = (b - d - (b + d) * g * e) / (xi ** 2 * (1 - g * e))
    mean_jump = np.exp(mu + 0.5 * delta ** 2) - 1
    jumps = lam * T * (np.exp(iu * mu - 0.5 * delta ** 2 * u * u) - 1 - iu * mean_jump)
    return np.exp(C + D * v0 + jumps)


def fourier_calls(cf, k, T, scale=0.5):
    """Call prices C/F at log-moneyness k (Lewis 2001). `scale` is a rough vol x sqrt(T)."""
    k = np.atleast_1d(np.asarray(k, float))
    top = max(12 / max(scale, 0.004), 20)                       # the integrand is ~exp(-72) there
    u = np.concatenate([np.linspace(1e-9, 10, 500), np.linspace(10, top, 1000)[1:]])   # dense near the peak at 0
    phi = cf(u - 0.5j, T)
    integrand = np.real(np.exp(-1j * np.outer(k, u)) * phi) / (u * u + 0.25)
    return 1 - np.exp(k / 2) / np.pi * np.trapezoid(integrand, u, axis=1)


def fourier_calls_many(cf, Ts, k, rows, smallest_scale):
    """Call prices for many (expiry, k) points in one pass. rows[j] says which of Ts point j uses.
    `cf(u, T)` must accept T of shape (n, 1)."""
    top = max(12 / max(smallest_scale, 0.004), 20)
    u = np.concatenate([np.linspace(1e-9, 10, 500), np.linspace(10, top, 1500)[1:]])
    phi = cf(u[None, :] - 0.5j, np.asarray(Ts, float)[:, None])          # (expiries, nodes)
    integrand = np.real(np.exp(-1j * np.outer(k, u)) * phi[rows]) / (u * u + 0.25)
    return 1 - np.exp(k / 2) / np.pi * np.trapezoid(integrand, u, axis=1)


# --- Fitting Heston and Bates to a smile surface ----------------------------

SHARED = dict(names=["v0", "kappa", "xi", "rho"], lo=[1e-3, 0.1, 0.05, -0.95], hi=[4.0, 40.0, 12.0, 0.95])
JUMPS = dict(names=["lam", "mu", "delta"], lo=[0.0, -0.5, 0.01], hi=[40.0, 0.3, 0.6])
THETA = (1e-3, 4.0)


def as_dict(kind, p, knots=None):
    """Turn a flat parameter list into the dictionary simulate() and cf_term() use.

    A plain Heston list [v0, kappa, theta, xi, rho] (+ [lam, mu, delta] for Bates) is accepted too.
    """
    if isinstance(p, dict):
        return p
    p = list(p)
    if knots is None:                                         # constant parameters
        out = dict(v0=p[0], kappa=p[1], xi=p[3], rho=p[4], knots=np.array([np.inf]), thetas=np.array([p[2]]))
        rest = p[5:]
    else:
        n = len(knots)
        out = dict(v0=p[0], kappa=p[1], xi=p[2], rho=p[3], knots=np.asarray(knots, float), thetas=np.array(p[4:4 + n]))
        rest = p[4 + n:]
    out.update(dict(zip(JUMPS["names"], rest)) if kind == "bates" else dict(lam=0.0, mu=0.0, delta=0.01))
    return out


def cf_of(params):
    q = params
    return lambda u, T: cf_term(u, T, q["v0"], q["kappa"], q["xi"], q["rho"], q["knots"], q["thetas"],
                                q["lam"], q["mu"], q["delta"])


def targets(smiles, spreads=(-2, -1.25, -0.6, 0, 0.6, 1.25, 2)):
    """Points on each fitted smile, spread by standard deviations, never outside traded strikes."""
    out = []
    for s in smiles:
        sd = s.vol(s.forward) * np.sqrt(s.T)
        ks = np.unique(np.clip(np.array(spreads) * sd, s.k_min, s.k_max).round(6))
        out.append((s.T, ks, np.sqrt(svi(s.params, ks) / s.T)))
    return out


def model_ivs(cf, tgts):
    """Implied volatilities the model gives at every target point."""
    res = []
    for T, ks, iv in tgts:
        prices = fourier_calls(cf, ks, T, scale=float(np.median(iv)) * np.sqrt(T))
        res.append(np.array([implied_vol(p, 1.0, np.exp(k), T, "C") for p, k in zip(prices, ks)]))
    return res


def fit(kind, tgts, shared0=None):
    """Fit Heston or Bates, with one long-run variance per expiry, to the target smiles.

    Least squares on price errors divided by vega, which is close to least squares on volatility.
    `shared0` warm-starts the parameters that do not depend on the expiries.
    Returns the parameter dictionary and the volatility RMSE.
    """
    knots = np.array([T for T, _, _ in tgts])
    atm = np.array([np.interp(0, ks, iv) for _, ks, iv in tgts])
    w = atm ** 2 * knots
    fwd = np.diff(np.concatenate([[0], w])) / np.diff(np.concatenate([[0], knots]))     # forward variances
    thetas0 = np.clip(fwd, THETA[0] * 2, THETA[1] / 2)
    jumps = kind == "bates"
    spec_lo = SHARED["lo"] + [THETA[0]] * len(knots) + (JUMPS["lo"] if jumps else [])
    spec_hi = SHARED["hi"] + [THETA[1]] * len(knots) + (JUMPS["hi"] if jumps else [])
    shared = list(shared0) if shared0 is not None else [atm[0] ** 2, 3.0, 2.0, -0.2] + ([2.0, -0.05, 0.1] if jumps else [])
    x0 = shared[:4] + list(thetas0) + shared[4:]
    x0 = np.clip(x0, np.array(spec_lo) + 1e-6, np.array(spec_hi) - 1e-6)
    Ts = np.array([T for T, _, _ in tgts])
    rows = np.concatenate([np.full(len(ks), i) for i, (_, ks, _) in enumerate(tgts)])
    k = np.concatenate([ks for _, ks, _ in tgts])
    iv = np.concatenate([v for _, _, v in tgts])
    T = Ts[rows]
    price = np.array([call(1.0, np.exp(a), t, v) for a, t, v in zip(k, T, iv)])
    vega = np.exp(-0.5 * (-k / (iv * np.sqrt(T)) + iv * np.sqrt(T) / 2) ** 2) / np.sqrt(2 * np.pi) * np.sqrt(T)
    smallest = float((iv * np.sqrt(T)).min())

    def residuals(p):
        f = cf_of(as_dict(kind, p, knots))
        return (fourier_calls_many(f, Ts, k, rows, smallest) - price) / np.maximum(vega, 1e-4)

    r = least_squares(residuals, x0, bounds=(spec_lo, spec_hi), x_scale="jac", max_nfev=400, ftol=1e-5, xtol=1e-6)
    params = as_dict(kind, r.x, knots)
    got = model_ivs(cf_of(params), tgts)
    err = np.concatenate([g - iv for g, (_, _, iv) in zip(got, tgts)])
    params["shared"] = list(r.x[:4]) + (list(r.x[-3:]) if jumps else [])
    return params, float(np.sqrt(np.nanmean(err ** 2)))


# --- Local volatility from the smile surface (Dupire) -----------------------

class LocalVol:
    """sigma_loc(k, t)^2 from total variance w(k, t), interpolated linearly in t between expiries."""

    def __init__(self, smiles, kgrid=np.linspace(-2.5, 2.5, 401)):
        smiles = sorted(smiles, key=lambda s: s.T)
        self.k, self.T = kgrid, np.array([s.T for s in smiles])
        W, W1, W2 = [], [], []
        for s in smiles:
            kc = np.clip(kgrid, s.k_min, s.k_max)               # flat beyond traded strikes
            a, b, rho, m, sg = s.params
            r = np.sqrt((kc - m) ** 2 + sg ** 2)
            inside = (kgrid >= s.k_min) & (kgrid <= s.k_max)
            W.append(svi(s.params, kc))
            W1.append(np.where(inside, b * (rho + (kc - m) / r), 0.0))
            W2.append(np.where(inside, b * sg ** 2 / r ** 3, 0.0))
        self.W, self.W1, self.W2 = np.array(W), np.array(W1), np.array(W2)

    def variance(self, t):
        """sigma_loc^2 along the k grid at time t (years)."""
        T, W, W1, W2 = self.T, self.W, self.W1, self.W2
        if t <= T[0] or t >= T[-1]:
            i = 0 if t <= T[0] else -1                          # scale the nearest smile with time
            f = t / T[i]
            w, w1, w2, wt = W[i] * f, W1[i] * f, W2[i] * f, W[i] / T[i]
        else:
            i = np.searchsorted(T, t) - 1
            a = (t - T[i]) / (T[i + 1] - T[i])
            w, w1, w2 = [(1 - a) * X[i] + a * X[i + 1] for X in (W, W1, W2)]
            wt = (W[i + 1] - W[i]) / (T[i + 1] - T[i])
        w = np.maximum(w, 1e-8)
        k = self.k
        denom = 1 - k * w1 / w + 0.25 * (-0.25 - 1 / w + k ** 2 / w ** 2) * w1 ** 2 + 0.5 * w2
        return np.clip(np.maximum(wt, 0) / np.maximum(denom, 0.05), 0.05 ** 2, 5.0 ** 2)


# --- Monte Carlo ------------------------------------------------------------

def time_grid(horizon, extra=()):
    """Fine steps early, coarser later, plus every time we need to record (years)."""
    day = 1 / 365
    parts = [np.arange(0, min(horizon, day), day / 96), np.arange(day, min(horizon, 7 * day), day / 24),
             np.arange(7 * day, min(horizon, 60 * day), day / 4), np.arange(60 * day, horizon, day)]
    t = np.concatenate(parts + [np.asarray(extra, float), [horizon]])
    t = np.unique(np.round(t[(t >= 0) & (t <= horizon)], 10))
    return t if t[0] == 0 else np.concatenate([[0.0], t])


def _bridge_extremes(x0, x1, var, rng):
    """Exact samples of the max and min of a Brownian bridge from x0 to x1 with total variance var."""
    d2 = (x1 - x0) ** 2
    hi = 0.5 * (x0 + x1 + np.sqrt(d2 - 2 * var * np.log(rng.random(x0.shape))))
    lo = 0.5 * (x0 + x1 - np.sqrt(d2 - 2 * var * np.log(rng.random(x0.shape))))
    return hi, lo


def simulate(model, params, grid, record, n=32768, carry=0.0, seed=0):
    """Paths of x = ln(S_t / S_0). Returns running max, running min and x at each `record` time.

    model: "heston", "bates" or "localvol" (params is then a LocalVol). Half the paths are
    antithetic. Between steps the path is a Brownian bridge, so touches between steps count.
    """
    rng = np.random.default_rng(seed)
    half = n // 2
    x = np.zeros(2 * half)
    top, bottom = x.copy(), x.copy()
    want = {int(np.abs(grid - t).argmin()): j for j, t in enumerate(record)}     # nearest grid point
    if len(want) != len(set(np.round(record, 10))):
        raise ValueError("two record times share a grid point")
    out_max, out_min, out_x = (np.empty((len(record), 2 * half)) for _ in range(3))
    if 0 in want:
        out_max[want[0]] = out_min[want[0]] = out_x[want[0]] = 0.0
    if model != "localvol":
        q = as_dict(model, params)
        kappa, xi, rho, lam, mu, delta = (q[k] for k in ("kappa", "xi", "rho", "lam", "mu", "delta"))
        comp = lam * (np.exp(mu + 0.5 * delta ** 2) - 1) if model == "bates" else 0.0
        v = np.full(2 * half, q["v0"])
    for i in range(1, len(grid)):
        dt, t0 = grid[i] - grid[i - 1], grid[i - 1]
        z = rng.standard_normal(half)
        z = np.concatenate([z, -z])
        if model == "localvol":
            var = np.interp(x - carry * t0, params.k, params.variance(t0 + dt / 2)) * dt
            xd = x + carry * dt - 0.5 * var + np.sqrt(var) * z
            jump = 0.0
        else:
            vp = np.maximum(v, 0.0)
            var = vp * dt
            w = rng.standard_normal(half)
            w = rho * z + np.sqrt(1 - rho ** 2) * np.concatenate([w, -w])
            drift = carry * dt - 0.5 * var - (comp * dt if model == "bates" else 0.0)
            xd = x + drift + np.sqrt(var) * z
            theta = q["thetas"][min(int(np.searchsorted(q["knots"], t0, side="right")), len(q["thetas"]) - 1)]
            v = v + kappa * (theta - vp) * dt + xi * np.sqrt(var) * w
            jump = 0.0
            if model == "bates":
                count = rng.poisson(lam * dt, x.shape)
                jump = np.where(count > 0, count * mu + np.sqrt(count) * delta * rng.standard_normal(x.shape), 0.0)
        hi, lo = _bridge_extremes(x, xd, var, rng)
        x = xd + jump
        top = np.maximum(top, np.maximum(hi, x))
        bottom = np.minimum(bottom, np.minimum(lo, x))
        if i in want:
            j = want[i]
            out_max[j], out_min[j], out_x[j] = top, bottom, x
    return out_max, out_min, out_x


def touch_probability(model, params, kind, barrier_logs, ends, carry=0.0, n=32768, seed=0):
    """Chance of touching each barrier (log of B / S_0) before each end time (years)."""
    grid = time_grid(max(ends), ends)
    top, bottom, _ = simulate(model, params, grid, ends, n, carry, seed)
    hit = np.where(np.asarray(kind)[:, None] == "reach", top >= np.asarray(barrier_logs)[:, None],
                   bottom <= np.asarray(barrier_logs)[:, None])
    return hit.mean(axis=1)


def mc_ivs(model, params, tgts, carry=0.0, n=32768, seed=1):
    """Implied volatilities that the simulation itself produces at the target points."""
    Ts = [T for T, _, _ in tgts]
    _, _, x = simulate(model, params, time_grid(max(Ts), Ts), Ts, n, carry, seed)
    res = []
    for j, (T, ks, _) in enumerate(tgts):
        st = np.exp(x[j] - carry * T)                             # S_T / F_T
        st = st / st.mean()                                       # remove simulation drift error
        res.append(np.array([implied_vol(np.maximum(st - np.exp(k), 0).mean(), 1.0, np.exp(k), T, "C") for k in ks]))
    return res

