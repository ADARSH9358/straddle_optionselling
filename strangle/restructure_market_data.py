"""
Reshape per-year market-data bundles into the layout the backtest reads.

Source (one folder per year, possibly several underlyings):
    <source>/nifty-1min-2019/options/underlying=NIFTY/year=2019/month=11/part.parquet
    <source>/nifty-1min-2020/options/underlying=NIFTY/year=2020/month=01/part.parquet
    ...

Target (what extract.py globs):
    <target>/options/underlying=NIFTY/year=2019/month=11/part.parquet

Only options/.../part.parquet files are copied by default. CSV/XLSX copies,
README/TERMS/manifest/verify files, and futures/spot are ignored unless
--with-spot-futures is given (the backtest does not read them).

Files are COPIED, never moved or deleted from the source.

python restructure_market_data.py "C:/Users/adars/Downloads/45-21dte-staddle/unzip_banknifty" --target "C:/Users/adars/Downloads/45-21dte-staddle/market_data"

Usage:
    python restructure_market_data.py "D:/unzip_nifty" --target "C:/market_data"
    python restructure_market_data.py "D:/unzip_nifty" --dry-run
    python restructure_market_data.py "D:/unzip_nifty" --check-schema
"""
import argparse
import hashlib
import shutil
import sys
from pathlib import Path

REQUIRED_COLS = ["ts", "date", "expiry", "strike", "right", "close",
                 "volume", "spot", "iv", "delta", "dte", "moneyness"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def same_file(a: Path, b: Path) -> bool:
    return a.stat().st_size == b.stat().st_size and sha256(a) == sha256(b)


def place(src: Path, dst: Path, dry_run: bool, overwrite: bool, stats: dict, conflicts: list):
    """Copy src to dst, skipping identical files and reporting conflicting ones."""
    if dst.exists():
        if same_file(src, dst):
            stats["identical_skipped"] += 1
            return
        if not overwrite:
            conflicts.append((src, dst))
            stats["conflicts"] += 1
            return
    stats["copied"] += 1
    if dry_run:
        print(f"[dry-run] {src}  ->  {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def find_bundles(source: Path):
    """Folders that look like a bundle: name contains '1min' and has an options/ subfolder."""
    return sorted(
        p for p in source.iterdir()
        if p.is_dir() and "1min" in p.name.lower() and (p / "options").is_dir()
    )


def check_schema(path: Path) -> list:
    """Return the required columns missing from a parquet file (needs duckdb)."""
    import duckdb
    cols = duckdb.sql(f"DESCRIBE SELECT * FROM read_parquet('{path.as_posix()}')").df()["column_name"].tolist()
    return [c for c in REQUIRED_COLS if c not in cols]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path, help="folder containing the nifty-1min-YYYY / banknifty-1min-YYYY bundles")
    ap.add_argument("--target", type=Path, default=Path("C:/market_data"), help="output root (default C:/market_data)")
    ap.add_argument("--dry-run", action="store_true", help="print what would be copied, copy nothing")
    ap.add_argument("--overwrite", action="store_true", help="replace target files that differ from the source")
    ap.add_argument("--with-spot-futures", action="store_true", help="also copy futures/ and spot/ (not used by the backtest)")
    ap.add_argument("--check-schema", action="store_true", help="verify required columns in each options file (needs duckdb)")
    args = ap.parse_args()

    if not args.source.is_dir():
        sys.exit(f"Source folder not found: {args.source}")

    bundles = find_bundles(args.source)
    if not bundles:
        sys.exit(f"No bundles (folders with '1min' and an options/ subfolder) under {args.source}")
    print(f"Found {len(bundles)} bundle(s):")
    for b in bundles:
        print("  ", b.name)

    stats = {"copied": 0, "identical_skipped": 0, "conflicts": 0, "schema_bad": 0}
    conflicts = []
    seen_options = set()

    for bundle in bundles:
        # ---- options: options/underlying=X/year=Y/month=M/part.parquet ----
        for part in sorted((bundle / "options").glob("underlying=*/year=*/month=*/part.parquet")):
            rel = Path(*part.parts[-4:])  # underlying=X/year=Y/month=M/part.parquet
            seen_options.add(rel)
            if args.check_schema:
                missing = check_schema(part)
                if missing:
                    stats["schema_bad"] += 1
                    print(f"[schema] {part} is missing columns: {missing}")
            place(part, args.target / "options" / rel, args.dry_run, args.overwrite, stats, conflicts)

        # ---- optional: futures and spot (not read by the backtest) ----
        if args.with_spot_futures:
            for sub in ("futures", "spot"):
                for f in sorted((bundle / sub).glob("underlying=*/*.parquet")):
                    rel = Path(*f.parts[-2:])  # underlying=X/<file>
                    place(f, args.target / sub / rel, args.dry_run, args.overwrite, stats, conflicts)

    print()
    print(f"Options partitions found: {len(seen_options)}")
    print(f"Copied:                   {stats['copied']}")
    print(f"Already identical:        {stats['identical_skipped']}")
    print(f"Conflicts (not copied):   {stats['conflicts']}")
    if args.check_schema:
        print(f"Files with missing cols:  {stats['schema_bad']}")

    if conflicts:
        print("\nConflicts: target exists and differs from source. Nothing was overwritten.")
        for src, dst in conflicts:
            print(f"  source: {src}\n  target: {dst}")
        print("Re-run with --overwrite to replace them, after confirming which copy is correct.")
        sys.exit(1)

    if not args.dry_run:
        print(f"\nDone. Options are under {args.target / 'options'}")


if __name__ == "__main__":
    main()