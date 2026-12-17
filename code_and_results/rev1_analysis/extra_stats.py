"""
extra_stats.py -- panel statistics quoted in the paper that the other scripts
do not write: Table 1 (new reporters, dual), index coverage, per-standard means
(Table 4), composite cases (S2.1), TNFD pillar / LEAP / question means,
within-country dispersion, the E1-E2 gap, and the evidence weights of the
projection. Reads <dir>/esrs_all.csv and <dir>/tnfd_all.csv.

Usage: python3 extra_stats.py [out_dir]  ->  <out_dir>/extra_stats.json
"""
import csv, json, os, statistics as st, sys
from collections import defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_overrides import lookup, COUNTRY, SECTOR9
from schedule import RET

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
YEARS = ['2023', '2024', '2025']; STDS = ['E1', 'E2', 'E3', 'E4', 'E5']
E = list(csv.DictReader(open(os.path.join(OUT, 'esrs_all.csv'), encoding='utf-8')))
T = list(csv.DictReader(open(os.path.join(OUT, 'tnfd_all.csv'), encoding='utf-8')))
for r in E:
    for s in STDS: r[s] = int(r[s])
    r['comp'] = float(r['esrs_e1e2']); r['has_dm'] = int(r['has_dm']); r['dm'] = int(r['dm'])
for r in T:
    r['avg'] = float(r['avg'])
    for i in range(1, 15):
        r[f'q{i}'] = float(r[f'q{i}']) if r[f'q{i}'] not in ('', 'None') else None
for r in E + T:
    cc, sec = lookup(r['company_id']); r['ctry'], r['sec'] = COUNTRY[cc], SECTOR9[sec]
cap = lambda e: min(e / 100, 1)
mean = lambda v: sum(v) / len(v) if v else None
Ey = {y: {r['company_id']: r for r in E if r['year'] == y} for y in YEARS}
Ty = {y: {r['company_id']: r for r in T if r['year'] == y} for y in YEARS}
R = {}

# ---- Table 1, index coverage, drop-outs
R['table1'] = {}
seen_t, seen_e = set(), set()
for y in YEARS:
    t, e = set(Ty[y]), set(Ey[y])
    R['table1'][y] = dict(N_tnfd=len(t), new_tnfd=len(t - seen_t), N_esrs=len(e), new_esrs=len(e - seen_e),
                          dual=len(t & e), union=len(t | e), tnfd_only=len(t - e), esrs_only=len(e - t),
                          tnfd_avg=mean([r['avg'] for r in Ty[y].values()]), e1e2=mean([r['comp'] for r in Ey[y].values()]))
    seen_t |= t; seen_e |= e
R['companies_panel'] = len(seen_t | seen_e)
R['tnfd_dropouts_23_24'] = len(set(Ty['2023']) - set(Ty['2024']))
R['tnfd_new_24'] = len(set(Ty['2024']) - set(Ty['2023']))
R['paired_sets'] = dict(tnfd=len(set(Ty['2023']) & set(Ty['2024'])), esrs=len(set(Ey['2023']) & set(Ey['2024'])),
                        both=len(set(Ty['2023']) & set(Ty['2024']) & set(Ey['2023']) & set(Ey['2024'])))
R['fy2025_share_of_fy2024'] = dict(tnfd=len(Ty['2025']) / len(Ty['2024']), esrs=len(Ey['2025']) / len(Ey['2024']))

