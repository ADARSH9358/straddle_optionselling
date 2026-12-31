window.VERDICT = function (IDX, D, h) {
  const V = h.V, m = h.money, o = IDX === 'NIFTY' ? 'BANKNIFTY' : 'NIFTY', O = D[o].v;
  const verb = x => x > 0 ? 'made' : 'lost', sh = s => (s.sharpe ?? 0).toFixed(2);
  const b = V('base'), hx = V('g45_0'), se = V('series'), st = V('strangle');
  const STOPS = ['sl25', 'sl50', 'sl100', 'lsl25', 'lsl50', 'lsl100', 'lsl25c', 'lsl50c'];
  const better = STOPS.filter(k => (V(k).sharpe ?? -9) > (b.sharpe ?? 0) + 0.05);
  const l25 = V('lsl25');
  const pt25 = V('pt25'), pt50 = V('pt50');
  const adj = ['adj2', 'adj3', 'adj4'].map(k => [k, V(k)]).sort((a, c) => (c[1].sharpe ?? -9) - (a[1].sharpe ?? -9))[0];
  const fly = V('fly5'), L = V('long');
  return [
    [b.total_pts > 0 ? 'The 45→21 straddle works' : 'The 45→21 straddle struggled here',
    `Selling the ATM straddle at 45 DTE and closing at 21 DTE ${verb(b.total_pts)} ${m(Math.abs(b.total_pts))} over ${b.n} cycles, with ${b.win.toFixed(0)}% winning months and a Sharpe of ${sh(b)}. On ${o} the same rules ${verb(O.base.total_pts)} money too (${O.base.win.toFixed(0)}% wins, Sharpe ${(O.base.sharpe ?? 0).toFixed(2)}).`],
    ['The 21-DTE exit is the edge',
      `Holding the very same straddles to expiry ${verb(hx.total_pts)} ${m(Math.abs(hx.total_pts))}, and the popular series-start → expiry straddle ${verb(se.total_pts)} ${m(Math.abs(se.total_pts))}. The last three weeks carry the gamma, and an ATM straddle has the most of it. Same lesson as the strangle, only louder.`],
    ['Stop losses mostly cost money',
      `${better.length} of 8 stop rules improved the Sharpe on ${IDX}${better.length ? ` (${better.map(k => h.NAMES[k]).join(', ')})` : ''}. Stops do shrink the worst trade: a 25% leg stop cut it from ${m(b.worst)} to ${m(l25.worst)}, but total P&L moved to ${m(l25.total_pts, { sign: 1 })}. With a 21-DTE exit already capping the holding period, many stops just lock in losses that would have recovered.`],
    ['Targets, re-centring and wings: little or no help',
      `A 50% profit target rarely triggers before 21 DTE (${m(pt50.total_pts, { sign: 1 })}, almost the same as no target); a 25% target made ${m(pt25.total_pts, { sign: 1 })}. The best re-centring rule (${h.NAMES[adj[0]]}) made ${m(adj[1].total_pts, { sign: 1 })} after ~${adj[1].avg_cost.toFixed(0)} pts a cycle in costs. A ±5% iron fly ${verb(fly.total_pts)} ${m(Math.abs(fly.total_pts))}: the wings eat the premium.`],
    ['Straddle vs strangle',
      `At the same 45→21 timing the straddle ${verb(b.total_pts)} ${m(Math.abs(b.total_pts))} vs ${m(st.total_pts, { sign: 1 })} for the 16Δ strangle, with Sharpe ${sh(b)} vs ${sh(st)}. The straddle collects much more premium, but its worst drawdown was ${b.maxdd_rom.toFixed(0)}% of margin vs ${st.maxdd_rom.toFixed(0)}% for the strangle. More reward, more pain.`],
    ['The buyer is on the losing side, but respect the tail',
      `Buying the same 45→21 straddle ${verb(L.total_pts)} ${m(Math.abs(L.total_pts))}: that's the premium the seller harvests. The seller still saw a ${b.maxdd_rom.toFixed(0)}% mark-to-market drawdown on margin (${m(b.maxdd_pts)}). Size small: keep 2–3× the exchange margin per lot so one COVID-style month doesn't end the strategy.`]
  ];
};
