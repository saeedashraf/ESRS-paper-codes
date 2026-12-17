"""
credibility_controls.py -- Table S7: ESRS-minus-TNFD credibility premia with controls.

Same sample as Panel A of Table 5 (rep 1, FY2023-FY2024, non-empty input).
OLS of each dimension on an ESRS indicator plus (a) country, sector and year
fixed effects, and (b) the same plus log input length (characters passed to the model);
CR1 standard errors clustered by company, t with G-1 df.
Firm size is not controlled: the constituent file has no market capitalisation.

Usage: python3 credibility_controls.py [out_dir] -> out/credibility_controls.json
"""
import csv, json, math, os, sys, io, contextlib
from collections import Counter
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_overrides import lookup, COUNTRY, SECTOR9
with contextlib.redirect_stdout(io.StringIO()):
    from analyze_credibility import t_crit, p_t, clustered_diff

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
rows = [r for r in csv.DictReader(open(os.path.join(OUT, 'credibility_scores.csv')))
        if r['rep'] == '1' and int(r['n_chars']) > 0 and r['year'] in ('2023', '2024')]
for r in rows:
    for d in ['com', 'spe', 'enf']:
        r[d] = int(r[d]) / 100
    r['cmp'] = (r['com'] + r['spe'] + r['enf']) / 3
    cc, sec = lookup(r['company_id'])
    r['ctry'], r['sec'] = COUNTRY[cc], SECTOR9[sec]
cnt = Counter(r['ctry'] for r in rows)
for r in rows:
    if cnt[r['ctry']] < 10:
        r['ctry'] = 'Other'

def design(rs, length=True):
    cats = {k: sorted({r[k] for r in rs})[1:] for k in ['ctry', 'sec', 'year']}   # drop first level
    names = ['const', 'esrs'] + (['log_chars'] if length else []) + [f'{k}={v}' for k in cats for v in cats[k]]
    X = [[1.0, 1.0 if r['framework'] == 'ESRS' else 0.0] + ([math.log(int(r['n_chars']))] if length else []) +
         [1.0 if r[k] == v else 0.0 for k in cats for v in cats[k]] for r in rs]
    return np.array(X), names

def ols_cr1(rs, dim, length=True):
    X, names = design(rs, length); y = np.array([r[dim] for r in rs])
    XtXi = np.linalg.pinv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    ids = [r['company_id'] for r in rs]; G = len(set(ids)); n, k = X.shape
    meat = np.zeros((k, k))
    for c in set(ids):
        m = np.array([i == c for i in ids]); s = X[m].T @ e[m]; meat += np.outer(s, s)
    V = XtXi @ meat @ XtXi * G / (G - 1) * (n - 1) / (n - k)
    se = math.sqrt(V[1, 1]); tc = t_crit(G - 1)
    return dict(diff=b[1], se=se, ci=[b[1] - tc * se, b[1] + tc * se], p=p_t(b[1] / se, G - 1),
                clusters=G, n=n, k=k, log_chars_coef=(b[2] if length else None))

R = dict(N=dict(Counter(r['framework'] for r in rows)), countries=sorted({r['ctry'] for r in rows}))
for d in ['com', 'spe', 'enf', 'cmp']:
    R[d] = dict(no_controls=clustered_diff(rows, d), fe=ols_cr1(rows, d, False), controls=ols_cr1(rows, d))
json.dump(R, open(os.path.join(OUT, 'credibility_controls.json'), 'w'), indent=1, default=float)
for d in ['com', 'spe', 'enf', 'cmp']:
    a, b, f = R[d]['no_controls'], R[d]['controls'], R[d]['fe']
    print(f"{d}: FE only {f['diff']:+.3f} [{f['ci'][0]:.3f},{f['ci'][1]:.3f}] p={f['p']:.2g}")
    print(f"{d}: none {a['diff']:+.3f} [{a['ci'][0]:.3f},{a['ci'][1]:.3f}]  controls {b['diff']:+.3f} "
          f"[{b['ci'][0]:.3f},{b['ci'][1]:.3f}] p={b['p']:.2g} G={b['clusters']} n={b['n']} k={b['k']} lc={b['log_chars_coef']:+.3f}")
print(R['N'], len(R['countries']))
