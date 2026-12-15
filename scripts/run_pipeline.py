"""Fetch inputs, validate & publish a single consistent snapshot. --offline reuses data/."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import shutil
import tempfile

scripts = Path(__file__).resolve().parent
root = Path(os.environ.get("WORKDIR", scripts.parent / "data")).resolve()
args = argparse.ArgumentParser()
args.add_argument("--offline", action="store_true", help="Skip network calls")
args.add_argument("--release", action="store_true", help="Archive the first forecast for each session")
options = args.parse_args()
os.environ.update(WORKDIR=str(root), OPENBLAS_NUM_THREADS="1")
os.environ["RECORD_RELEASE"] = "1" if options.release or not options.offline else "0"

feeds = {
    "fetch_imoex_usdrub": ["imoex_daily.csv","usdrub_daily.csv"],
    "fetch_brent": ["brent_daily.csv","brent_moex_raw.csv"],
    "fetch_brent_spot": ["brent_spot.csv"],
    "fetch_urals": ["urals_tankermap.csv"],
    "fetch_ofz5y": ["ofz5y_cache.csv","ofz10y_cache.csv"],
    "fetch_fx_alternatives": ["usdrub_cbr.csv","cnyrub_moex.csv"],
    "erp_source": ["erp_daily.csv","dps_revisions.json","eps_ntm_cache.csv"],
    "fetch_polymarket2": ["polymarket_ceasefire_raw.csv","polymarket_ceasefire_series.csv"],
    "fetch_kalshi": ["kalshi_KXZELENSKYPUTIN-29-VPUT.csv"],
    "fetch_polymarket_cm": ["polymarket_cm12.csv","polymarket_cm12_markets.csv"],
}


def run(name, timeout=600):
    print("▶", name, flush=True)
    subprocess.run([sys.executable, str(scripts/(name+".py"))], cwd=root,
                   timeout=timeout, check=True)


warnings = []
if not options.offline:
    import pandas as pd
    for name, files in feeds.items():
        with tempfile.TemporaryDirectory() as tmp:
            for file in files:
                if (root/file).exists():
                    shutil.copy(root/file, tmp)
            try:
                run(name, 180)
                for file in files:
                    if file.endswith(".csv") and (Path(tmp)/file).exists():
                        prev, curr = pd.read_csv(Path(tmp)/file), pd.read_csv(root/file)
                        if len(curr)<len(prev)*.95 or ("date" in prev and curr.date.max()<prev.date.max()):
                            raise ValueError(f"{file}: incomplete response")
            except (subprocess.SubprocessError, ValueError, OSError) as exc:
                print(f"::warning::{name}: {exc}. Using cache")
                warnings.append(name)
                for file in files:
                    if (Path(tmp)/file).exists():
                        shutil.copy(Path(tmp)/file, root)
os.environ["FEED_WARNINGS"] = ", ".join(warnings)

# Failure in any calculation stops deployment and leaves the previous Pages release in place.
for step in ["refresh_factors","model_imoex","backtest","scenarios2","synthetic_index","build_dashboard"]:
    run(step)
shutil.copyfile(root/"IMOEX_model_dashboard.html", scripts.parent/"index.html")

# Use the shipped snapshot tests as a publication gate on the normal build.
if root == (scripts.parent / "data").resolve() and (scripts.parent / "tests").is_dir():
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                   cwd=scripts.parent, check=True)
