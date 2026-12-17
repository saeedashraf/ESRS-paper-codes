"""
country_sector.py -- every country- and sector-level statistic in the paper,
from one classification (company_overrides.py) and one panel (out/*.csv).

Also: jurisdiction counts for Table 2, the mandate (EU/EEA) restriction of the
credibility comparison, and the robustness check excluding the company-years
listed in document_flags.py.

Usage:  python3 country_sector.py [out_dir]   -> out/country_sector.json
"""
import csv, json, math, os, sys, statistics as st
from collections import defaultdict, Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schedule import RET, PREF, RET_ADVICE      # noqa: E402  (Table 7 schedule)
from company_overrides import lookup, COUNTRY, SECTOR9, jurisdiction
from document_flags import flagged, FLAGS
import io, contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from analyze_credibility import clustered_diff, paired  # noqa: E402  (reuses estimators)

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
E = list(csv.DictReader(open(os.path.join(OUT, 'esrs_all.csv'))))
T = list(csv.DictReader(open(os.path.join(OUT, 'tnfd_all.csv'))))
for r in E + T:
    cc, sec = lookup(r['company_id'])
    r['cc'], r['ctry'], r['sec'], r['jur'] = cc, COUNTRY[cc], SECTOR9[sec], jurisdiction(cc)
for r in E:
    for k in ['E1', 'E2', 'E3', 'E4', 'E5']:
        r[k] = int(r[k])
    r['esrs_e1e2'] = float(r['esrs_e1e2'])
for r in T:
    r['avg'] = float(r['avg'])
    for i in range(1, 15):
        r[f'q{i}'] = float(r[f'q{i}']) if r[f'q{i}'] not in ('', 'None') else None
cap = lambda e: min(e / 100, 1)
mean = lambda v: sum(v) / len(v) if v else None
R = {}
SECTORS = ['Financials', 'Industrials', 'Energy', 'Materials', 'Healthcare', 'Consumer Goods',
           'Technology', 'Real Estate', 'Automotive', 'Other']

# ---------------------------------------------------------------- Table 2: jurisdiction by year
R['jurisdiction'] = {fw: {y: dict(Counter(r['jur'] for r in rows if r['year'] == y)) for y in ['2023', '2024', '2025']}
                     for fw, rows in [('ESRS', E), ('TNFD', T)]}

# ---------------------------------------------------------------- S13: FY2023 E4 by country and sector
e23 = [r for r in E if r['year'] == '2023']
def e4tab(key):
    g = defaultdict(list)
    for r in e23:
        g[r[key]].append(r)
    return {k: dict(N=len(v), n=sum(x['E4'] > 0 for x in v),
                    mean=mean([cap(x['E4']) for x in v if x['E4'] > 0])) for k, v in sorted(g.items())}
R['e4_country'] = e4tab('ctry')
R['e4_sector'] = e4tab('sec')
sec_ok = {k: v for k, v in R['e4_sector'].items() if v['n'] >= 3}
R['e4_sector_range'] = dict(
    sectors_n_ge_3=len(sec_ok),
    min=min((v['mean'], k) for k, v in sec_ok.items()), max=max((v['mean'], k) for k, v in sec_ok.items()),
    span=max(v['mean'] for v in sec_ok.values()) - min(v['mean'] for v in sec_ok.values()),
    prop=[min(v['mean'] for v in sec_ok.values()) * RET['E4'], max(v['mean'] for v in sec_ok.values()) * RET['E4']],
    pref_span=(max(v['mean'] for v in sec_ok.values()) - min(v['mean'] for v in sec_ok.values())) * PREF['E4'],
    prop_advice=[min(v['mean'] for v in sec_ok.values()) * RET_ADVICE['E4'],
                 max(v['mean'] for v in sec_ok.values()) * RET_ADVICE['E4']],
    max_n=max(v['n'] for v in R['e4_sector'].values()))
R['e4_sector_range']['prop_span'] = R['e4_sector_range']['prop'][1] - R['e4_sector_range']['prop'][0]