# ---- Table 4 and S2.1: per-standard statistics
R['standards'] = {}
for y in YEARS:
    rows = list(Ey[y].values()); d = {}
    for s in STDS:
        nz = [cap(r[s]) for r in rows if r[s] > 0]
        d[s] = dict(n_nonzero=len(nz), mean_all=mean([cap(r[s]) for r in rows]), mean_cond=mean(nz))
    d['single_standard'] = sum((r['E1'] > 0) != (r['E2'] > 0) for r in rows)
    d['zero_e1e2'] = sum(r['E1'] == 0 and r['E2'] == 0 for r in rows)
    both = [r for r in rows if r['E1'] > 0 and r['E2'] > 0]
    d['both'] = dict(n=len(both), e2_lags=sum(cap(r['E2']) < cap(r['E1']) for r in both),
                     e2_leads=sum(cap(r['E2']) > cap(r['E1']) for r in both),
                     ties=sum(cap(r['E2']) == cap(r['E1']) for r in both))
    g = defaultdict(list)
    for r in both: g[r['ctry']].append(cap(r['E1']) - cap(r['E2']))
    d['e1_minus_e2_by_country'] = {c: dict(n=len(v), gap=mean(v)) for c, v in sorted(g.items())}
    d['has_dm'] = sum(r['has_dm'] for r in rows); d['dm_with_passages'] = sum(r['dm'] > 0 for r in rows)
    R['standards'][y] = d

# ---- projection: evidence weights (FY2023, reporters with at least one evidenced standard)
ev = [r for r in Ey['2023'].values() if any(r[s] > 0 for s in STDS)]
tot = {s: sum(r[s] for r in ev) for s in STDS}; allsum = sum(tot.values())     # raw passage counts
R['projection_weights'] = dict(N=len(ev), share={s: tot[s] / allsum for s in STDS},
                               weighted_cut=sum(tot[s] / allsum * (1 - RET[s]) for s in STDS))

# ---- TNFD pillars, LEAP phases, questions
def qavg(r, qs):
    v = [r[f'q{i}'] for i in qs if r[f'q{i}'] is not None]
    return sum(v) / len(v) if v else None
PILLARS = dict(Governance=[1, 2, 3], Strategy=[4, 5, 6], RIM=[7, 8, 9, 10, 11], MT=[12, 13, 14])
LEAP = dict(Locate=[7], Evaluate=[8, 9], Assess=[4, 10, 11], Prepare=[5, 6, 12, 13, 14])
R['pillars'] = {}; R['leap'] = {}; R['questions'] = {}
for y in YEARS:
    rows = list(Ty[y].values())
    R['pillars'][y] = {}
    for k, qs in list(PILLARS.items()) + [('Locate', [7])]:
        v = [x for x in (qavg(r, qs) for r in rows) if x is not None]
        R['pillars'][y][k] = dict(mean=mean(v), sd=st.stdev(v), n=len(v))
    R['leap'][y] = {}
    for k, qs in LEAP.items():
        v = [x for x in (qavg(r, qs) for r in rows) if x is not None]
        R['leap'][y][k] = dict(mean=mean(v), sd=st.stdev(v), n=len(v))
    R['questions'][y] = {f'q{i}': mean([r[f'q{i}'] for r in rows if r[f'q{i}'] is not None]) for i in range(1, 15)}
R['pillars_q7_under_strategy_fy2024'] = dict(
    Strategy=mean([x for x in (qavg(r, [4, 5, 6, 7]) for r in Ty['2024'].values()) if x is not None]),
    RIM=mean([x for x in (qavg(r, [8, 9, 10, 11]) for r in Ty['2024'].values()) if x is not None]))

# ---- within-country dispersion of the FY2024 TNFD score (countries with the most reporters)
g = defaultdict(list)
for r in Ty['2024'].values(): g[r['ctry']].append(r['avg'])
R['tnfd24_country_sd'] = {c: dict(n=len(v), sd=st.stdev(v)) for c, v in sorted(g.items(), key=lambda kv: -len(kv[1])) if len(v) >= 2}
R['top8_tnfd24'] = [c for c, v in sorted(g.items(), key=lambda kv: -len(kv[1]))[:8]]
g = defaultdict(int)
for r in Ey['2024'].values(): g[r['ctry']] += 1
R['top8_esrs24'] = [c for c, n in sorted(g.items(), key=lambda kv: -kv[1])[:8]]

# ---- 'Other' sector among FY2024 TNFD reporters, largest sectors
g = defaultdict(int)
for r in Ty['2024'].values(): g[r['sec']] += 1
R['tnfd24_sector_n'] = dict(g)

json.dump(R, open(os.path.join(OUT, 'extra_stats.json'), 'w'), indent=1)
print('wrote', os.path.join(OUT, 'extra_stats.json'))
