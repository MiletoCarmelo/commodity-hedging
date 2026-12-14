"""Implied vols and smile surface from an option chain (synthetic quotes, no network)."""

import math

import pandas as pd
import pytest
import QuantLib as ql

from cmdty.data.options import implied_vols, surface_from_vols


def _chain(vol_of):
    asof, spot, rate = pd.Timestamp("2026-12-14"), 70.0, 0.04
    rows = []
    for expiry in ("2027-01-15", "2027-03-19", "2027-06-18"):
        t = (pd.Timestamp(expiry) - asof).days / 365
        fwd, df = spot * math.exp(rate * t), math.exp(-rate * t)
        for k in range(50, 95, 2):
            for kind, qt in (("call", ql.Option.Call), ("put", ql.Option.Put)):
                p = ql.blackFormula(qt, k, fwd, vol_of(k / fwd) * math.sqrt(t), df)
                rows.append({"asof": asof, "expiry": pd.Timestamp(expiry), "type": kind, "strike": float(k),
                             "bid": p * 0.99, "ask": p * 1.01, "last": p, "volume": 1, "open_interest": 1,
                             "spot": spot})
    return pd.DataFrame(rows)


def test_vols_are_recovered_and_only_otm_kept():
    smile = lambda m: 0.35 - 0.25 * math.log(m)
    ivs = implied_vols(_chain(smile))
    assert set(ivs[ivs.moneyness < 1].type) == {"put"} and set(ivs[ivs.moneyness >= 1].type) == {"call"}
    for r in ivs.itertuples():
        assert r.vol == pytest.approx(smile(r.moneyness), abs=2e-3)  # 1 % bid/ask around the price


def test_surface_in_moneyness():
    ivs = implied_vols(_chain(lambda m: 0.35 - 0.25 * math.log(m)))
    s = surface_from_vols(ivs)
    today = ql.Date(14, 12, 2026)
    assert s.vol(today, s.expiries[1], 1.0) == pytest.approx(0.35, abs=3e-3)
    assert s.vol(today, s.expiries[1], 0.9) > s.vol(today, s.expiries[1], 1.1)  # puts dearer
