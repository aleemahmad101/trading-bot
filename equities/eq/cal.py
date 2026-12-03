"""Approximate NYSE session calendar (known in advance, so using it is not lookahead).
Misses one-off closures (2001-09-11..14, 2012-10-29/30, funerals); acceptable for calendar rules."""
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday)
from pandas.tseries.offsets import CustomBusinessDay


class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=nearest_workday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay, Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("July4", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


SESSION = CustomBusinessDay(calendar=NYSE())


def sessions(start, end):
    return pd.date_range(start, end, freq=SESSION)


def next_session(dates):
    dates = pd.DatetimeIndex(dates)
    cal = sessions(dates.min() - pd.Timedelta(days=1), dates.max() + pd.Timedelta(days=15))
    return cal[cal.searchsorted(dates, side="right")]
