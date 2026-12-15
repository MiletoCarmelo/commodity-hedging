"""A real market for the strategy notebooks: one futures contract and a listed smile.

The future (any underlying of futures.yaml with a `yahoo` entry) is read from Yahoo on the day
of the option chain; the smile is the one of a listed ETF (USO for crude) in moneyness, put on
the future's strikes (strike = moneyness x future).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import QuantLib as ql

from ..market.calendars import exchange_calendar
from ..market.futures import contract_label, expiry_date, front_contract, futures_spec
from ..market.market_data import MarketData, Quote
from ..market.vol import VolSurface
from .options import implied_vols, load_or_fetch_chain, surface_from_vols
from .snapshot import load_or_fetch
from .yahoo import YahooFinanceClient, YahooFinanceError


@dataclass(frozen=True)
class LiveMarket:
    underlying: str   # e.g. WTI
    today: ql.Date
    label: str        # e.g. CLJ27
    contract: str     # e.g. 2027-04
    expiry: ql.Date   # option expiry
    forward: float
    atm: float
    market: MarketData


def _option_expiry(underlying: str, y: int, m: int) -> ql.Date:
    """One business day before the future's last trading day (simplified exchange rule)."""
    cal = exchange_calendar(futures_spec(underlying)["exchange"])
    return cal.advance(expiry_date(underlying, y, m), -1, ql.Days)


def futures_market(underlying: str, data_dir: str | Path, min_days: int = 80, smile: str = "USO",
                   rate: float = 0.04) -> LiveMarket:
    """Real market of one underlying: its first contract whose options expire at least `min_days`
    after the chain date, priced on the smile of the `smile` ETF options."""
    data_dir = Path(data_dir)
    yahoo = futures_spec(underlying).get("yahoo")
    if yahoo is None:
        raise ValueError(f"{underlying}: no yahoo entry in futures.yaml")
    chain = load_or_fetch_chain(data_dir / f"{smile.lower()}_chain.csv", smile)
    asof = chain["asof"].iloc[0]
    today = ql.Date(asof.day, asof.month, asof.year)

    y, m = front_contract(underlying, today)
    while _option_expiry(underlying, y, m) - today < min_days:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    label, expiry = contract_label(underlying, y, m), _option_expiry(underlying, y, m)

    ticker = YahooFinanceClient.futures_ticker(yahoo["root"], y, m, yahoo["exchange"])
    px = load_or_fetch(data_dir / f"{label}.csv", {label: ticker},
                       start=(asof - pd.Timedelta(days=10)).date(), end=(asof + pd.Timedelta(days=1)).date())
    forward = float(px.loc[:asof, f"{label}_close"].iloc[-1]) * yahoo["factor"]

    ref = surface_from_vols(implied_vols(chain, rate=rate))
    surface = VolSurface(expiries=ref.expiries, strikes=[k * forward for k in ref.strikes], vols=ref.vols)
    atm = surface.vol(today, expiry, forward)
    market = MarketData(today=today, rate=rate, quotes={underlying: Quote(forward, atm)},
                        vol_surfaces={underlying: surface})
    return LiveMarket(underlying, today, label, f"{y}-{m:02d}", expiry, forward, atm, market)


def _months(y: int, m: int, n: int):
    for _ in range(n):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def listed_contracts(underlying: str, data_dir: str | Path, days: int = 420) -> pd.DataFrame:
    """Daily settlements ($/bbl) of the contracts listed today, one column each (e.g. CLF27).

    Yahoo keeps no expired contract: a past curve can only use the contracts still listed.
    Read from Yahoo once, saved to `{underlying}_contracts.csv`.
    """
    path = Path(data_dir) / f"{underlying}_contracts.csv"
    if not path.exists():
        yahoo, client = futures_spec(underlying)["yahoo"], YahooFinanceClient()
        today = pd.Timestamp.today().normalize()
        cols = {}
        for y, m in _months(*front_contract(underlying, ql.Date.todaysDate()), 24):
            try:
                px = client.history(YahooFinanceClient.futures_ticker(yahoo["root"], y, m, yahoo["exchange"]),
                                    (today - pd.Timedelta(days=days)).date(), (today + pd.Timedelta(days=1)).date())
            except YahooFinanceError:
                continue
            px.index = px.index.tz_localize(None)
            cols[contract_label(underlying, y, m)] = px["close"] * yahoo["factor"]
        out = pd.DataFrame(cols).sort_index()
        out.index.name = "date"
        path.parent.mkdir(parents=True, exist_ok=True)
        out.to_csv(path)
    return pd.read_csv(path, index_col="date", parse_dates=["date"])


