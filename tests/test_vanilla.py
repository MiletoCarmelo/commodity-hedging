"""Vanilla options (Black-76 with QuantLib) and options strategies."""

import QuantLib as ql
import pytest

from cmdty import MarketData, Pricer, Quote, FuturesOption
from cmdty.models.black76 import analytic_greeks
from cmdty.portfolio import _portfolio_from_dict
from cmdty.risk import book_risk
from cmdty.strategies import butterfly, option, position_greeks, straddle

TODAY = ql.Date(25, 11, 2026)
EXPIRY = "2027-02-25"


@pytest.fixture
def pricer():
    market = MarketData(today=TODAY, rate=0.04, quotes={"BRENT": Quote(75.0, 0.32)})
    return Pricer(model="kirk", market=market)


def vanilla(k=75.0, kind="call", qty=1.0):
    return FuturesOption(underlying="BRENT", contract="2027-03", expiry=EXPIRY, strike=k,
                         option_type=kind, quantity=qty)


def test_price_matches_quantlib_black_formula(pricer):
    opt = vanilla(80.0)
    t = ql.Actual365Fixed().yearFraction(TODAY, ql.Date(25, 2, 2027))
    expected = ql.blackFormula(ql.Option.Call, 80.0, 75.0, 0.32 * t**0.5)
    assert pricer.expected_payoff(opt) == pytest.approx(expected)


def test_put_call_parity(pricer):
    c, p = pricer.expected_payoff(vanilla(70.0)), pricer.expected_payoff(vanilla(70.0, "put"))
    assert c - p == pytest.approx(75.0 - 70.0)


def test_bump_greeks_match_analytic(pricer):
    opt = vanilla(78.0)
    calc, a = pricer.risk(opt), analytic_greeks(opt, pricer.market)
    df = pricer.discount_factor(opt)
    assert calc.delta("BRENT") == pytest.approx(df * a.delta, rel=1e-4)
    assert calc.gamma("BRENT") == pytest.approx(df * a.gamma, rel=1e-3)
    assert calc.vega("BRENT") == pytest.approx(df * a.vega, rel=1e-3)


@pytest.mark.parametrize("kind, qty, signs", [
    ("call", +1, (+1, +1, +1, -1)),  # long call: long delta, long gamma, long vega, pays theta
    ("put", +1, (-1, +1, +1, -1)),
    ("call", -1, (-1, -1, -1, +1)),
    ("put", -1, (+1, -1, -1, +1)),
])
def test_greek_signs_of_the_building_blocks(pricer, kind, qty, signs):
    g = position_greeks([option("x", "BRENT", "2027-03", EXPIRY, 75.0, kind, qty)],
                        pricer, "BRENT")
    assert tuple(1 if x > 0 else -1 for x in (g.delta, g.gamma, g.vega, g.theta)) == signs


def test_long_straddle_is_long_gamma_without_direction(pricer):
    g = position_greeks(straddle("BRENT", "2027-03", EXPIRY, 75.0, 1.0), pricer, "BRENT")
    assert abs(g.delta) < 0.1 and g.gamma > 0 and g.vega > 0 and g.theta < 0


def test_butterfly_bought_is_short_gamma_at_the_middle(pricer):
    g = position_greeks(butterfly("BRENT", "2027-03", EXPIRY, 65.0, 75.0, 85.0, 1.0),
                        pricer, "BRENT")
    assert g.gamma < 0 and g.vega < 0 and g.theta > 0


def test_expired_option_is_worth_nothing(pricer):
    later = pricer.with_market(pricer.market.roll_to(ql.Date(1, 3, 2027)))
    assert later.pv(vanilla()) == 0.0


def test_vanilla_from_yaml_hedges_its_own_contract(pricer):
    book = _portfolio_from_dict({"portfolio": "b", "trades": [
        {"id": "C1", "type": "vanilla", "underlying": "BRENT", "contract": "2027-03",
         "expiry": EXPIRY, "strike": 75.0, "option_type": "call", "quantity": 1000}]})
    risk = book_risk(book, pricer)
    assert list(risk.deltas_by_contract) == [("BRENT", "2027-03")]
    assert risk.deltas["BRENT"] == pytest.approx(risk.deltas_by_contract[("BRENT", "2027-03")])


