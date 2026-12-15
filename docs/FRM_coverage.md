# FRM Part II coverage

What the repo covers of each reading, and what is worth coding for a commodity trading desk.

✅ covered · 🟡 in part · ❌ missing and useful · ⚪ to read only (little to code for a commodity desk)

## Book 1: Market risk (R1–18)

| R | Topic | | Where / what to add |
|---|---|---|---|
| 1 | Market risk measures: historical and parametric VaR, ES | 🟡 | VaR in 05, 06, 16, 17; ES to add next to every VaR |
| 2 | Non-parametric: bootstrap, age- and vol-weighted, filtered HS | ❌ | compare them on the real WTI history |
| 3 | Extreme value theory, POT, GPD | ❌ | the tails of crude (April 2020, March 2026) |
| 4 | Backtesting VaR: Kupiec, conditional coverage, Basel zones | ❌ | backtest our VaR on a year of real prices |
| 5 | VaR mapping | 🟡 | delta mapping in 14, 15; options mapped to delta and gamma |
| 6 | VaR model validation | ⚪ | |
| 7 | Backtesting with PIT | ❌ | with R4 |
| 8 | Correlation basics | 🟡 | crack correlation in 12 |
| 9 | Empirical properties of correlation | ❌ | WTI / Brent / HO correlations through time, in stress |
| 10 | Correlation modelling, copulas | ❌ | later |
| 11 | Regression hedging and PCA | ❌ | hedge ratio of jet against HO; PCA of the futures curve |
| 12–16 | Interest-rate term structure models | ⚪ | |
| 17 | Volatility smiles and surfaces | ✅ | 11 (real USO smile), 15, 16, 17 |
| 18 | Fundamental review of the trading book | ⚪ | |

## Book 2: Credit risk (R19–40)

| R | Topic | | Where / what to add |
|---|---|---|---|
| 19–26 | Credit fundamentals, governance, bank capital, scoring, country risk | ⚪ | |
| 27–29 | Default probabilities, credit VaR, portfolio credit risk | ⚪ | |
| 30 | Credit risk in derivatives | ❌ | with R37–38 |
| 31 | Credit derivatives | ⚪ | |
| 32, 36 | Derivatives markets, central clearing, CCPs | 🟡 | futures are cleared in every notebook; margins not yet |
| 33–34 | Counterparty risk, netting and close-out | ❌ | the OTC swaps and options the desk sells to clients |
| 35 | Margin and collateral | ❌ | variation and initial margin of the hedges (with Book 4) |
| 37 | Future value and exposure: EE, PFE | ❌ | PFE of a client swap by Monte Carlo |
| 38 | CVA, wrong-way risk | ❌ | an airline client that defaults when jet spikes: wrong-way risk |
| 39 | Stress testing counterparty exposures | ❌ | with R37 |
| 40 | Structured credit | ⚪ | |

## Book 4: Liquidity and treasury (R66–82)

| R | Topic | | Where / what to add |
|---|---|---|---|
| 66–67 | Trading and funding liquidity, liquidity-adjusted VaR | ❌ | margin calls of a hedge; LVaR with real bid/ask |
| 68, 72 | Early warning indicators, monitoring | ❌ | with the stress test |
| 71 | Intraday liquidity | ⚪ | |
| 74–76 | Liquidity stress testing, contingency funding | ❌ | a March-2026 shock on the margin of the hedges |
| 78 | Repo and financing | ❌ | inventory financing, cash-and-carry on the real curve |
| 69–70, 73, 77, 79–82 | Bank treasury, ALM, transfer pricing, USD funding | ⚪ | |

## Book 5: Risk and investment management (R83–107)

| R | Topic | | Where / what to add |
|---|---|---|---|
| 83–85 | Factors: carry, momentum, value | ❌ | skeleton in `notebooks/backlog/commodity_factors` |
| 86 | Portfolio construction | ❌ | skeleton in `notebooks/backlog/portfolio_construction` |
| 87 | Portfolio VaR: marginal, component, incremental | ❌ | next after the strategies |
| 88 | Risk budgeting | ❌ | next after the strategies |
| 89 | Performance evaluation | ❌ | skeleton in `notebooks/backlog/performance_evaluation` |
| 97, 103 | Market-driven scenarios, geopolitical risk | ❌ | plausible stress scenarios |
| 90–96, 98–102, 104–107 | Hedge funds, private markets, due diligence, AI, crypto, policy | ⚪ | |

Book 3 (operational risk) is not mapped: little to code for a commodity desk.
