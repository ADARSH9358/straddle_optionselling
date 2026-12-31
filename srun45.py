import duckdb, pandas as pd, numpy as np, json, sys, os, time, glob
from sengine import SV, simulate
from engine import Cycle

U = sys.argv[1]
ONLY = set(sys.argv[2].split(',')) if len(sys.argv) > 2 else None
BT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'bt'))
con = duckdb.connect()
con.sql("SET threads=8")
ex = f"{BT}/byexp_{U}/*/*.parquet".replace(os.sep, "/")
byexp = f"{BT}/byexp_{U}"

ivq = f"""
with a as (
  select date, expiry, dte, avg(iv) iv from read_parquet('{ex}', hive_partitioning=true)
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

V = []
def add(**kw):
    v = SV(**kw)
    assert v.name not in [x.name for x in V], v.name
    V.append(v)

E, X = 45, 21
add(name='base', entry=E, exit_dte=X)
for e in (30, 38, 45, 52, 60):
    for x in (21, 14, 7, 3, 0):
        if (e, x) != (E, X):
            add(name=f'g{e}_{x}', entry=e, exit_dte=x)
add(name='series', entry='series', exit_dte=0)
for x in (14, 7, 3):
    add(name=f's_x{x}', entry='series', exit_dte=x)
for f in (0.25, 0.5, 1.0):
    add(name=f'sl{int(f*100)}', entry=E, exit_dte=X, sl=f)
    add(name=f'lsl{int(f*100)}', entry=E, exit_dte=X, leg_sl=f)
    add(name=f'pt{int(f*100) if f < 1 else 75}', entry=E, exit_dte=X, pt=f if f < 1 else 0.75)
for f in (0.25, 0.5):
    add(name=f'lsl{int(f*100)}c', entry=E, exit_dte=X, leg_sl=f, to_cost=True)
add(name='pt50_sl50', entry=E, exit_dte=X, pt=0.5, sl=0.5)
add(name='pt25_sl50', entry=E, exit_dte=X, pt=0.25, sl=0.5)
for a in (0.02, 0.03, 0.04):
    add(name=f'adj{int(a*100)}', entry=E, exit_dte=X, adj=a)
for w in (0.03, 0.05, 0.08):
    add(name=f'fly{int(w*100)}', entry=E, exit_dte=X, wing=w)
add(name='fly5_pt25', entry=E, exit_dte=X, wing=0.05, pt=0.25)
add(name='ivr30', entry=E, exit_dte=X, ivr_min=30)
add(name='ivr50', entry=E, exit_dte=X, ivr_min=50)
add(name='ivr_lt30', entry=E, exit_dte=X, ivr_max=30)
add(name='long', side='long', entry=E, exit_dte=X)
add(name='long_hold', side='long', entry=E, exit_dte=0)
add(name='long_pt50', side='long', entry=E, exit_dte=X, pt=0.5)
add(name='long_ivr_lt30', side='long', entry=E, exit_dte=X, ivr_max=30)
if ONLY:
    V = [v for v in V if v.name in ONLY]
print(len(V), 'variants', flush=True)

exps = sorted(os.path.basename(p).split('=')[1] for p in glob.glob(f'{byexp}/expiry=*'))
results = {v.name: [] for v in V}
t = time.time()
prev = None
for e in exps:
    E = pd.Timestamp(e)
    prev_exp = prev if (prev is not None and (E - prev).days <= 40) else None
    prev = E
    files = glob.glob(f'{byexp}/expiry={e}/*.parquet')
    if not files:
        print('skip', e, 'no data', flush=True)
        continue
    df = con.sql(f"select ts, strike, r, \"close\", delta, spot, dte from read_parquet({[f.replace(os.sep,'/') for f in files]})").df()
    if df['dte'].max() < 20:
        print('skip', e, 'dte range', df['dte'].min(), df['dte'].max(), flush=True)
        continue
    cyc = Cycle(df, e)
    n = 0
    for v in V:
        r = simulate(cyc, v, prev_exp, ivr_by_day)
        if r is not None:
            if not r.get('skipped'):
                r['ivr'] = round(ivr_by_day.get(pd.Timestamp(r['entry']), float('nan')), 1)
            results[v.name].append(r)
            n += 1
    print(e, 'ok', n, 'prev', None if prev_exp is None else str(prev_exp.date()), round(time.time() - t), flush=True)

json.dump({'variants': [v.__dict__ for v in V], 'results': results,
           'ivr': {str(d.date()): round(x, 1) for d, x in ivr_by_day.items()}},
          open(f'sresults45_{U}{"_test" if ONLY else ""}.json', 'w'))
print('done', round(time.time() - t))
