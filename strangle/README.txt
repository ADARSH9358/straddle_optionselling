45-21 DTE strangle backtest - how to rerun
(run from this folder; needs python with duckdb, pandas, numpy)

1. python extract.py NIFTY              -> slims C:\market_data options to monthly expiries (ex_NIFTY/)
2. python run.py NIFTY                  -> simulates all variants (results_NIFTY.json)
   (for BANKNIFTY: set QTY=30 env var so per-order brokerage is charged at 30 qty)
3. python stats.py NIFTY                -> metrics + daily equity (stats_NIFTY.json)
4. python build_data.py                 -> data.js (needs both NIFTY and BANKNIFTY stats)
5. replace /*DATA*/ in template.html with the contents of data.js -> final HTML

Variants are defined in run.py (add(...) lines). Strategy logic is in engine.py.
