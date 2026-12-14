"""A real market for the strategy notebooks: one futures contract and a listed smile.

The future (any underlying of futures.yaml with a `yahoo` entry) is read from Yahoo on the day
of the option chain; the smile is the one of a listed ETF (USO for crude) in moneyness, put on
the future's strikes (strike = moneyness x future).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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


def futures_curve(live: LiveMarket, data_dir: str | Path, n: int = 8) -> pd.DataFrame:
    """Settlements of the first `n` contracts on the chain date ($/bbl), read from Yahoo once.

    Contracts Yahoo does not have are skipped.
    """
    path = Path(data_dir) / f"{live.underlying}_curve.csv"
    if not path.exists():
        yahoo, client = futures_spec(live.underlying)["yahoo"], YahooFinanceClient()
        asof = pd.Timestamp(live.today.year(), live.today.month(), live.today.dayOfMonth())
        y, m = front_contract(live.underlying, live.today)
        rows = []
        for _ in range(n):
            label = contract_label(live.underlying, y, m)
            try:
                px = client.history(YahooFinanceClient.futures_ticker(yahoo["root"], y, m, yahoo["exchange"]),
                                    (asof - pd.Timedelta(days=10)).date(), (asof + pd.Timedelta(days=1)).date())
                px.index = px.index.tz_localize(None)
                rows.append({"contract": label, "expiry": expiry_date(live.underlying, y, m).ISO(),
                             "price": float(px.loc[:asof, "close"].iloc[-1]) * yahoo["factor"]})
            except (YahooFinanceError, IndexError):
                pass
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        path.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(rows).to_csv(path, index=False)
    return pd.read_csv(path)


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
