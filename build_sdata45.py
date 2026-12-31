import json, math, pandas as pd


def clean(o):
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [clean(v) for v in o]
    return o


STAT_KEYS = ['n', 'skipped', 'win', 'total_pts', 'avg_pts', 'avg_win', 'avg_loss', 'best', 'worst', 'pf', 'maxdd_pts',
             'maxdd_rom', 'total_rom', 'ann_rom', 'avg_rom', 'worst_rom', 'calmar', 'sharpe', 'avg_days', 'avg_credit',
             'avg_credit_pct', 'avg_cost', 'avg_adj', 'reasons', 'yearly']
out = {}
for U in ['NIFTY', 'BANKNIFTY']:
    S = json.load(open(f'sstats45_{U}.json'))
    d = {'days': S['days'], 'cycles': S['cycles'], 'v': {}, 'grid': {}}
    for k, s in S['variants'].items():
        st = {x: s[x] for x in STAT_KEYS}
        if k.startswith('g') and not k.startswith('g45_'):
            d['grid'][k] = st
            continue
        st['eq'] = s['eq']
        st['eqp'] = s['eq_pts']
        st['trades'] = [[t['expiry'], t['entry'], t['exit'], t['K'], t['spot0'], t['spot1'], t['move_pct'], t['credit'],
                         t['pnl'], t['rom'], t['reason'], t['ivr'], t['max_up'], t['max_dn'], t['n_adj'], t['days'],
                         sum(1 for e in t['events'] if e['type'] == 'leg_sl')]
                        for t in s['trades']]
        d['v'][k] = st
    # strangle (previous video) for comparison, mapped onto these days
    P = json.load(open(f'../bt/stats_{U}.json'))
    pb = P['variants']['base']
    sd = pd.to_datetime(P['days'])
    days = pd.to_datetime(S['days'])
    eq = pd.Series(pb['eq'], index=sd).reindex(sd.union(days)).ffill().reindex(days).fillna(0)
    eqp = pd.Series(pb['eq_pts'], index=sd).reindex(sd.union(days)).ffill().reindex(days).fillna(0)
    st = {x: pb[x] for x in STAT_KEYS if x in pb}
    st['eq'] = [round(float(x), 2) for x in eq.values]
    st['eqp'] = [round(float(x), 1) for x in eqp.values]
    st['trades'] = []
    d['strangle'] = st
    out[U] = d
MONS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
miss = {}
for U in out:
    cyc = out[U]['cycles']
    have = {c[:7] for c in cyc}
    ms = [str(p) for p in pd.period_range(cyc[0][:7], cyc[-1][:7], freq='M') if str(p) not in have]
    miss[U] = (', '.join(MONS[int(m[5:]) - 1] + ' ' + m[:4] for m in ms) or 'none') + ' (latest cycle in the data: ' + MONS[int(cyc[-1][5:7]) - 1] + ' ' + cyc[-1][:4] + ' expiry)'
txt = 'window.BT=' + json.dumps(clean(out), separators=(',', ':'), allow_nan=False) + ';window.MISSING=' + json.dumps(miss, ensure_ascii=False) + ';'
open('sdata45.js', 'w', encoding='utf-8').write(txt)
print(round(len(txt) / 1e6, 2), 'MB')
