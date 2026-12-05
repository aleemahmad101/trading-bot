"""NYSE session calendar (known in advance, so using it is not lookahead).

Regular holidays plus the one-off closures since 1999. A one-off closure is used only to find the next
session after a close; the trade happens at that session's open, after the closure was announced.
New Year's Day on a Saturday is not observed on the Friday before (NYSE was open 1999-12-31,
2004-12-31, 2010-12-31)."""
import pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday,
                                    sunday_to_monday)
from pandas.tseries.offsets import CustomBusinessDay


# One-off closures: 9/11, Reagan funeral, Ford funeral, Hurricane Sandy, Bush funeral, Carter funeral.
CLOSURES = ["2001-09-11", "2001-09-12", "2001-09-13", "2001-09-14", "2004-06-11", "2007-01-02",
            "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"]


class NYSE(AbstractHolidayCalendar):
    rules = [Holiday("NewYear", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay, Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("July4", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Christmas", month=12, day=25, observance=nearest_workday)] + [
        Holiday(f"Closed {d}", year=int(d[:4]), month=int(d[5:7]), day=int(d[8:])) for d in CLOSURES]


SESSION = CustomBusinessDay(calendar=NYSE())


def sessions(start, end):
    return pd.date_range(start, end, freq=SESSION)


def next_session(dates):
    dates = pd.DatetimeIndex(dates)
    cal = sessions(dates.min() - pd.Timedelta(days=1), dates.max() + pd.Timedelta(days=15))
    return cal[cal.searchsorted(dates, side="right")]
