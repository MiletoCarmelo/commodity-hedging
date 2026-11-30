"""Options on futures with QuantLib: Black-76 engine (and Bachelier formula).

Black-76: ql.VanillaOption priced by ql.AnalyticEuropeanEngine on a ql.BlackProcess (the
underlying is the future). The vol comes from the market's surface if it has one (smile, one
vol per strike and expiry), else from the flat quote.
Bachelier: the future is normal, the $ vol is sigma * F frozen at today's forward.
Both return the undiscounted expected payoff in $/bbl (zero rate inside); the Pricer discounts.
"""

import math
from dataclasses import dataclass

import QuantLib as ql

from ..instruments.vanilla import FuturesOption
from ..market.market_data import MarketData


def time_to_expiry(option: FuturesOption, market: MarketData) -> float:
    """Years from today to expiry, 0 once expired."""
    return max(option.day_counter.yearFraction(market.today, option.expiry), 0.0)


def ql_option(option: FuturesOption, market: MarketData) -> ql.VanillaOption:
    """The option as a QuantLib instrument, with its Black-76 engine attached."""
    today, dc, u = market.today, option.day_counter, option.underlying
    ql.Settings.instance().evaluationDate = today
    surface = market.vol_surfaces.get(u)
    vol = (surface.to_ql(today, dc) if surface
           else ql.BlackConstantVol(today, ql.NullCalendar(), market.vol(u), dc))
    zero = ql.YieldTermStructureHandle(ql.FlatForward(today, 0.0, dc))  # undiscounted
    process = ql.BlackProcess(ql.QuoteHandle(ql.SimpleQuote(market.forward(u))), zero,
                              ql.BlackVolTermStructureHandle(vol))
    instrument = ql.VanillaOption(ql.PlainVanillaPayoff(option.option_type.ql, option.strike),
                                  ql.EuropeanExercise(option.expiry))
    instrument.setPricingEngine(ql.AnalyticEuropeanEngine(process))
    return instrument


def expected_payoff(option: FuturesOption, market: MarketData, normal: bool = False) -> float:
    """Undiscounted price in $/bbl. normal=True uses Bachelier instead of Black-76."""
    f, k = market.forward(option.underlying), option.strike
    t = time_to_expiry(option, market)
    if t == 0.0:
        return max(option.phi * (f - k), 0.0)  # intrinsic on the expiry day
    if normal:
        sigma = market.vol_at(option.underlying, k, option.expiry)
        return ql.bachelierBlackFormula(option.option_type.ql, k, f, sigma * f * math.sqrt(t))
    return ql_option(option, market).NPV()


@dataclass(frozen=True)
class AnalyticGreeks:
    """Black-76 greeks from QuantLib, per unit (undiscounted, like expected_payoff)."""

    price: float
    delta: float  # per +1 $ on the future
    gamma: float  # change of delta per $
    vega: float  # per +1 vol point


def analytic_greeks(option: FuturesOption, market: MarketData) -> AnalyticGreeks:
    """Greeks from the QuantLib engine (vega: the vol of this strike and expiry moves)."""
    f, t = market.forward(option.underlying), time_to_expiry(option, market)
    if t == 0.0:
        itm = option.phi * (f - option.strike) > 0
        return AnalyticGreeks(max(option.phi * (f - option.strike), 0.0),
                              option.phi if itm else 0.0, 0.0, 0.0)
    o = ql_option(option, market)
    return AnalyticGreeks(o.NPV(), o.delta(), o.gamma(), o.vega() / 100)
