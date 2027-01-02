import json, math
def clean(o):
    if isinstance(o, float): return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, list): return [clean(v) for v in o]
    return o
KEY = ['base', 'hold_exp', 'e45_x14', 'e45_x7', 'd10_pt0', 'd20_pt0', 'd25_pt0', 'd30_pt0', 'd50_pt0',
       'd16_pt25', 'd16_pt50', 'd20_pt25', 'sl100', 'sl200', 'pt50_sl200', 'ic16_5', 'ic20_5',
       'roll', 'ivr30', 'ivr_lt30', 'combo']
STAT_KEYS = ['n', 'skipped', 'win', 'total_pts', 'avg_pts', 'avg_win', 'avg_loss', 'best', 'worst', 'pf', 'maxdd_pts',
             'maxdd_rom', 'total_rom', 'ann_rom', 'avg_rom', 'worst_rom', 'calmar', 'sharpe', 'avg_days', 'avg_credit',
             'avg_credit_pct', 'avg_cost', 'reasons', 'yearly']
out = {}
# for U in ['NIFTY','BANKNIFTY']:
for U in ['NIFTY']:
    S = json.load(open(f'stats_{U}.json'))
    d = {'days': S['days'], 'v': {}, 'grid': {}}
    for k, s in S['variants'].items():
        st = {x: s[x] for x in STAT_KEYS}
        if k in KEY:
            st['eq'] = s['eq']
            st['eqp'] = s['eq_pts']
            st['trades'] = [[t['expiry'], t['entry'], t['exit'], t['pe'], t['ce'], t['spot0'], t['spot1'], t['move_pct'],
                             t['credit'], t['pnl'], t['rom'], t['reason'], t['ivr'], t['max_up'], t['max_dn'], t['rolls'], t['days']]
                            for t in s['trades']]
            d['v'][k] = st
        else:
            d['grid'][k] = st
        if k in KEY and (k.startswith('e') or k.startswith('d')):
            d['grid'][k] = {x: s[x] for x in STAT_KEYS}
    out[U] = d
txt = 'window.BT=' + json.dumps(clean(out), separators=(',', ':'), allow_nan=False) + ';'
open('data.js', 'w').write(txt)
print(len(txt) / 1e6, 'MB')
