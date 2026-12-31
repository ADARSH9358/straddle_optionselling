import duckdb, json, sys, pandas as pd, numpy as np
from engine import Cycle, slip, charges_points
U = sys.argv[1]
R = json.load(open(f'results_{U}.json'))
con = duckdb.connect()
out = []
for t in R['results']['base']:
    e = t['expiry']
    df = con.sql(f"select * from read_parquet('byexp_{U}/expiry={e}/*.parquet')").df()
    cyc = Cycle(df, e)
    d0, i0 = cyc.entry_index(45)
    ix = cyc.exit_index(21, i0)
    jp, jc = cyc.colidx[f"PE{t['pe']}"], cyc.colidx[f"CE{t['ce']}"]
    P, D = cyc.P, cyc.D
    rec = dict(entry_ts=str(cyc.ts[i0])[:16], exit_ts=str(cyc.ts[ix])[:16],
               pe_in=P[i0, jp], ce_in=P[i0, jc], pe_out=P[ix, jp], ce_out=P[ix, jc],
               pe_d=D[i0, jp], ce_d=D[i0, jc])
    cr = rec['pe_in'] + rec['ce_in']; gr = cr - rec['pe_out'] - rec['ce_out']
    assert abs(cr - t['credit']) < 0.02 and abs(gr - t['gross']) < 0.02, (e, cr, t['credit'], gr, t['gross'])
    out.append({**{k: t[k] for k in ['expiry','entry','exit','entry_dte','exit_dte','days','pe','ce','spot0','spot1','move_pct','max_up','max_dn','credit','gross','cost','pnl','ivr']},
                **{k: (round(float(v), 2) if not isinstance(v, str) else v) for k, v in rec.items()}})
json.dump(out, open(f'base_legs_{U}.json', 'w'))
print(U, len(out), 'all match')
