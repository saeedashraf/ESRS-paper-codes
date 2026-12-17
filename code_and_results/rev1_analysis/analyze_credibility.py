"""
analyze_credibility.py -- builds Table 5 and related statistics from the
revision-1 GPT-4o credibility scores (out/credibility_scores.csv, written by
score_llm.py).

Usage:  python3 analyze_credibility.py [out_dir]

Conventions
  * scores are rescaled from 0-100 to [0,1];
  * replicate 1 is used for every company-year (replicates 2-3 exist only for
    the fixed 10% reliability subsample and are used only for reliability);
  * Panel A (pooled): all scored company-years of both arms, FY2023-FY2024;
    difference ESRS - TNFD from OLS on an ESRS indicator with standard errors
    clustered by company (CR1, t with G-1 df);
  * Panel B (within-company): companies scored in both arms in the same year;
    paired t-test on ESRS - TNFD; main specification FY2024 (mandate year),
    FY2023 (pre-mandate) as sensitivity;
  * mandate / pre-mandate: Panel A restricted to FY2024 / FY2023.
Writes out/credibility_results.json and out/credibility_results.txt.
"""
import csv, json, math, os, sys, statistics as st
from collections import defaultdict

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
DIMS = ['com', 'spe', 'enf']
rows = list(csv.DictReader(open(os.path.join(OUT, 'credibility_scores.csv'), encoding='utf-8')))
# Company-years whose export contained no passages (empty double-materiality
# files) were sent with no material and score 0 by construction; they are
# failed retrievals, not disclosures, and are excluded.
EMPTY = {(r['framework'], r['year']) for r in rows if int(r['n_chars']) == 0}
n_empty = {f'{fw} FY{y}': sum(1 for r in rows if r['rep'] == '1' and int(r['n_chars']) == 0
                              and (r['framework'], r['year']) == (fw, y)) for fw, y in sorted(EMPTY)}
rows = [r for r in rows if int(r['n_chars']) > 0]
for r in rows:
    for d in DIMS:
        r[d] = int(r[d]) / 100
    r['cmp'] = sum(r[d] for d in DIMS) / 3
DIMS4 = DIMS + ['cmp']
main = [r for r in rows if r['rep'] == '1']


# ---------------------------------------------------------------- distributions
def betainc(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    lb = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(math.log(x) * a + math.log(1 - x) * b + lb)
    if x < (a + 1) / (a + b + 2):
        return front * _cf(a, b, x) / a
    return 1 - front * _cf(b, a, 1 - x) / b


def _cf(a, b, x):
    f, c, d = 1.0, 1.0, 0.0
    for i in range(300):
        m = i // 2
        num = 1.0 if i == 0 else (m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m)) if i % 2 == 0
                                  else -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1)))
        d = 1 + num * d; d = 1 / d if abs(d) > 1e-30 else 1e30
        c = 1 + num / c if abs(c) > 1e-30 else 1e30
        f *= c * d
        if abs(1 - c * d) < 1e-13: break
    return f - 1


def p_t(t, df):
    return betainc(df / 2, 0.5, df / (df + t * t))


def t_crit(df):
    lo, hi = 1.0, 20.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if p_t(mid, df) > 0.05: lo = mid
        else: hi = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------- estimators
def clustered_diff(sub, dim):
    """OLS y = a + b*ESRS, CR1 cluster-robust SE by company."""
    y = [r[dim] for r in sub]; x = [1.0 if r['framework'] == 'ESRS' else 0.0 for r in sub]
    n = len(y); xb = sum(x) / n; yb = sum(y) / n
    sxx = sum((xi - xb) ** 2 for xi in x)
    b = sum((xi - xb) * (yi - yb) for xi, yi in zip(x, y)) / sxx
    a = yb - b * xb
    e = [yi - a - b * xi for xi, yi in zip(x, y)]
    # sandwich for the slope: (X'X)^-1 X' Omega X (X'X)^-1 with clusters
    XtX = [[n, sum(x)], [sum(x), sum(xi * xi for xi in x)]]
    det = XtX[0][0] * XtX[1][1] - XtX[0][1] ** 2
    inv = [[XtX[1][1] / det, -XtX[0][1] / det], [-XtX[1][0] / det, XtX[0][0] / det]]
    g = defaultdict(lambda: [0.0, 0.0])
    for r, xi, ei in zip(sub, x, e):
        g[r['company_id']][0] += ei; g[r['company_id']][1] += xi * ei
    G = len(g)
    meat = [[0.0, 0.0], [0.0, 0.0]]
    for s0, s1 in g.values():
        meat[0][0] += s0 * s0; meat[0][1] += s0 * s1; meat[1][0] += s1 * s0; meat[1][1] += s1 * s1
    k = 2
    adj = G / (G - 1) * (n - 1) / (n - k)
    # V = inv * meat * inv ; we need V[1][1]
    m = [[sum(inv[i][l] * meat[l][j] for l in range(2)) for j in range(2)] for i in range(2)]
    V11 = sum(m[1][l] * inv[l][1] for l in range(2)) * adj
    se = math.sqrt(V11); tc = t_crit(G - 1)
    return dict(diff=b, se=se, ci=[b - tc * se, b + tc * se], p=p_t(b / se, G - 1), clusters=G)


def paired(pairs, dim):
    d = [e[dim] - t[dim] for t, e in pairs]
    m, s = st.mean(d), st.stdev(d); se = s / math.sqrt(len(d)); tc = t_crit(len(d) - 1)
    return dict(n=len(d), tnfd_mean=st.mean(t[dim] for t, _ in pairs), tnfd_sd=st.stdev(t[dim] for t, _ in pairs),
                esrs_mean=st.mean(e[dim] for _, e in pairs), esrs_sd=st.stdev(e[dim] for _, e in pairs),
                diff=m, sd_diff=s, ci=[m - tc * se, m + tc * se], p=p_t(m / se, len(d) - 1))


