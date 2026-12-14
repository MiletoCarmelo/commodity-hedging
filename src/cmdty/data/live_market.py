"""A real WTI market for the strategy notebooks: one futures contract and the USO smile.

The future is read from Yahoo on the day of the USO option chain, the smile is the USO one
in moneyness, put on the future's strikes (strike = moneyness x future).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import QuantLib as ql

from ..market.calendars import exchange_calendar
from ..market.futures import contract_label, expiry_date, front_contract
from ..market.market_data import MarketData, Quote
from ..market.vol import VolSurface
from .options import implied_vols, load_or_fetch_chain, surface_from_vols
from .snapshot import load_or_fetch
from .yahoo import YahooFinanceClient


@dataclass(frozen=True)
class LiveMarket:
    today: ql.Date
    label: str        # e.g. CLJ27
    contract: str     # e.g. 2027-04
    expiry: ql.Date   # option expiry
    forward: float
    atm: float
    market: MarketData


def _option_expiry(y: int, m: int) -> ql.Date:
    """One business day before the future's last trading day (simplified CME rule)."""
    return exchange_calendar("NYMEX").advance(expiry_date("WTI", y, m), -1, ql.Days)


def wti_market(data_dir: str | Path, min_days: int = 80, rate: float = 0.04) -> LiveMarket:
    """The first WTI contract whose options expire at least `min_days` after the USO chain date."""
    data_dir = Path(data_dir)
    chain = load_or_fetch_chain(data_dir / "uso_chain.csv", "USO")
    asof = chain["asof"].iloc[0]
    today = ql.Date(asof.day, asof.month, asof.year)

    y, m = front_contract("WTI", today)
    while _option_expiry(y, m) - today < min_days:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    label, expiry = contract_label("WTI", y, m), _option_expiry(y, m)

    px = load_or_fetch(data_dir / f"wti_{label}.csv", {label: YahooFinanceClient.futures_ticker("CL", y, m)},
                       start=(asof - pd.Timedelta(days=10)).date(), end=(asof + pd.Timedelta(days=1)).date())
    forward = float(px.loc[:asof, f"{label}_close"].iloc[-1])

    uso = surface_from_vols(implied_vols(chain, rate=rate))
    surface = VolSurface(expiries=uso.expiries, strikes=[k * forward for k in uso.strikes], vols=uso.vols)
    atm = surface.vol(today, expiry, forward)
    market = MarketData(today=today, rate=rate, quotes={"WTI": Quote(forward, atm)},
                        vol_surfaces={"WTI": surface})
    return LiveMarket(today, label, f"{y}-{m:02d}", expiry, forward, atm, market)
