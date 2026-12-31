import duckdb, pandas as pd, numpy as np, json, sys, os, time, glob
from engine import Cycle, Variant, simulate

U = sys.argv[1]
SUBSET = len(sys.argv) > 2 and sys.argv[2] == 'subset'
con = duckdb.connect()
con.sql("SET threads=8")
byexp = f"byexp_{U}"
if not os.path.exists(byexp):
    t = time.time()
    con.sql(f"COPY (select * from read_parquet('ex_{U}/*.parquet')) TO '{byexp}' (FORMAT PARQUET, PARTITION_BY (expiry))")
    print('partitioned', time.time() - t, flush=True)

# ---------- IV rank series: ATM IV of monthly with DTE closest to 45, at 10:00 ----------
ivq = f"""
with a as (
  select date, expiry, dte, avg(iv) iv from read_parquet('ex_{U}/*.parquet')
  where hour(ts)=10 and minute(ts) between 0 and 5 and abs(strike/spot-1) < 0.012 and dte between 25 and 70 and iv between 0.03 and 2
  group by 1,2,3)
select date, arg_min(iv, abs(dte-45)) iv from a group by 1 order by 1"""
iv = con.sql(ivq).df()
iv['date'] = pd.to_datetime(iv['date'])
iv = iv.set_index('date')['iv']
lo = iv.rolling(252, min_periods=60).min()
hi = iv.rolling(252, min_periods=60).max()
ivr = ((iv - lo) / (hi - lo) * 100).dropna()
ivr_by_day = {d: float(x) for d, x in ivr.items()}

# ---------- variants ----------
V = []
def add(**kw):
    v = Variant(**kw)
    if v.name not in [x.name for x in V]:
        V.append(v)

add(name='base', delta=0.16)
for d in [0.10, 0.16, 0.20, 0.25, 0.30, 0.50]:
    for pt in [None, 0.25, 0.5, 0.75]:
        add(name=f'd{int(d*100)}_pt{int(pt*100) if pt else 0}', delta=d, pt=pt)
for e in [30, 38, 45, 52, 60]:
    for x in [0, 7, 14, 21]:
        if x < e - 6:
            add(name=f'e{e}_x{x}', entry_dte=e, exit_dte=x)
for sl in [1.0, 2.0]:
    add(name=f'sl{int(sl*100)}', sl=sl)
    add(name=f'pt50_sl{int(sl*100)}', pt=0.5, sl=sl)
add(name='ic16_5', wing_delta=0.05)
add(name='ic16_5_pt50', wing_delta=0.05, pt=0.5)
add(name='ic20_5', delta=0.20, wing_delta=0.05)
add(name='ivr30', ivr_min=30)
add(name='ivr50', ivr_min=50)
add(name='ivr_lt30', ivr_max=30)
add(name='roll', roll=True)
add(name='roll_pt50', roll=True, pt=0.5)
add(name='hold_exp', exit_dte=0)
add(name='combo', pt=0.5, sl=2.0, ivr_min=30)
if SUBSET:
    keep = {'base', 'd16_pt50', 'd10_pt0', 'd30_pt0', 'd50_pt0', 'ic16_5', 'roll', 'pt50_sl200', 'hold_exp', 'ivr30', 'sl200', 'combo'}
    V = [v for v in V if v.name in keep]
print(len(V), 'variants', flush=True)

exps = sorted(os.path.basename(p).split('=')[1] for p in glob.glob(f'{byexp}/expiry=*'))
results = {v.name: [] for v in V}
t = time.time()
for e in exps:
    files = glob.glob(f'{byexp}/expiry={e}/*.parquet')
    df = con.sql(f"select ts, strike, r, \"close\", delta, spot, dte from read_parquet({[f.replace(os.sep,'/') for f in files]})").df()
    if df['dte'].max() < 35 or df['dte'].min() > 21:
        print('skip', e, 'dte range', df['dte'].min(), df['dte'].max(), flush=True)
        continue
    cyc = Cycle(df, e)
    n = 0
    for v in V:
        r = simulate(cyc, v, ivr_by_day)
        if r is not None:
            if not r.get('skipped'):
                r['ivr'] = round(ivr_by_day.get(pd.Timestamp(r['entry']), float('nan')), 1)
            results[v.name].append(r)
            n += 1
    print(e, 'ok', n, round(time.time() - t), flush=True)

json.dump({'variants': [v.__dict__ for v in V], 'results': results,
           'iv': {str(d.date()): round(float(x), 4) for d, x in iv.items()},
           'ivr': {str(d.date()): round(x, 1) for d, x in ivr_by_day.items()}},
          open(f'results_{U}.json', 'w'))
print('done', time.time() - t)