def arm_stats(sub, fw, dim):
    v = [r[dim] for r in sub if r['framework'] == fw]
    return dict(n=len(v), mean=st.mean(v), sd=st.stdev(v))


def panel_a(sub):
    out = {}
    for dim in DIMS4:
        out[dim] = dict(TNFD=arm_stats(sub, 'TNFD', dim), ESRS=arm_stats(sub, 'ESRS', dim), **clustered_diff(sub, dim))
    out['N_TNFD'] = sum(r['framework'] == 'TNFD' for r in sub)
    out['N_ESRS'] = sum(r['framework'] == 'ESRS' for r in sub)
    out['companies_both_arms'] = len({r['company_id'] for r in sub if r['framework'] == 'TNFD'} &
                                     {r['company_id'] for r in sub if r['framework'] == 'ESRS'})
    out['companies'] = len({r['company_id'] for r in sub})
    return out


def panel_b(year):
    idx = {(r['framework'], r['company_id']): r for r in main if r['year'] == year}
    pairs = [(idx[('TNFD', c)], idx[('ESRS', c)]) for (fw, c) in idx if fw == 'TNFD' and ('ESRS', c) in idx]
    return {dim: paired(pairs, dim) for dim in DIMS4}


R = dict(
    note='scores on [0,1]; replicate 1; FY2023-FY2024; empty exports excluded',
    excluded_empty=n_empty,
    panelA_pooled=panel_a(main),
    panelA_mandate_FY2024=panel_a([r for r in main if r['year'] == '2024']),
    panelA_premandate_FY2023=panel_a([r for r in main if r['year'] == '2023']),
    panelB_FY2024=panel_b('2024'),
    panelB_FY2023=panel_b('2023'),
)

# ---------------------------------------------------------------- rubric bands (pooled Panel A sample)
bands = [(0, 20), (21, 40), (41, 60), (61, 80), (81, 100)]
R['bands'] = {}
for dim in DIMS:
    R['bands'][dim] = {}
    for fw in ['TNFD', 'ESRS']:
        v = [round(r[dim] * 100) for r in main if r['framework'] == fw]
        R['bands'][dim][fw] = {f'{lo}-{hi}': sum(lo <= x <= hi for x in v) / len(v) for lo, hi in bands}
R['spe_share_61_100'] = {fw: sum(round(r['spe'] * 100) >= 61 for r in main if r['framework'] == fw) /
                         sum(r['framework'] == fw for r in main) for fw in ['TNFD', 'ESRS']}

# ---------------------------------------------------------------- repeat-scoring reliability (10% subsample)
reps = defaultdict(dict)
for r in rows:
    reps[(r['framework'], r['company_id'], r['year'])][r['rep']] = r
trip = [v for v in reps.values() if {'1', '2', '3'} <= set(v)]
rel = {'n_company_years': len(trip)}
for dim in DIMS:
    sds = [st.stdev([v[k][dim] for k in '123']) for v in trip]
    ranges = [max(v[k][dim] for k in '123') - min(v[k][dim] for k in '123') for v in trip]
    # ICC(2,1)-style consistency across the three replicates (one-way random, ICC(1,1))
    grand = st.mean(v[k][dim] for v in trip for k in '123')
    msb = 3 * sum((st.mean(v[k][dim] for k in '123') - grand) ** 2 for v in trip) / (len(trip) - 1)
    msw = sum((v[k][dim] - st.mean(v[j][dim] for j in '123')) ** 2 for v in trip for k in '123') / (len(trip) * 2)
    rel[dim] = dict(mean_sd=st.mean(sds), median_sd=st.median(sds), share_sd_gt_015=sum(s > 0.15 for s in sds) / len(sds),
                    share_identical=sum(r == 0 for r in ranges) / len(ranges), mean_abs_range=st.mean(ranges),
                    icc1=(msb - msw) / (msb + 2 * msw) if (msb + 2 * msw) else float('nan'))
R['reliability'] = rel

# ---------------------------------------------------------------- worked-example candidates (median-ish cases)
def pick(fw, dim, target):
    c = [r for r in main if r['framework'] == fw and r['year'] == '2024' and r[f'{dim}_just']]
    return min(c, key=lambda r: abs(r[dim] - target))


R['examples'] = {f'{fw}_{dim}': {k: pick(fw, dim, t)[k] for k in ['company_id', 'year', dim, f'{dim}_just']}
                 for fw, t in [('TNFD', 0.45), ('ESRS', 0.65)] for dim in DIMS}

with open(os.path.join(OUT, 'credibility_results.json'), 'w') as f:
    json.dump(R, f, indent=1)


def fmt(o, ind=0):
    out = []
    for k, v in o.items():
        if isinstance(v, dict):
            out.append('  ' * ind + f'{k}:'); out += fmt(v, ind + 1)
        elif isinstance(v, float):
            out.append('  ' * ind + f'{k}: {v:.4f}')
        elif isinstance(v, list):
            out.append('  ' * ind + f'{k}: ' + ', '.join(f'{x:.4f}' if isinstance(x, float) else str(x) for x in v))
        else:
            out.append('  ' * ind + f'{k}: {v}')
    return out


txt = '\n'.join(fmt(R))
open(os.path.join(OUT, 'credibility_results.txt'), 'w').write(txt)
print(txt)
