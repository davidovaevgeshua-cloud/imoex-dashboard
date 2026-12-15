"""Daily Europe Brent Spot Price FOB, USD/bbl, EIA via FRED."""
from io import BytesIO
from pathlib import Path
import os
from urllib.request import urlopen
import pandas as pd

url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU"
with urlopen(url, timeout=40) as response:
    raw = response.read()
df = pd.read_csv(BytesIO(raw), na_values=["."])
df.columns = ["date", "brent_spot"]
df = df[df.date >= "2014-01-01"].dropna().sort_values("date")
if len(df) < 2000 or (df.brent_spot<=0).any() or df.date.duplicated().any():
    raise ValueError("Invalid spot series")
df.to_csv(Path(os.environ["WORKDIR"]) / "brent_spot.csv", index=False)
