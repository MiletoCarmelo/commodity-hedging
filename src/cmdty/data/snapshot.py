"""Market data snapshots: download from Yahoo once, then read the saved CSV.

Notebooks read real prices without needing the network on every run: the first run (where
Yahoo is reachable) writes data/market/<name>.csv, later runs read it.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .yahoo import DateLike, YahooFinanceClient, YahooFinanceError


def load_or_fetch(
    path: str | Path,
    tickers: dict[str, str],
    start: DateLike,
    end: DateLike,
    fields: tuple[str, ...] = ("close",),
    client: YahooFinanceClient | None = None,
) -> pd.DataFrame:
    """Daily prices of several tickers, one column per name and field (e.g. 'HOG27_close').

    Read from `path` if it exists, otherwise downloaded from Yahoo and saved there.
    """
    path = Path(path)
    if path.exists():
        return pd.read_csv(path, index_col="date", parse_dates=["date"])
    client = client or YahooFinanceClient()
    try:
        frames = {name: client.history(ticker, start, end) for name, ticker in tickers.items()}
    except YahooFinanceError as exc:
        raise YahooFinanceError(
            f"{exc}. Run once where Yahoo is reachable: the prices are then saved to {path}"
        ) from exc
    columns = {f"{name}_{f}": df[f] for name, df in frames.items() for f in fields}
    out = pd.concat(columns, axis=1, join="inner").sort_index()
    out.index = out.index.tz_localize(None)
    out.index.name = "date"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path)
    return out
