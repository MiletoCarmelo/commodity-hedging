"""Volatilities."""

import math

import QuantLib as ql
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .dates import to_ql_date

# =============================================================================
# 1. Implied volatilities
# =============================================================================


def implied_vol_black76(
    price: float,
    forward: float,
    strike: float,
    t: float,
    option_type=ql.Option.Call,
    discount: float = 1.0,
) -> float:
    """Annualised Black-76 implied vol from a European option price on a future."""
    # QuantLib returns sigma * sqrt(T), not sigma
    std = ql.blackFormulaImpliedStdDev(option_type, strike, forward, price, discount)
    return std / math.sqrt(t)


def implied_vol_normal(
    price: float,
    forward: float,
    strike: float,
    t: float,
    option_type=ql.Option.Call,
    discount: float = 1.0,
) -> float:
    """Annualised normal (Bachelier) implied vol, in price units per year ($/bbl)."""
    return ql.bachelierBlackFormulaImpliedVol(
        option_type, strike, forward, t, price, discount
    )


# =============================================================================
# 2. Generic volatility functions
# =============================================================================


def lognormal_to_normal_vol(vol: float, forward: float) -> float:
    """ATM approximation: normal vol = lognormal vol x forward."""
    return vol * forward


def normal_to_lognormal_vol(normal_vol: float, forward: float) -> float:
    """ATM approximation: lognormal vol = normal vol / forward."""
    return normal_vol / forward


def spread_vol(vol1: float, vol2: float, rho: float) -> float:
    """Vol of X1 - X2 for two correlated variables with vols vol1, vol2."""
    return math.sqrt(vol1**2 + vol2**2 - 2 * rho * vol1 * vol2)


# =============================================================================
# 3. Smile: one vol per strike and expiry
# =============================================================================


def smile(forward: float, strikes, atm: float, skew: float = 0.0, curvature: float = 0.0):
    """Vols per strike: atm + skew * ln(K/F) + curvature * ln(K/F)^2.

    skew < 0: lower strikes (puts) dearer, the usual shape on crude.
    """
    return [atm + skew * math.log(k / forward) + curvature * math.log(k / forward) ** 2
            for k in strikes]


class VolSurface(BaseModel):
    """Implied vols on a grid of strikes x expiries; QuantLib interpolates in between."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    expiries: list[ql.Date]
    strikes: list[float]
    vols: list[list[float]] = Field(description="one row per strike, one column per expiry")

    _to_dates = field_validator("expiries", mode="before")(
        lambda v: [to_ql_date(d) for d in v])

    @model_validator(mode="after")
    def _check_shape(self) -> "VolSurface":
        if len(self.vols) != len(self.strikes) or any(len(r) != len(self.expiries) for r in self.vols):
            raise ValueError("vols must be len(strikes) rows x len(expiries) columns")
        return self

    def shifted(self, h: float) -> "VolSurface":
        """Every vol moved by h (0.01 = 1 vol point): a parallel vega bump."""
        return self.model_copy(update={"vols": [[v + h for v in row] for row in self.vols]})

    def to_ql(self, today: ql.Date, day_counter: ql.DayCounter | None = None):
        """ql.BlackVarianceSurface, flat outside the grid."""
        surface = ql.BlackVarianceSurface(
            today, ql.NullCalendar(), self.expiries, self.strikes, ql.Matrix(self.vols),
            day_counter or ql.Actual365Fixed())
        surface.enableExtrapolation()
        return surface

    def vol(self, today: ql.Date, expiry: ql.Date, strike: float) -> float:
        """Interpolated implied vol for one strike and expiry."""
        return self.to_ql(today).blackVol(expiry, strike, True)
