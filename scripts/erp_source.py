"""Refresh ERP data. Never execute source downloaded from another repository."""
import ast
import json
import os
from pathlib import Path
from io import BytesIO
from urllib.request import urlopen
import pandas as pd
import numpy as np

ROOT = Path(os.environ["WORKDIR"])
BASE = "https://raw.githubusercontent.com/davidovaevgeshua-cloud/erp-dashboard/main/"


def read(name):
    if os.getenv("ERP_DIR"):
        return (Path(os.environ["ERP_DIR"]) / name).read_bytes()
    with urlopen(BASE + name, timeout=30) as response:
        return response.read()


def update():
    daily = pd.read_csv(BytesIO(read("erp_daily.csv")), parse_dates=["date"])
    daily = daily[["date", "imoex", "ofz5y", "eps_fwd", "coe", "erp", "pe"]].sort_values("date")
    if len(daily) < 100 or daily.date.duplicated().any() or daily.isna().any().any():
        raise ValueError("ERP: неполный или дублированный ряд")
    if not (np.allclose(daily.erp, daily.eps_fwd/daily.imoex - daily.ofz5y/100, atol=1e-5)
            and np.allclose(daily.pe, daily.imoex/daily.eps_fwd, atol=1e-4)):
        raise ValueError("ERP: не сходятся P/E или премия")
    # DPS is not in erp_daily.csv. Read only the literal revision table.
    tree = ast.parse(read("core.py").decode("utf-8"))
    revisions = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                     and getattr(n.targets[0], "id", "") == "DPS_REVISIONS")
    if not revisions or not all(isinstance(d, dict) and all(0 <= v < 10000 for v in d.values())
                                for _, d in revisions):
        raise ValueError("DPS: ошибка структуры прогнозов")
    cache = ROOT / "erp_daily.csv"
    if cache.exists() and str(daily.date.max().date()) < pd.read_csv(cache).date.max():
        raise ValueError("ERP: источник старее кэша")
    daily.to_csv(cache, index=False)
    daily[["date", "eps_fwd"]].to_csv(ROOT / "eps_ntm_cache.csv", index=False)
    (ROOT / "dps_revisions.json").write_text(json.dumps(revisions, indent=2) + "\n")


def dps(day):
    revisions = json.loads((ROOT / "dps_revisions.json").read_text())
    current = [(dt, r) for dt, r in revisions if dt <= str(day.date())]
    if not current:
        return None
    dt, row = current[-1]
    y = day.year
    year = row.get(str(y), row.get("*"))
    nxt = row.get(str(y + 1), row.get("*"))
    if year is None or nxt is None:
        return None
    w = (pd.Timestamp(y+1, 1, 1) - day).days / (366 if day.is_leap_year else 365)
    return w * year + (1-w) * nxt


if __name__ == "__main__":
    update()
