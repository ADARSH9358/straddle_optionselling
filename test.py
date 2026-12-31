# from pathlib import Path

# def print_tree(dir_path: Path, prefix: str = "", folders_only: bool = False):
#     """Recursively prints a visual tree of the directory structure."""
#     if not dir_path.exists():
#         print(f"Error: The directory '{dir_path}' does not exist.")
#         return

#     # Get items, filter out files if folders_only=True, and sort (folders first, then alphabetically)
#     items = [
#         item for item in dir_path.iterdir()
#         if not folders_only or item.is_dir()
#     ]
#     items.sort(key=lambda x: (not x.is_dir(), x.name.lower()))

#     for index, item in enumerate(items):
#         is_last = (index == len(items) - 1)
#         connector = "└── " if is_last else "├── "
        
#         # Add a trailing slash to folders for clarity
#         display_name = f"{item.name}/" if item.is_dir() else item.name
#         print(f"{prefix}{connector}{display_name}")

#         if item.is_dir():
#             extension = "    " if is_last else "│   "
#             print_tree(item, prefix=prefix + extension, folders_only=folders_only)

# if __name__ == "__main__":
#     target_folder = Path("unzip_nifty")  # Update with full path if not in the same directory
    
#     print(f"{target_folder.name}/")
#     # Set folders_only=True if you only want to inspect the subfolder hierarchy
#     print_tree(target_folder, folders_only=False)



"""  
convert_unzip_to_byexp.py  
  
Converts the new unzip_nifty/<index>-1min-<year>/{options,spot,futures} layout  
into the old bt/byexp_<INDEX>/expiry=<date>/*.parquet cache format that  
srun45.py / engine.py / sengine.py already expect.  
  
VERIFY FIRST: run the `inspect_schema()` function below on your actual files  
and adjust COLUMN NAMES in `normalize_options()` before trusting the output.  
"""  
import duckdb  
import pandas as pd  
import glob  
import os  
  
SRC_ROOT = "unzip_nifty"          # root of the new layout  
DST_ROOT = "bt"                   # where byexp_<INDEX>/ should be written  
INDEX = "NIFTY"                   # or "BANKNIFTY"  
  
con = duckdb.connect()  
con.sql("SET threads=8")  
  
  
def inspect_schema():  
    """Run this first. Prints columns + a few sample rows for each dataset."""  
    opt_files = glob.glob(f"{SRC_ROOT}/*-1min-*/options/underlying={INDEX}/year=*/month=*/part.parquet")  
    fut_files = glob.glob(f"{SRC_ROOT}/*-1min-*/futures/underlying={INDEX}/*.parquet")  
    spot_files = glob.glob(f"{SRC_ROOT}/*-1min-*/spot/underlying={INDEX}/spot_1min.parquet")  
  
    for label, files in [("options", opt_files), ("futures", fut_files), ("spot", spot_files)]:  
        if not files:  
            print(f"[{label}] no files found, check SRC_ROOT/INDEX")  
            continue  
        f = files[0].replace(os.sep, "/")  
        print(f"\n=== {label}: {f} ===")  
        print(con.sql(f"describe select * from read_parquet('{f}')").df())  
        print(con.sql(f"select * from read_parquet('{f}') limit 5").df())  
  
  
def load_options():  
    """Union all year/month option parquet files for the index."""  
    pattern = f"{SRC_ROOT}/*-1min-*/options/underlying={INDEX}/year=*/month=*/part.parquet".replace(os.sep, "/")  
    # hive_partitioning=true will expose year=/month= as columns if needed  
    return con.sql(f"""  
        select * from read_parquet('{pattern}', hive_partitioning=true)  
    """).df()  
  
  
def load_spot():  
    """Union all year's spot parquet files for the index."""  
    pattern = f"{SRC_ROOT}/*-1min-*/spot/underlying={INDEX}/spot_1min.parquet".replace(os.sep, "/")  
    return con.sql(f"select * from read_parquet('{pattern}')").df()  
  
  
