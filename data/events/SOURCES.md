# Event inputs: source manifest

## `cpi_releases.csv`: US CPI release times (H-015)
| Field | Value |
|---|---|
| Event type | US Consumer Price Index news release, Bureau of Labor Statistics |
| Primary source | BLS archived news releases, one page per release: `https://www.bls.gov/news.release/archives/cpi_MMDDYYYY.htm` (index: `https://www.bls.gov/bls/news-release/cpi.htm`) |
| Read on | 2026-12-04, in a browser (bls.gov returns 403 to scripted clients, and that block was not bypassed) |
| Rows | 38 releases, 2021-10-13 → 2024-11-13. 36 fall inside train (2021-11-10 → 2024-11-10) |
| Release date | the date in each archive URL, confirmed by the page's embargo line "embargoed until 8:30 a.m. (ET) <date>" |
| Release time | 08:30 America/New_York for every row (embargo line), converted to UTC with the IANA zone database. EDT → 12:30Z, EST → 13:30Z |
| Advance schedule | each release states the date of the next one ("scheduled to be released on …"), recorded as `next_release_announced`. For every consecutive pair the announced date equals the actual next release date (asserted in `tests/test_cpi_timing.py`), so there were **no schedule changes** in this period. BLS also publishes each year's schedule in advance |
| Not used | CPI values, consensus forecasts and surprises. The first study uses release timing only |

Outside this table: the October 2025 CPI was never published (2025 lapse in appropriations). That falls in the validation and test periods and matters only if H-015 ever reaches validation.

## Candles
OKX spot 4h candles for the 18 dev pairs and BTC/USDT 1h (for the exposure benchmark), downloaded
2026-12-04 with `freqtrade download-data` (Freqtrade 2026.10) for 2021-11-10 → 2024-11-11. They are not
committed (see `.gitignore`). All 18 pairs have all 6,576 4h candles in train (2021-11-10 00:00 → 2024-11-09 20:00, end exclusive), with no gaps. The download also holds the 6 candles of 2024-11-10: the backtest's final force-exit mark uses the open of the 2024-11-10 00:00 candle, at the train boundary, as E-001 did. The data starts
at train start, as in E-001. Re-running E-001 on this data (E-001R) reproduces every recorded metric.