# ---------------------------------------------------------------- S14: sector table
t23 = [r for r in T if r['year'] == '2023']; t24 = [r for r in T if r['year'] == '2024']
t25 = [r for r in T if r['year'] == '2025']; e24 = [r for r in E if r['year'] == '2024']
sect = {}
for s in SECTORS:
    sect[s] = dict(n24=sum(r['sec'] == s for r in t24),
                   tnfd23=mean([r['avg'] for r in t23 if r['sec'] == s]),
                   tnfd24=mean([r['avg'] for r in t24 if r['sec'] == s]),
                   tnfd25=mean([r['avg'] for r in t25 if r['sec'] == s]),
                   e1e2_23=mean([r['esrs_e1e2'] for r in e23 if r['sec'] == s]),
                   e1e2_24=mean([r['esrs_e1e2'] for r in e24 if r['sec'] == s]),
                   n_esrs23=sum(r['sec'] == s for r in e23), n_esrs24=sum(r['sec'] == s for r in e24),
                   locate_pooled=mean([r['q7'] for r in T if r['sec'] == s and r['q7'] is not None]),
                   yoy=mean([b['avg'] - a['avg'] for a in t23 for b in t24
                             if a['company_id'] == b['company_id'] and a['sec'] == s]))
R['sector'] = sect
R['overall'] = dict(n24=len(t24), tnfd23=mean([r['avg'] for r in t23]), tnfd24=mean([r['avg'] for r in t24]),
                    e1e2_23=mean([r['esrs_e1e2'] for r in e23]), e1e2_24=mean([r['esrs_e1e2'] for r in e24]))
nine = {k: v for k, v in sect.items() if k != 'Other'}
R['sector_extremes'] = dict(
    tnfd24_min=min((v['tnfd24'], k) for k, v in nine.items()), tnfd24_max=max((v['tnfd24'], k) for k, v in nine.items()),
    locate_min=min((v['locate_pooled'], k) for k, v in nine.items()),
    largest_tnfd24=max((v['n24'], k) for k, v in nine.items()),
    declining=[k for k, v in nine.items() if v['tnfd24'] < v['tnfd23']],
    yoy_top=sorted(((v['yoy'], k) for k, v in nine.items() if v['yoy'] is not None), reverse=True)[:3],
    yoy_bottom=sorted((v['yoy'], k) for k, v in nine.items() if v['yoy'] is not None)[:2],
    e1e2_23_max=max((v['e1e2_23'], k) for k, v in nine.items()))
R['sector_extremes']['tnfd24_range'] = R['sector_extremes']['tnfd24_max'][0] - R['sector_extremes']['tnfd24_min'][0]

# ---------------------------------------------------------------- country statistics (S5.1)
ctry = {}
for c in sorted({r['ctry'] for r in E + T}):
    ctry[c] = dict(n_tnfd24=sum(r['ctry'] == c for r in t24), tnfd24=mean([r['avg'] for r in t24 if r['ctry'] == c]),
                   n_esrs23=sum(r['ctry'] == c for r in e23), n_esrs24=sum(r['ctry'] == c for r in e24),
                   e1e2_23=mean([r['esrs_e1e2'] for r in e23 if r['ctry'] == c]),
                   e1e2_24=mean([r['esrs_e1e2'] for r in e24 if r['ctry'] == c]))
R['country'] = ctry
R['tnfd24_global'] = mean([r['avg'] for r in t24])

# ---------------------------------------------------------------- mandate restriction of the credibility comparison
cred = [r for r in csv.DictReader(open(os.path.join(OUT, 'credibility_scores.csv')))
        if r['rep'] == '1' and int(r['n_chars']) > 0]
for r in cred:
    for d in ['com', 'spe', 'enf']:
        r[d] = int(r[d]) / 100
    r['cmp'] = (r['com'] + r['spe'] + r['enf']) / 3
    r['jur'] = jurisdiction(lookup(r['company_id'])[0])
inscope = lambda r: r['jur'] in ('EU', 'EEA')
mand = [r for r in cred if r['year'] == '2024' and (r['framework'] == 'TNFD' or inscope(r))]
R['mandate_EU_EEA_panelA'] = {d: clustered_diff(mand, d) for d in ['com', 'spe', 'enf', 'cmp']}
R['mandate_EU_EEA_panelA']['N'] = dict(TNFD=sum(r['framework'] == 'TNFD' for r in mand), ESRS=sum(r['framework'] == 'ESRS' for r in mand))
idx = {(r['framework'], r['company_id']): r for r in cred if r['year'] == '2024'}
pairs = [(idx[('TNFD', c)], idx[('ESRS', c)]) for (f, c) in idx if f == 'TNFD' and ('ESRS', c) in idx and inscope(idx[('ESRS', c)])]
R['mandate_EU_EEA_panelB'] = {d: paired(pairs, d) for d in ['com', 'spe', 'enf', 'cmp']}
pairs_out = [(idx[('TNFD', c)], idx[('ESRS', c)]) for (f, c) in idx if f == 'TNFD' and ('ESRS', c) in idx and not inscope(idx[('ESRS', c)])]
R['outside_scope_panelB'] = {d: paired(pairs_out, d) for d in ['com', 'spe', 'enf', 'cmp']}

