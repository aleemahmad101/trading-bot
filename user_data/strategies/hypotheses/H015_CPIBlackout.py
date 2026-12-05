"""H-015: H-001 with new entries blocked around US CPI releases (research/H-015_cpi_entry_blackout.md).

Identical to H001_DonchianTrend except populate_entry_trend: an entry signal on the candle with open time d
(decision time d + 4h = fill at the next candle open) is dropped when R - 4h <= d + 4h < R + 24h for any
release time R in the window file. Exits, sizing, stoploss and everything else are inherited unchanged.

Window file: JSON list of UTC timestamps, path from env H015_WINDOWS, default
data/events/h015_windows_train.json (written by scripts/cpi_study.py from data/events/cpi_releases.csv).
"""
import importlib.util
import json
import os
from pathlib import Path

import pandas as pd
from pandas import DataFrame

_HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("_h001_base", _HERE / "H001_DonchianTrend.py")
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)

ROOT = _HERE.parents[2]
DEFAULT_WINDOWS = ROOT / "data" / "events" / "h015_windows_train.json"
PRE = pd.Timedelta(hours=4)
POST = pd.Timedelta(hours=24)
CANDLE = pd.Timedelta(hours=4)


def load_releases():
    path = Path(os.environ.get("H015_WINDOWS", DEFAULT_WINDOWS))
    return pd.to_datetime(json.loads(path.read_text()), utc=True)


def blocked_mask(candle_open: pd.Series, releases) -> pd.Series:
    decision = pd.to_datetime(candle_open, utc=True) + CANDLE
    mask = pd.Series(False, index=candle_open.index)
    for R in releases:
        mask |= (decision >= R - PRE) & (decision < R + POST)
    return mask


class H015_CPIBlackout(_base.H001_DonchianTrend):
    def bot_start(self, **kwargs) -> None:
        self._releases = load_releases()

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe = super().populate_entry_trend(dataframe, metadata)
        releases = getattr(self, "_releases", None)
        if releases is None:
            releases = self._releases = load_releases()
        if "enter_long" in dataframe:
            dataframe.loc[blocked_mask(dataframe["date"], releases), "enter_long"] = 0
        return dataframe
