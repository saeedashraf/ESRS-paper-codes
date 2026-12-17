"""
sentiment_fy2024.py -- C2N/N2C distribution of the FY2024 double-materiality
passages (score_llm.py --task sentiment --years 2024), for section 4.3.

Groups by FY2024 dataset membership: Dual = also a FY2024 TNFD reporter;
ESRS-only = not. Also by CSRD scope (mandate = EU/EEA headquarters).
Reports passage-weighted and company-weighted shares and the
C2N-positive : C2N-negative ratio with a company-clustered bootstrap 95% CI.

Usage: python3 sentiment_fy2024.py [out_dir] -> out/sentiment_fy2024.json
"""
import csv, json, os, random, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_overrides import lookup, jurisdiction

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
CATS = ['C2N-positive', 'C2N-negative', 'N2C-risk', 'N2C-opportunity', 'neutral/procedural']
lab = [r for r in csv.DictReader(open(os.path.join(OUT, 'sentiment_labels.csv'))) if r['year'] == '2024' and r['label'] in CATS]
tnfd24 = {r['company_id'] for r in csv.DictReader(open(os.path.join(OUT, 'tnfd_all.csv'))) if r['year'] == '2024'}
byc = defaultdict(Counter)
for r in lab:
    byc[r['company_id']][r['label']] += 1
groups = {'All': list(byc),
          'Dual': [c for c in byc if c in tnfd24], 'ESRS-only': [c for c in byc if c not in tnfd24],
          'Mandate (EU/EEA)': [c for c in byc if jurisdiction(lookup(c)[0]) in ('EU', 'EEA')],
          'Outside scope': [c for c in byc if jurisdiction(lookup(c)[0]) not in ('EU', 'EEA')]}
random.seed(20261029)


def ratio(cs):
    p = sum(byc[c]['C2N-positive'] for c in cs); n = sum(byc[c]['C2N-negative'] for c in cs)
    return p / n if n else float('nan')


R = {}
for g, cs in groups.items():
    tot = Counter(); 
    for c in cs: tot.update(byc[c])
    N = sum(tot.values())
    pw = {k: tot[k] / N for k in CATS}
    cw = {k: sum(byc[c][k] / sum(byc[c].values()) for c in cs) / len(cs) for k in CATS}
    boots = sorted(ratio([random.choice(cs) for _ in cs]) for _ in range(2000))
    R[g] = dict(companies=len(cs), passages=N, passage_weighted=pw, company_weighted=cw,
                pos_neg_ratio=ratio(cs), ratio_ci=[boots[49], boots[1949]],
                pos_neg_ratio_excl_neutral_share=None)
    print(f"{g:18s} c={len(cs):3d} p={N:6d} " + ' '.join(f"{k[:7]}={100*pw[k]:.1f}" for k in CATS) +
          f"  ratio={R[g]['pos_neg_ratio']:.1f} [{boots[49]:.1f}, {boots[1949]:.1f}]")
json.dump(R, open(os.path.join(OUT, 'sentiment_fy2024.json'), 'w'), indent=1)
