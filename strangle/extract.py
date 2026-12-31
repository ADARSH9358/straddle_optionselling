import duckdb, glob, os, sys, time
u = sys.argv[1]
con = duckdb.connect()
con.sql("SET threads=8")
files = sorted(glob.glob(f"C:/market_data/options/underlying={u}/year=*/month=*/part.parquet"))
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
      where expiry in ({mlist}) and dte <= 70 and strike % 100 = 0 and abs(moneyness-1) < 0.25) TO '{out}' (FORMAT PARQUET)""")
    print(out, round(time.time()-t), flush=True)
pd.Series(monthly).to_csv(f"monthly_{u}.csv", index=False)
