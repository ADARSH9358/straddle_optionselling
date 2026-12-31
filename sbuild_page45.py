import sys
OUT = sys.argv[1]
t = open('stemplate45.html', encoding='utf-8').read()
css = open('css.txt', encoding='utf-8').read()
cj = open('../chartjs/chart.umd.min.js', encoding='utf-8').read()
data = open('sdata45.js', encoding='utf-8').read()
ver = open('verdict45.js', encoding='utf-8').read()
assert '</script' not in cj.lower() and '</script' not in data.lower() and '</script' not in ver.lower()
for ph in ('/*CSS*/', '/*CHARTJS*/', '/*DATA*/'):
    assert t.count(ph) == 1, ph
t = t.replace('/*CSS*/', css)
t = t.replace('/*CHARTJS*/', '/*! Chart.js v4.4.1 | (c) Chart.js Contributors | MIT License */\n' + cj)
t = t.replace('/*DATA*/', data + '\n' + ver)
open(OUT, 'w', encoding='utf-8', newline='').write(t)
print(round(len(t) / 1e6, 2), 'MB', OUT)