def curve_on(underlying: str, date: ql.Date, data_dir: str | Path, n: int = 8) -> pd.DataFrame:
    """The curve on a past `date`: the front (continuous future) then the next listed contracts.

    The contracts in between, expired since, are missing: use curve_slope, not the row count.
    """
    path = Path(data_dir) / f"{underlying}_curve_{date.ISO()}.csv"
    if not path.exists():
        yahoo = futures_spec(underlying)["yahoo"]
        asof = pd.Timestamp(date.year(), date.month(), date.dayOfMonth())
        front = load_or_fetch(Path(data_dir) / f"{underlying}_history.csv",
                              {"front": f"{yahoo['root']}=F", "OVX": "^OVX"},
                              start=(asof - pd.Timedelta(days=400)).date(),
                              end=pd.Timestamp.today().date())["front_close"].loc[:asof]
        listed = listed_contracts(underlying, data_dir).loc[asof - pd.Timedelta(days=7):asof]
        y, m = front_contract(underlying, date)
        rows = [{"contract": contract_label(underlying, y, m), "expiry": expiry_date(underlying, y, m).ISO(),
                 "price": float(front.iloc[-1]) * yahoo["factor"]}]
        for y, m in list(_months(y, m, 48))[1:]:
            label = contract_label(underlying, y, m)
            if label in listed and listed[label].notna().any() and len(rows) < n:
                rows.append({"contract": label, "expiry": expiry_date(underlying, y, m).ISO(),
                             "price": float(listed[label].dropna().iloc[-1])})
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows, columns=["contract", "expiry", "price"]).to_csv(path, index=False)
    return pd.read_csv(path)


def curve_slope(curve: pd.DataFrame) -> float:
    """Slope from the first to the last contract, % per month (negative: backwardation)."""
    days = (pd.Timestamp(curve["expiry"].iloc[-1]) - pd.Timestamp(curve["expiry"].iloc[0])).days
    return float(curve["price"].iloc[-1] / curve["price"].iloc[0] - 1) / (days / 30.4) if days > 0 else 0.0


def futures_curve(live: LiveMarket, data_dir: str | Path, n: int = 8) -> pd.DataFrame:
    """The curve of `live`'s underlying on the chain date (see curve_on)."""
    old = Path(data_dir) / f"{live.underlying}_curve.csv"  # file name before curve_on
    if old.exists():
        return pd.read_csv(old)
    return curve_on(live.underlying, live.today, data_dir, n)


def history(live: LiveMarket, data_dir: str | Path, days: int = 400) -> pd.DataFrame:
    """Daily closes of the front future (continuous, $/bbl) and of OVX up to the chain date."""
    yahoo = futures_spec(live.underlying)["yahoo"]
    asof = pd.Timestamp(live.today.year(), live.today.month(), live.today.dayOfMonth())
    px = load_or_fetch(Path(data_dir) / f"{live.underlying}_history.csv",
                       {"front": f"{yahoo['root']}=F", "OVX": "^OVX"},
                       start=(asof - pd.Timedelta(days=days)).date(), end=(asof + pd.Timedelta(days=1)).date())
    px = px.loc[:asof]
    px["front_close"] *= yahoo["factor"]
    return px


def market_state(live: LiveMarket, data_dir: str | Path) -> dict:
    """Three stress signals of one market on the chain date: curve, vol level, skew.

    - roll: slope of the curve, % per month (negative: backwardation);
    - vol: OVX against its last year (percentile) and the ATM option vol against the realised vol;
    - skew: vol of the 90 % put minus the ATM vol, at the option expiry of `live`.
    """
    curve = futures_curve(live, data_dir)
    roll = curve_slope(curve)
    hist = history(live, data_dir)
    ovx = hist["OVX_close"] / 100
    ret = np.log(hist["front_close"]).diff().dropna()
    realised = float(ret.iloc[-21:].std() * np.sqrt(252))
    surf = live.market.vol_surfaces[live.underlying]
    skew = surf.vol(live.today, live.expiry, 0.9 * live.forward) - live.atm
    return {"underlying": live.underlying, "contract": live.label, "roll %/month": roll,
            "OVX": float(ovx.iloc[-1]), "OVX percentile": float((ovx < ovx.iloc[-1]).mean()),
            "ATM vol": live.atm, "realised 1m": realised, "implied − realised": live.atm - realised,
            "skew 90 % − ATM": skew}


def stress_flags(state: dict, roll=-0.02, ovx_pct=0.8, gap=0.05, skew=0.04) -> dict:
    """Which signals are in stress, with the thresholds used (defaults: rules of thumb)."""
    return {"curve": bool(state["roll %/month"] < roll),
            "vol level": bool(state["OVX percentile"] > ovx_pct or state["implied − realised"] > gap),
            "skew": bool(state["skew 90 % − ATM"] > skew)}
