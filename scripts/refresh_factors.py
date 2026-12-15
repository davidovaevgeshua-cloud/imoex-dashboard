"""Join the latest observations by effective date, including corrections to past sessions."""
import os
from pathlib import Path
import numpy as np
import pandas as pd

root = Path(os.environ["WORKDIR"])


def series(name):
    df = pd.read_csv(root / (name + ".csv"))
    df["date"] = pd.to_datetime(df.date.str[:10], format="%Y-%m-%d")
    return df.drop_duplicates("date", keep="last").set_index("date").sort_index()


# Official monthly Urals (MinEcon/MinFin) is joined with the TankerMap FOB feed from its first bar.
# Over 2024-2025 the official monthly averages exceed the TankerMap monthly means by 1.12 USD/bbl on average.
TANKERMAP_OFFSET = 1.12


def urals(brent):
    """Daily Urals, USD/bbl. Before the feed: Brent scaled to the official monthly average of that month."""
    monthly = pd.read_csv(root / "urals_monthly.csv").set_index("month").urals
    bars = series("urals_tankermap")
    bars = bars.loc[bars.volume > 0, "close"]  # zero-volume bars are filled values, not quotes
    median = bars.rolling(7, center=True, min_periods=3).median()
    bars = bars[(np.log(bars / median)).abs() <= 0.15] + TANKERMAP_OFFSET
    month = brent.index.strftime("%Y-%m")
    ratio = monthly / brent.groupby(month).mean()
    proxy = brent * month.map(ratio).values
    start = bars.index.min()
    out = proxy.where(brent.index < start)
    later = brent.index >= start
    out[later] = bars.reindex(brent.index[later]).values
    out = out.ffill()
    if out.isna().any():
        raise ValueError("Нет данных Urals")
    return out


old = series("imoex_factors")
erp = series("erp_daily")
moex = series("imoex_daily").imoex
if moex.index.max() < old.index.max() or len(moex) < len(old) * .95:
    raise ValueError("Неполная история IMOEX")
f = moex.loc[old.index.min():].to_frame()
# After the 2024 discontinuity use the CBR fixing, even on days with a stale TOM print.
fx = series("usdrub_daily").usdrub
cbr = series("usdrub_cbr").usdrub_cbr
f["usdrub"] = fx.reindex(f.index, method="ffill")
after = f.index >= "2024-06-12"
f.loc[after, "usdrub"] = cbr.reindex(f.index[after], method="ffill")
f["brent"] = series("brent_daily").brent.dropna().reindex(f.index, method="ffill")
# Prefer the published MOEX 5Y curve from ERP over the parametric fallback.
rates = erp.ofz5y.combine_first(series("ofz5y_cache").ofz5y)
rates = rates.combine_first(old.loc[old.index < rates.index.min(), "ofz5y"])
f["ofz5y"] = rates.dropna().reindex(f.index, method="ffill")
f["brent_rub"] = f.brent * f.usdrub
f["urals"] = urals(f.brent)
f["urals_ma3m"] = f.urals.rolling(63, min_periods=30).mean()
# Model factor: Brent in dollars averaged over 63 sessions (USD/RUB enters separately).
f["brent_ma3m"] = f.brent.rolling(63, min_periods=30).mean()
f["brent_rub_ma3m"] = f.brent_rub.rolling(63, min_periods=30).mean()
f["usdrub_yahoo"] = old.usdrub_yahoo
f["cnyrub"] = series("cnyrub_moex").cnyrub
if not (f[["imoex", "brent", "urals", "usdrub", "ofz5y"]] > 0).all().all():
    raise ValueError("Пропуск в основных факторах")
f.to_csv(root / "imoex_factors.csv")
print(f.tail(2))
