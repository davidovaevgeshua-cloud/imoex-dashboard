"""Daily Urals FOB (USD/bbl) from the TankerMap market feed; automated use agreed with TankerMap.

Bars are merged into data/urals_tankermap.csv. A date already stored is replaced only by a bar
fetched later, so corrections published by the feed are kept and nothing is deleted.
"""
import os
from pathlib import Path

import pandas as pd
import requests

URL = "https://tankermap.com/api/market-data/urals"
path = Path(os.environ["WORKDIR"]) / "urals_tankermap.csv"

response = requests.get(URL, params={"period": "MAX"}, timeout=40,
                        headers={"User-Agent": "imoex-dashboard (github.com/davidovaevgeshua-cloud/imoex-dashboard)"})
response.raise_for_status()
bars = pd.DataFrame(response.json()["bars"]).rename(columns={"time": "date"})
bars = bars[["date", "close", "volume", "fetched_at"]]
if len(bars) < 20 or not (bars.close > 0).all():
    raise ValueError("Invalid Urals response")
book = pd.concat([pd.read_csv(path), bars]) if path.exists() else bars
book = (book.sort_values(["date", "fetched_at"])
            .drop_duplicates("date", keep="last").sort_values("date"))
book.to_csv(path, index=False)
print("Urals:", len(book), "bars, last", book.date.iloc[-1], book.close.iloc[-1])