def normalize_options(df, spot_df):  
    """  
    Map new-layout columns -> old schema: ts, strike, r, close, delta, spot, dte, iv  
  
    *** ADJUST THESE RENAMES/DERIVATIONS AFTER inspect_schema() ***  
    Assumed guesses below -- replace with real column names once confirmed:  
      - timestamp column:      'ts'            (rename if different, e.g. 'timestamp' / 'datetime')  
      - option type column:    'option_type'    -> map to 'CE'/'PE' string, old code calls it 'r'  
      - strike column:         'strike'         (probably fine as-is)  
      - price column:          'close'          (probably fine as-is)  
      - expiry column:         'expiry'         (if present per-row; if NOT present, you must derive  
                                                  it from a separate expiry calendar / contract symbol)  
      - delta / iv columns:    'delta' / 'iv'   (if NOT present, compute via Black-Scholes using spot,  
                                                  strike, dte, a risk-free rate, and a volatility solver  
                                                  -- that is a nontrivial addition, not included here)  
    """  
    df = df.rename(columns={  
        "option_type": "r",   # <-- confirm real column name  
        # "timestamp": "ts",  # uncomment/adjust if needed  
    })  
  
    if "expiry" not in df.columns:  
        raise ValueError(  
            "No 'expiry' column found in options data -- you need to derive expiry per contract "  
            "before this script can group rows into byexp_<INDEX>/expiry=<date>/ partitions. "  
            "Check _manifest.json / README.md inside unzip_nifty for how expiry is encoded."  
        )  
  
    df["ts"] = pd.to_datetime(df["ts"])  
    df["expiry"] = pd.to_datetime(df["expiry"])  
    df["dte"] = (df["expiry"].dt.normalize() - df["ts"].dt.normalize()).dt.days  
  
    spot_df = spot_df.rename(columns={"close": "spot"}) if "spot" not in spot_df.columns else spot_df  
    spot_df["ts"] = pd.to_datetime(spot_df["ts"])  
    df = df.merge(spot_df[["ts", "spot"]], on="ts", how="left")  
  
    for col in ("delta", "iv"):  
        if col not in df.columns:  
            print(f"WARNING: '{col}' not present in source data -- it will be missing in output. "  
                  f"The backtest engine needs it (atm_col/strike selection, IV-rank calc). "  
                  f"You must add a Black-Scholes delta/IV computation here before this is usable.")  
            df[col] = pd.NA  
  
    return df[["ts", "strike", "r", "close", "delta", "spot", "dte", "iv"]]  
  
  
def write_byexp(df, index_name):  
    """Partition by expiry and write parquet files matching the old byexp_<INDEX>/expiry=<date>/ layout."""  
    out_dir = f"{DST_ROOT}/byexp_{index_name}"  
    os.makedirs(out_dir, exist_ok=True)  
    for expiry, g in df.groupby(df["ts"].dt.to_period("D").apply(lambda p: None) or df.groupby(pd.to_datetime(df["expiry"]).dt.date) if False else df.groupby(df["expiry"].dt.date)):  
        exp_str = expiry.isoformat()  
        exp_dir = os.path.join(out_dir, f"expiry={exp_str}")  
        os.makedirs(exp_dir, exist_ok=True)  
        g.drop(columns=["expiry"], errors="ignore").to_parquet(os.path.join(exp_dir, "part.parquet"), index=False)  
        print("wrote", exp_dir, len(g), "rows")  
  
  
if __name__ == "__main__":  
    print("Step 1: inspect schema (comment out once confirmed)")  
    inspect_schema()  
  
    print("Step 2: load + normalize")  
    opts = load_options()  
    spot = load_spot()  
    norm = normalize_options(opts, spot)  
  
    print("Step 3: write byexp_<INDEX> cache")  
    write_byexp(norm, INDEX)