# ---------------------------------------------------------------- robustness: excluding flagged documents
rob = {}
for y in ['2023', '2024', '2025']:
    a = [r for r in E if r['year'] == y]; b = [r for r in a if not flagged('ESRS', y, r['company_id'])]
    ta = [r for r in T if r['year'] == y]; tb = [r for r in ta if not flagged('TNFD', y, r['company_id'])]
    rob[y] = dict(n_esrs=[len(a), len(b)], e1e2=[mean([r['esrs_e1e2'] for r in a]), mean([r['esrs_e1e2'] for r in b])],
                  share=[mean([r['esrs_e1e2'] > 0 for r in a]), mean([r['esrs_e1e2'] > 0 for r in b])],
                  n_tnfd=[len(ta), len(tb)], tnfd=[mean([r['avg'] for r in ta]), mean([r['avg'] for r in tb])])
e4a = [cap(r['E4']) for r in e23 if r['E4'] > 0]
e4b = [cap(r['E4']) for r in e23 if r['E4'] > 0 and not flagged('ESRS', '2023', r['company_id'])]
rob['e4_cond'] = [mean(e4a), mean(e4b), len(e4a), len(e4b)]
pb = [(t, e) for t, e in [(idx[('TNFD', c)], idx[('ESRS', c)]) for (f, c) in idx if f == 'TNFD' and ('ESRS', c) in idx]
      if not flagged('TNFD', '2024', t['company_id']) and not flagged('ESRS', '2024', e['company_id'])]
rob['panelB_FY2024'] = {d: paired(pb, d) for d in ['com', 'spe', 'enf', 'cmp']}
d24 = {r['company_id'] for r in e24} & {r['company_id'] for r in t24}
def dual_contrast(excl):
    keep = lambda fw, r: not (excl and flagged(fw, '2024', r['company_id']))
    tt = [r for r in t24 if keep('TNFD', r)]; ee = [r for r in e24 if keep('ESRS', r)]
    dd = {r['company_id'] for r in tt} & {r['company_id'] for r in ee}
    x = [r['avg'] for r in tt if r['company_id'] not in dd]; z = [r['avg'] for r in tt if r['company_id'] in dd]
    return dict(tnfdonly_minus_dual=mean(x) - mean(z), tnfdonly_minus_dual_ci=welch_ci(x, z), n_tnfdonly=len(x), n_dual=len(z),
                dual_minus_esrsonly=mean([r['esrs_e1e2'] for r in ee if r['company_id'] in dd]) - mean([r['esrs_e1e2'] for r in ee if r['company_id'] not in dd]))


def welch_ci(x, z):
    # Welch t interval for mean(x) - mean(z)
    from statistics import variance
    from scipy.stats import t as tdist
    vx, vz = variance(x) / len(x), variance(z) / len(z)
    se = (vx + vz) ** 0.5
    df = (vx + vz) ** 2 / (vx ** 2 / (len(x) - 1) + vz ** 2 / (len(z) - 1))
    q = tdist.ppf(0.975, df)
    d = mean(x) - mean(z)
    return [d - q * se, d + q * se]
rob['dual'] = [dual_contrast(False), dual_contrast(True)]
rob['flag_counts'] = dict(Counter((f[0], f[3]) for f in FLAGS).items().__iter__()) if False else \
    {f'{fw}_{iss}': n for (fw, iss), n in Counter((f[0], f[3]) for f in FLAGS).items()}
rob['n_flags'] = len(FLAGS)
R['robustness'] = rob

json.dump(R, open(os.path.join(OUT, 'country_sector.json'), 'w'), indent=1, default=str)
print(json.dumps(R, indent=1, default=lambda o: round(o, 4) if isinstance(o, float) else str(o))[:100])
