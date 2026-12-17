"""
sentiment_by_year.py -- C2N/N2C distribution of the double-materiality passages
classified by score_llm.py --task sentiment (out/sentiment_labels.csv), for one
fiscal year, and (when two years are on file) a paired comparison.

Usage:
  python3 sentiment_by_year.py [out_dir] [year]       -> out/sentiment_fy<year>.json
  python3 sentiment_by_year.py [out_dir] paired       -> out/sentiment_paired.json

Groups by dataset membership in that year: Dual = also a TNFD reporter that
year; ESRS-only = not. By jurisdiction: EU/EEA (mandate from FY2024,
pre-mandate in FY2023) and outside CSRD scope. Passage- and company-weighted
shares; C2N-positive : C2N-negative ratio with a company-clustered bootstrap
95% CI (2,000 draws). For year 2024 the output is identical to
sentiment_fy2024.py, which it supersedes.

The paired comparison uses the companies classified in both FY2023 and FY2024
with the same prompt and model, and bootstraps companies for the change in
the ratio and in the C2N-positive and C2N-negative shares.
"""
import csv, json, os, random, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_overrides import lookup, jurisdiction

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
ARG = sys.argv[2] if len(sys.argv) > 2 else '2024'
CATS = ['C2N-positive', 'C2N-negative', 'N2C-risk', 'N2C-opportunity', 'neutral/procedural']
ALL = [r for r in csv.DictReader(open(os.path.join(OUT, 'sentiment_labels.csv'), encoding='utf-8')) if r['label'] in CATS]
TNFD = defaultdict(set)
for r in csv.DictReader(open(os.path.join(OUT, 'tnfd_all.csv'), encoding='utf-8')):
    TNFD[r['year']].add(r['company_id'])


def counts(year):
    byc = defaultdict(Counter)
    for r in ALL:
        if r['year'] == year:
            byc[r['company_id']][r['label']] += 1
    return byc


def ratio(byc, cs):
    p = sum(byc[c]['C2N-positive'] for c in cs); n = sum(byc[c]['C2N-negative'] for c in cs)
    return p / n if n else float('nan')


def one_year(year):
    byc = counts(year)
    if not byc:
        sys.exit(f'no labels for {year} in sentiment_labels.csv')
    eu = 'Mandate (EU/EEA)' if year >= '2024' else 'EU/EEA (pre-mandate)'
    groups = {'All': list(byc),
              'Dual': [c for c in byc if c in TNFD[year]], 'ESRS-only': [c for c in byc if c not in TNFD[year]],
              eu: [c for c in byc if jurisdiction(lookup(c)[0]) in ('EU', 'EEA')],
              'Outside scope': [c for c in byc if jurisdiction(lookup(c)[0]) not in ('EU', 'EEA')]}
    random.seed(20261029)
    R = {}
    for g, cs in groups.items():
        tot = Counter()
        for c in cs: tot.update(byc[c])
        N = sum(tot.values())
        pw = {k: tot[k] / N for k in CATS}
        cw = {k: sum(byc[c][k] / sum(byc[c].values()) for c in cs) / len(cs) for k in CATS}
        boots = sorted(ratio(byc, [random.choice(cs) for _ in cs]) for _ in range(2000))
        R[g] = dict(companies=len(cs), passages=N, passage_weighted=pw, company_weighted=cw,
                    pos_neg_ratio=ratio(byc, cs), ratio_ci=[boots[49], boots[1949]],
                    pos_neg_ratio_excl_neutral_share=None)
        print(f"{g:22s} c={len(cs):3d} p={N:6d} " + ' '.join(f"{k[:7]}={100*pw[k]:.1f}" for k in CATS) +
              f"  ratio={R[g]['pos_neg_ratio']:.1f} [{boots[49]:.1f}, {boots[1949]:.1f}]")
    json.dump(R, open(os.path.join(OUT, f'sentiment_fy{year}.json'), 'w'), indent=1)


def paired():
    a, b = counts('2023'), counts('2024')
    cs = sorted(set(a) & set(b))
    random.seed(20261030)

    def stats(sample):
        out = {}
        for y, byc in (('2023', a), ('2024', b)):
            tot = Counter()
            for c in sample: tot.update(byc[c])
            N = sum(tot.values())
            out[y] = dict(ratio=tot['C2N-positive'] / tot['C2N-negative'] if tot['C2N-negative'] else float('nan'),
                          pos=tot['C2N-positive'] / N, neg=tot['C2N-negative'] / N, passages=N)
        return out
    point = stats(cs)
    d = lambda s, k: s['2024'][k] - s['2023'][k]
    boots = [stats([random.choice(cs) for _ in cs]) for _ in range(2000)]
    R = dict(companies=len(cs), fy2023=point['2023'], fy2024=point['2024'])
    for k in ('ratio', 'pos', 'neg'):
        v = sorted(d(s, k) for s in boots)
        R[f'change_{k}'] = dict(point=d(point, k), ci=[v[49], v[1949]])
    # by jurisdiction: EU/EEA (obligation applies from FY2024) vs outside CSRD scope,
    # and the difference in the change of the ratio (difference-in-differences)
    eu = [c for c in cs if jurisdiction(lookup(c)[0]) in ('EU', 'EEA')]
    ou = [c for c in cs if c not in eu]
    for name, g in (('eu_eea', eu), ('outside_scope', ou)):
        pt = stats(g)
        v = sorted(d(stats([random.choice(g) for _ in g]), 'ratio') for _ in range(2000))
        R[name] = dict(companies=len(g), ratio_2023=pt['2023']['ratio'], ratio_2024=pt['2024']['ratio'],
                       change_ratio=dict(point=d(pt, 'ratio'), ci=[v[49], v[1949]]))
    v = sorted(d(stats([random.choice(eu) for _ in eu]), 'ratio') - d(stats([random.choice(ou) for _ in ou]), 'ratio')
               for _ in range(2000))
    R['did_ratio'] = dict(point=R['eu_eea']['change_ratio']['point'] - R['outside_scope']['change_ratio']['point'],
                          ci=[v[49], v[1949]])
    print(json.dumps(R, indent=1))
    json.dump(R, open(os.path.join(OUT, 'sentiment_paired.json'), 'w'), indent=1)


if ARG == 'paired':
    paired()
else:
    one_year(ARG)
