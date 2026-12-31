import json, sys, numpy as np, pandas as pd


def variant_stats(trades, all_days):
    tr = [t for t in trades if not t.get('skipped')]
    if not tr:
        return None
    pnl = np.array([t['pnl'] for t in tr])
    wins, losses = pnl[pnl > 0], pnl[pnl <= 0]
    marg = np.array([t['margin'] for t in tr])
    rom = pnl / marg
    s = []
    for t in tr:
        m = pd.Series({pd.Timestamp(d): p for d, p in t['mtm']})
        m = m[~m.index.duplicated(keep='last')].sort_index()
        m = m.reindex(all_days).ffill()
        m[all_days < pd.Timestamp(t['entry'])] = 0
        s.append(m.fillna(0))
    eq = pd.concat(s, axis=1).sum(axis=1)
    eq_rom = pd.concat([x / mg for x, mg in zip(s, marg)], axis=1).sum(axis=1) * 100
    dd = eq - eq.cummax().clip(lower=0)
    dd_rom = eq_rom - eq_rom.cummax().clip(lower=0)
    first, last = pd.Timestamp(tr[0]['entry']), pd.Timestamp(tr[-1]['exit'])
    years = (last - first).days / 365.25
    monthly = eq_rom.resample('ME').last().diff().dropna()
    sharpe = float(monthly.mean() / monthly.std() * np.sqrt(12)) if monthly.std() > 0 else None
    yearly = {}
    for t, r in zip(tr, rom):
        y = t['exit'][:4]
        yearly[y] = yearly.get(y, 0) + r * 100
    reasons = pd.Series([t['reason'] for t in tr]).value_counts().to_dict()
    return {
        'n': len(tr), 'skipped': len(trades) - len(tr),
        'win': round(float((pnl > 0).mean() * 100), 1),
        'total_pts': round(float(pnl.sum()), 1), 'avg_pts': round(float(pnl.mean()), 2),
        'avg_win': round(float(wins.mean()), 1) if len(wins) else 0,
        'avg_loss': round(float(losses.mean()), 1) if len(losses) else 0,
        'best': round(float(pnl.max()), 1), 'worst': round(float(pnl.min()), 1),
        'pf': round(float(wins.sum() / -losses.sum()), 2) if losses.sum() < 0 else None,
        'maxdd_pts': round(float(dd.min()), 1), 'maxdd_rom': round(float(dd_rom.min()), 1),
        'total_rom': round(float(rom.sum() * 100), 1), 'ann_rom': round(float(rom.sum() * 100 / years), 1),
        'avg_rom': round(float(rom.mean() * 100), 2), 'worst_rom': round(float(rom.min() * 100), 1),
        'calmar': round(float(rom.sum() * 100 / years / -dd_rom.min()), 2) if dd_rom.min() < 0 else None,
        'sharpe': round(sharpe, 2) if sharpe is not None else None,
        'avg_days': round(float(np.mean([t['days'] for t in tr])), 1),
        'avg_credit': round(float(np.mean([t['credit'] for t in tr])), 1),
        'avg_credit_pct': round(float(np.mean([t['credit'] / t['spot0'] * 100 for t in tr])), 2),
        'avg_cost': round(float(np.mean([t['cost'] for t in tr])), 2),
        'avg_adj': round(float(np.mean([t['n_adj'] for t in tr])), 2),
        'reasons': reasons, 'yearly': {k: round(v, 1) for k, v in sorted(yearly.items())},
        'eq': [round(float(x), 2) for x in eq_rom.values],
        'eq_pts': [round(float(x), 1) for x in eq.values],
        'trades': [{k: t[k] for k in ['expiry', 'entry', 'exit', 'entry_dte', 'exit_dte', 'days', 'K', 'spot0', 'spot1',
                                       'move_pct', 'max_up', 'max_dn', 'credit', 'pnl', 'reason', 'ivr', 'n_adj', 'events']}
                   | {'rom': round(float(r * 100), 2)} for t, r in zip(tr, rom)],
    }


if __name__ == '__main__':
    U = sys.argv[1]
    PFX = sys.argv[2] if len(sys.argv) > 2 else ''
    R = json.load(open(f'sresults{PFX}_{U}.json'))
    keep = {t['expiry'] for t in R['results']['base']}       # common cycle set (hold-to-expiry needs expiry-day data)
    res = {k: [t for t in v if t.get('skipped') or t['expiry'] in keep] for k, v in R['results'].items()}
    # Buyers: measure % returns on the same capital as the seller (12% of notional), not on the premium paid.
    # Premium-based ROM sums % returns of cheap and expensive months equally, so it can disagree with the rupee P&L.
    for vd in R['variants']:
        if vd.get('side') == 'long':
            for t in res[vd['name']]:
                if not t.get('skipped'):
                    t['margin'] = round(0.12 * t['spot0'], 2)
    days = set()
    for v in res.values():
        for t in v:
            if not t.get('skipped'):
                days.update(pd.Timestamp(d) for d, _ in t['mtm'])
    all_days = pd.DatetimeIndex(sorted(days))
    out = {'variants': {}}
    for vd in R['variants']:
        st = variant_stats(res[vd['name']], all_days)
        if st:
            st['cfg'] = vd
            out['variants'][vd['name']] = st
    out['ivr'] = R['ivr']
    out['days'] = [str(d.date()) for d in all_days]
    out['cycles'] = sorted(keep)
    json.dump(out, open(f'sstats{PFX}_{U}.json', 'w'))
    rows = [[k, s['n'], s['win'], s['total_pts'], s['avg_pts'], s['worst'], s['maxdd_pts'], s['ann_rom'], s['maxdd_rom'],
             s['sharpe'], s['pf'], s['avg_days'], s['avg_cost'], s['avg_adj']] for k, s in out['variants'].items()]
    df = pd.DataFrame(rows, columns=['v', 'n', 'win', 'tot', 'avg', 'worst', 'dd', 'annROM', 'ddROM', 'sharpe', 'pf', 'days', 'cost', 'adj'])
    pd.set_option('display.width', 250)
    print(df.to_string())
