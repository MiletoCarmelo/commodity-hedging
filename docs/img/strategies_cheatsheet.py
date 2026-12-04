"""Cheat sheet of option strategies: P&L at expiry, premiums included.

Run from the repo root: python docs/img/strategies_cheatsheet.py
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import QuantLib as ql

from cmdty.plotting import MUTED, SERIES, use_style

F0, VOL, T = 75.0, 0.32, 0.5
F = np.linspace(50, 100, 201)
U = F - F0  # long underlying, bought at F0

FAMILY = {"Hedge": SERIES[1], "Direction": SERIES[0], "Volatility": SERIES[2], "Synthetic": SERIES[3]}
BULL, BEAR, GREY = "#4cc38a", "#ff6b6b", "#c9c9c9"
EXPOSURE = {1: "exposure: long physical", -1: "exposure: short (future purchase)", 0: "no exposure (a bet)"}


def _premium(kind, k):
    t = ql.Option.Call if kind == "C" else ql.Option.Put
    return ql.blackFormula(t, k, F0, VOL * T**0.5, 1.0)


def _leg(kind, k, n=1):
    payoff = np.maximum(F - k, 0) if kind == "C" else np.maximum(k - F, 0)
    return n * (payoff - _premium(kind, k))


C, P = (lambda k, n=1: _leg("C", k, n)), (lambda k, n=1: _leg("P", k, n))

# name, view, legs, options P&L, underlying exposure, family, (intent, colour)
STRATEGIES = [
    ("Long put", "fear of a fall: a floor", "put 75 long", P(75), 1, "Hedge", ("BEARISH ▼", BEAR)),
    ("Long call", "fear of a rise: a cap", "call 75 long", C(75), -1, "Hedge", ("BULLISH ▲", BULL)),
    ("Collar (producer)", "floor 68, cap 82", "put 68 long + call 82 short", P(68) - C(82), 1, "Hedge",
     ("BEARISH ▼", BEAR)),
    ("Risk reversal (refiner)", "the collar's mirror", "call 82 long + put 68 short", C(82) - P(68), -1, "Hedge",
     ("BULLISH ▲", BULL)),
    ("Seagull (producer)", "cheaper collar, no crash cover", "+ put 60 short", P(68) - C(82) - P(60), 1, "Hedge",
     ("mildly BEARISH ▼", BEAR)),
    ("Bull call spread", "moderate rise", "call 75 long + call 85 short", C(75) - C(85), 0, "Direction",
     ("mildly BULLISH ▲", BULL)),
    ("Bear put spread", "moderate fall", "put 75 long + put 65 short", P(75) - P(65), 0, "Direction",
     ("mildly BEARISH ▼", BEAR)),
    ("Ratio 1x2", "rise to 85, not beyond", "call 75 long + 2 call 85 short", C(75) - C(85, 2), 0, "Direction",
     ("mildly BULLISH ▲", BULL)),
    ("Long straddle", "big move, direction unknown", "call 75 + put 75 long", C(75) + P(75), 0, "Volatility",
     ("IT WILL MOVE ↕", GREY)),
    ("Long strangle", "very big move, cheaper", "put 68 + call 82 long", P(68) + C(82), 0, "Volatility",
     ("IT WILL MOVE ↕", GREY)),
    ("Butterfly", "nothing moves, limited loss", "call 68 + 82 long, 2 call 75 short",
     C(68) - C(75, 2) + C(82), 0, "Volatility", ("NEUTRAL, NO MOVE ◆", GREY)),
    ("Iron condor", "stays within 68-82", "put 60/68, call 82/90", P(60) - P(68) - C(82) + C(90), 0,
     "Volatility", ("NEUTRAL, NO MOVE ◆", GREY)),
    ("Synthetic future", "a future made of options", "call 75 long + put 75 short", C(75) - P(75), 0,
     "Synthetic", ("BULLISH ▲", BULL)),
    ("Protective put", "cargo + a floor", "put 70 long", P(70), 1, "Hedge", ("BULLISH but insured ▲", BULL)),
    ("Covered call", "cargo + income", "call 82 short", -C(82), 1, "Hedge", ("NEUTRAL / mildly ▲", GREY)),
]


def main(path=Path(__file__).with_name("strategies_cheatsheet.png")):
    use_style()
    fig, axes = plt.subplots(5, 3, figsize=(13, 19))
    for ax, (name, view, legs, pnl, expo, fam, (intent, colour)) in zip(axes.flat, STRATEGIES):
        ax.axhline(0, color=MUTED, lw=1)
        ax.axvline(F0, color=MUTED, lw=0.8, ls=(0, (1, 2)))
        ax.plot(F, U if expo == 0 else expo * U, color=MUTED, lw=1.6, ls=(0, (5, 3)))
        ax.plot(F, pnl, color=FAMILY[fam], lw=2.2)
        if expo:
            ax.plot(F, expo * U + pnl, color="white", lw=2.6)
        ax.set_ylim(-28, 28)
        ax.set_xticks([60, 75, 90])
        ax.set_yticks([-20, 0, 20])
        ax.set_title(name, loc="left", fontsize=13, fontweight="bold", color=FAMILY[fam])
        ax.text(0.02, 0.97, view, transform=ax.transAxes, fontsize=10, va="top", color="white")
        ax.text(0.02, 0.04, f"{legs}\n{EXPOSURE[expo]}", transform=ax.transAxes, fontsize=8.5, va="bottom",
                color=MUTED)
        ax.text(0.98, 0.04, intent, transform=ax.transAxes, fontsize=10.5, fontweight="bold", ha="right",
                va="bottom", color=colour, bbox=dict(boxstyle="round,pad=0.3", fc="#1a1a1a", ec=colour, lw=1))
    fig.suptitle(f"P&L at expiry (premiums included, vol {VOL:.0%}, {T * 12:.0f} months), Brent at {F0:.0f}",
                 fontsize=15, x=0.02, ha="left", color="white")
    handles = [plt.Line2D([0], [0], color=c, lw=3) for c in FAMILY.values()]
    handles += [plt.Line2D([0], [0], color=MUTED, lw=2, ls=(0, (5, 3))), plt.Line2D([0], [0], color="white", lw=3)]
    fig.legend(handles, [*FAMILY, "underlying", "net (exposure + options)"], loc="upper right", ncol=3,
               frameon=False, fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.965), h_pad=2.5)
    fig.savefig(path, dpi=95, bbox_inches="tight")


if __name__ == "__main__":
    main()