def test_collar_seagull_calendar_legs():
    from cmdty.strategies import calendar_spread, collar, seagull
    legs = collar("BRENT", "2027-03", "2027-02-25", 68.0, 82.0, 1.0)
    assert [(x.instrument.option_type.value, x.instrument.quantity) for x in legs] == [
        ("put", 1.0), ("call", -1.0)]
    legs = seagull("BRENT", "2027-03", "2027-02-25", 60.0, 70.0, 82.0, 1.0)
    assert [x.instrument.strike for x in legs] == [60.0, 70.0, 82.0]
    assert [x.instrument.quantity for x in legs] == [-1.0, 1.0, -1.0]
    legs = calendar_spread("BRENT", "2027-03", "2026-12-28", "2027-02-25", 75.0, 1.0)
    assert [x.instrument.quantity for x in legs] == [-1.0, 1.0]
    assert legs[0].instrument.expiry < legs[1].instrument.expiry


def test_engine_matches_black_formula_and_smile():
    import math
    import QuantLib as ql
    from cmdty.market import VolSurface, smile
    from cmdty.models.black76 import analytic_greeks, expected_payoff
    today = ql.Date(27, 11, 2026)
    expiry = ql.Date(26, 2, 2027)
    opt = FuturesOption(underlying="BRENT", contract="2027-03", strike=68.0,
                        option_type="put", expiry=expiry)
    flat = MarketData(today=today, rate=0.0, quotes={"BRENT": Quote(75.0, 0.32)})
    t = ql.Actual365Fixed().yearFraction(today, expiry)
    ref = ql.blackFormula(ql.Option.Put, 68.0, 75.0, 0.32 * math.sqrt(t))
    assert abs(expected_payoff(opt, flat) - ref) < 1e-10
    # skewed surface: the 68 put is priced at its own (higher) vol
    strikes = [55.0, 65.0, 75.0, 85.0, 95.0]
    vols = smile(75.0, strikes, atm=0.32, skew=-0.25)
    surface = VolSurface(expiries=[ql.Date(26, 12, 2026), expiry, ql.Date(26, 5, 2027)],
                         strikes=strikes, vols=[[v] * 3 for v in vols])
    skewed = flat.model_copy(update={"vol_surfaces": {"BRENT": surface}})
    v68 = skewed.vol_at("BRENT", 68.0, expiry)
    assert v68 > 0.32
    assert abs(expected_payoff(opt, skewed)
               - ql.blackFormula(ql.Option.Put, 68.0, 75.0, v68 * math.sqrt(t))) < 1e-8
    # vega bump moves the whole surface
    assert abs(skewed.bump_vol("BRENT", 0.01).vol_at("BRENT", 68.0, expiry) - v68 - 0.01) < 1e-4  # interpolated in variance
    assert analytic_greeks(opt, skewed).delta < 0


def test_synthetic_future_is_a_future():
    import QuantLib as ql
    from cmdty.models.black76 import analytic_greeks, expected_payoff
    from cmdty.strategies import iron_condor, ratio_call_spread, synthetic_future
    m = MarketData(today=ql.Date(27, 11, 2026), rate=0.0, quotes={"BRENT": Quote(75.0, 0.32)})
    legs = synthetic_future("BRENT", "2027-03", "2027-02-26", 75.0, 1.0)
    value = sum(t.instrument.quantity * expected_payoff(t.instrument, m) for t in legs)
    delta = sum(t.instrument.quantity * analytic_greeks(t.instrument, m).delta for t in legs)
    assert abs(value) < 1e-9 and abs(delta - 1.0) < 1e-9  # F - K at F = K, delta 1
    assert len(iron_condor("BRENT", "2027-03", "2027-02-26", 60, 68, 82, 90, 1)) == 4
    assert [t.instrument.quantity for t in
            ratio_call_spread("BRENT", "2027-03", "2027-02-26", 75, 85, 1)] == [1.0, -2.0]
