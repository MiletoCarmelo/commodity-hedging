"""Listed option chains from Yahoo, their implied vols and the smile surface they give.

The chain is downloaded once with yfinance (Yahoo needs a session token for options) and saved
to CSV; the vols are recomputed with QuantLib from the mid prices, out-of-the-money options only.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import QuantLib as ql

from ..market.vol import VolSurface, implied_vol_black76

COLUMNS = ["asof", "expiry", "type", "strike", "bid", "ask", "last", "volume", "open_interest", "spot"]


def _pick_expiries(expiries: list[str], asof: date, target_days) -> list[str]:
    """The listed expiry closest to each target maturity, without duplicates."""
    days = {e: (date.fromisoformat(e) - asof).days for e in expiries}
    picked = []
    for target in target_days:
        best = min(days, key=lambda e: abs(days[e] - target))
        if best not in picked:
            picked.append(best)
    return picked


def load_or_fetch_chain(path: str | Path, ticker: str, target_days=(30, 60, 90, 180, 270)) -> pd.DataFrame:
    """Option chain of `ticker` (one row per option), read from `path` or downloaded and saved there."""
    path = Path(path)
    if path.exists():
        return pd.read_csv(path, parse_dates=["asof", "expiry"])
    import yfinance as yf  # only needed for the download

    t = yf.Ticker(ticker)
    spot = float(t.history(period="5d")["Close"].iloc[-1])
    asof = date.today()
    rows = []
    for expiry in _pick_expiries(list(t.options), asof, target_days):
        chain = t.option_chain(expiry)
        for kind, frame in (("call", chain.calls), ("put", chain.puts)):
            rows.append(pd.DataFrame({
                "asof": asof, "expiry": expiry, "type": kind, "strike": frame["strike"],
                "bid": frame["bid"], "ask": frame["ask"], "last": frame["lastPrice"],
                "volume": frame["volume"], "open_interest": frame["openInterest"], "spot": spot,
            }))
    out = pd.concat(rows, ignore_index=True)[COLUMNS]
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    return pd.read_csv(path, parse_dates=["asof", "expiry"])


def implied_vols(chain: pd.DataFrame, rate: float = 0.04, max_spread: float = 0.25,
                 moneyness: tuple[float, float] = (0.6, 1.5)) -> pd.DataFrame:
    """Black implied vol of each out-of-the-money option, from its mid price.

    Puts below the forward, calls above; quotes with no bid or a spread wider than
    `max_spread` x mid are dropped. Listed equity options are American: on options out of
    the money and with no dividend the early-exercise premium is small and ignored.
    """
    out = []
    for r in chain.itertuples():
        t = (r.expiry - r.asof).days / 365
        if t <= 0 or not (r.bid > 0 and r.ask > r.bid):
            continue
        fwd, df = r.spot * math.exp(rate * t), math.exp(-rate * t)
        mid = (r.bid + r.ask) / 2
        m = r.strike / fwd
        otm = (r.type == "put" and m < 1) or (r.type == "call" and m >= 1)
        if not otm or (r.ask - r.bid) / mid > max_spread or not moneyness[0] <= m <= moneyness[1]:
            continue
        kind = ql.Option.Put if r.type == "put" else ql.Option.Call
        try:
            vol = implied_vol_black76(mid, fwd, r.strike, t, kind, df)
        except RuntimeError:  # price outside the no-arbitrage bounds
            continue
        out.append({"expiry": r.expiry, "t": t, "type": r.type, "strike": r.strike,
                    "forward": fwd, "moneyness": m, "vol": vol})
    return pd.DataFrame(out)


def fit_smile(moneyness, vols, deg: int = 3, cut: float = 3.0):
    """Smooth smile of one expiry: polynomial in log-moneyness, outliers removed.

    Fits, drops the quotes further than `cut` robust deviations (median absolute deviation)
    from the fit, refits, until nothing is dropped. Returns the polynomial and the mask of the
    quotes kept: stale or illiquid quotes are the ones dropped.
    """
    x, v = np.log(np.asarray(moneyness, float)), np.asarray(vols, float)
    keep = np.ones(len(x), bool)
    while True:
        poly = np.poly1d(np.polyfit(x[keep], v[keep], deg))
        res = v - poly(x)
        mad = np.median(np.abs(res[keep] - np.median(res[keep]))) * 1.4826
        new = keep & (np.abs(res) <= cut * max(mad, 0.002))
        if new.sum() == keep.sum() or new.sum() <= deg + 2:
            return poly, keep
        keep = new


def surface_from_vols(vols: pd.DataFrame, grid=None) -> VolSurface:
    """Smile surface in moneyness (strike / forward): each expiry fitted (fit_smile), then put on one grid.

    Flat beyond the quotes of each expiry. Query it with a moneyness as the strike:
    surface.vol(asof, expiry, K / F).
    """
    grid = np.linspace(0.7, 1.3, 25) if grid is None else np.asarray(grid)
    expiries, columns = [], []
    for expiry, g in vols.groupby("expiry"):
        if len(g) < 8:
            continue
        poly, keep = fit_smile(g["moneyness"], g["vol"])
        lo, hi = g["moneyness"][keep].min(), g["moneyness"][keep].max()
        expiries.append(ql.Date(expiry.day, expiry.month, expiry.year))
        columns.append(poly(np.log(np.clip(grid, lo, hi))))
    if not expiries:
        raise ValueError("no expiry with enough quotes")
    return VolSurface(expiries=expiries, strikes=list(grid), vols=np.array(columns).T.tolist())
