'''

this result will be stored in the ex_NIFTY
In simple terms, it does the following:

1. Takes the underlying name (NIFTY or BANKNIFTY) from the command-line argument.

2. Finds all Parquet files for that underlying across different years and months.

3. Finds all unique expiry dates available in those files.

4. Selects monthly expiries only by grouping expiry dates by month and selecting the last expiry of each month.

5. Creates an output folder named ex_NIFTY or ex_BANKNIFTY.

6. Filters the original options data using these conditions:
- Only monthly expiry contracts.
- DTE (Days to Expiry) ≤ 70.
- Strike prices must be multiples of 100.
- Strike must be within ±25% of the underlying spot price.

'''



import duckdb, glob, os, sys, time
u = sys.argv[1]
con = duckdb.connect()
con.sql("SET threads=8")
files = sorted(glob.glob(f"C:/Users/adars/Downloads/45-21dte-staddle/market_data/options/underlying={u}/year=*/month=*/part.parquet"))

t=time.time()
exp = con.sql(f"select distinct expiry from read_parquet({[f.replace(os.sep,'/') for f in files]})").df()['expiry']
exp = sorted(set(exp))
import pandas as pd
s = pd.Series(pd.to_datetime(exp))
monthly = s.groupby(s.dt.to_period('M')).max().dt.date.tolist()
print(len(exp), 'expiries', len(monthly), 'monthly', time.time()-t, flush=True)
mlist = ",".join(f"DATE '{d}'" for d in monthly)
os.makedirs(f"ex_{u}", exist_ok=True)
for f in files:
    out = f"ex_{u}/" + "_".join(p.split('=')[1] for p in f.replace(os.sep,'/').split('/')[-3:-1]) + ".parquet"
    if os.path.exists(out): continue
    con.sql(f"""COPY (select (ts AT TIME ZONE 'Asia/Kolkata') as ts, date, expiry, strike::INT strike, "right" r,
      "close"::FLOAT AS "close", volume, spot, iv, delta, dte
      from read_parquet('{f.replace(os.sep,'/')}')
      where expiry in ({mlist}) and dte <= 70 and strike % 100 = 0 and abs(strike/spot-1) < 0.25) TO '{out}' (FORMAT PARQUET)""")
    print(out, round(time.time()-t), flush=True)
pd.Series(monthly).to_csv(f"monthly_{u}.csv", index=False)
