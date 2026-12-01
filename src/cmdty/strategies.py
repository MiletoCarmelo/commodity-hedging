"""Options strategies built from vanilla options on one futures contract.

Each function returns a list of Trade: the building blocks of the strategy. A positive
size buys the strategy, a negative size sells it (a short straddle is size < 0).
position_greeks adds up the greeks of any list of trades, the way a desk reads a book.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .instruments.types import OptionType
from .instruments.vanilla import FuturesOption
from .portfolio import Trade

if TYPE_CHECKING:  # avoid a circular import, only for type hints
    from .pricer import Pricer

# =============================================================================
# 1. Building blocks
# =============================================================================


def option(name: str, underlying: str, contract: str, expiry: str, strike: float,
           option_type: str, size: float) -> Trade:
    """One vanilla option as a trade. size in bbl, negative = sold."""
    return Trade(id=name, instrument=FuturesOption(
        underlying=underlying, contract=contract, expiry=expiry, strike=strike,
        option_type=OptionType(option_type), quantity=size))


# =============================================================================
# 2. Strategies
# =============================================================================


def straddle(u: str, contract: str, expiry: str, k: float, size: float) -> list[Trade]:
    """Call K + put K. Bought: long gamma and vega, no direction."""
    return [option("call", u, contract, expiry, k, "call", size),
            option("put", u, contract, expiry, k, "put", size)]


def strangle(u: str, contract: str, expiry: str, k_put: float, k_call: float,
             size: float) -> list[Trade]:
    """Put K1 + call K2 (K1 < K2). A cheaper straddle that needs a bigger move."""
    return [option("put", u, contract, expiry, k_put, "put", size),
            option("call", u, contract, expiry, k_call, "call", size)]


def call_spread(u: str, contract: str, expiry: str, k1: float, k2: float,
                size: float) -> list[Trade]:
    """Bull call spread: buy call K1, sell call K2 (K1 < K2). Capped upside, cheaper."""
    return [option("call low", u, contract, expiry, k1, "call", size),
            option("call high", u, contract, expiry, k2, "call", -size)]


def put_spread(u: str, contract: str, expiry: str, k1: float, k2: float,
               size: float) -> list[Trade]:
    """Bear put spread: buy put K2, sell put K1 (K1 < K2)."""
    return [option("put high", u, contract, expiry, k2, "put", size),
            option("put low", u, contract, expiry, k1, "put", -size)]


def butterfly(u: str, contract: str, expiry: str, k1: float, k2: float, k3: float,
              size: float) -> list[Trade]:
    """+1 call K1, -2 calls K2, +1 call K3. Bought: the price stays near K2, vol falls."""
    return [option("call low", u, contract, expiry, k1, "call", size),
            option("call mid", u, contract, expiry, k2, "call", -2 * size),
            option("call high", u, contract, expiry, k3, "call", size)]


def risk_reversal(u: str, contract: str, expiry: str, k_put: float, k_call: float,
                  size: float) -> list[Trade]:
    """Buy call K2, sell put K1. Bullish for little premium; trades the skew."""
    return [option("call", u, contract, expiry, k_call, "call", size),
            option("put", u, contract, expiry, k_put, "put", -size)]


def collar(u: str, contract: str, expiry: str, k_put: float, k_call: float,
           size: float) -> list[Trade]:
    """Buy put K1, sell call K2 (K1 < K2): a producer's floor, paid for by giving up the upside.

    The opposite of a risk reversal.
    """
    return [option("put", u, contract, expiry, k_put, "put", size),
            option("call", u, contract, expiry, k_call, "call", -size)]


def seagull(u: str, contract: str, expiry: str, k_low: float, k_put: float, k_call: float,
            size: float) -> list[Trade]:
    """Collar plus a sold put K0 below the floor (K0 < K1 < K2), to cut its cost.

    Below K0 the floor stops working: the producer is protected only between K0 and K1.
    """
    return [option("put low", u, contract, expiry, k_low, "put", -size),
            option("put", u, contract, expiry, k_put, "put", size),
            option("call", u, contract, expiry, k_call, "call", -size)]


def calendar_spread(u: str, contract: str, near_expiry: str, far_expiry: str, k: float,
                    size: float) -> list[Trade]:
    """Sell a short-dated call K, buy a longer-dated call K. Bought: collects the fast theta of
    the near option, long the vega of the far one."""
    return [option("call near", u, contract, near_expiry, k, "call", -size),
            option("call far", u, contract, far_expiry, k, "call", size)]


def iron_condor(u: str, contract: str, expiry: str, k1: float, k2: float, k3: float, k4: float,
                size: float) -> list[Trade]:
    """Buy put K1, sell put K2, sell call K3, buy call K4 (K1 < K2 < K3 < K4): a sold strangle
    with its wings bought, the price stays between K2 and K3."""
    return [option("put wing", u, contract, expiry, k1, "put", size),
            option("put", u, contract, expiry, k2, "put", -size),
            option("call", u, contract, expiry, k3, "call", -size),
            option("call wing", u, contract, expiry, k4, "call", size)]


def ratio_call_spread(u: str, contract: str, expiry: str, k_low: float, k_high: float,
                      size: float, ratio: float = 2.0) -> list[Trade]:
    """Buy 1 call K1, sell `ratio` calls K2: a moderate rise for little or no premium, a loss
    if the price runs far above K2."""
    return [option("call low", u, contract, expiry, k_low, "call", size),
            option("call high", u, contract, expiry, k_high, "call", -ratio * size)]


def synthetic_future(u: str, contract: str, expiry: str, k: float, size: float) -> list[Trade]:
    """Buy call K, sell put K: pays F - K at expiry, like a future (put-call parity)."""
    return [option("call", u, contract, expiry, k, "call", size),
            option("put", u, contract, expiry, k, "put", -size)]


# =============================================================================
# 3. Greeks of a position
# =============================================================================


@dataclass(frozen=True)
class PositionGreeks:
    """Greeks of a list of trades on one underlying, in $ (signed quantities included)."""

    pv: float
    delta: float  # $ per +1 $ on the future, i.e. bbl
    gamma: float  # change of delta per $
    vega: float  # $ per +1 vol point
    theta: float  # $ for one calendar day passing


def position_greeks(trades: list[Trade], pricer: "Pricer", underlying: str) -> PositionGreeks:
    """Bump-and-reprice greeks of each trade, times its quantity, added up."""
    totals = dict(pv=0.0, delta=0.0, gamma=0.0, vega=0.0, theta=0.0)
    for t in trades:
        q, calc = t.instrument.quantity, pricer.risk(t.instrument)
        totals["pv"] += q * pricer.pv(t.instrument)
        totals["delta"] += q * calc.delta(underlying)
        totals["gamma"] += q * calc.gamma(underlying)
        totals["vega"] += q * calc.vega(underlying)
        totals["theta"] += q * calc.theta(1)
    return PositionGreeks(**totals)
