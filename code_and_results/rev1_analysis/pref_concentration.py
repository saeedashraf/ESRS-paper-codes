"""
pref_concentration.py -- evidence concentration across datapoints, used for the
preferential-retention scenario (supplementary S2.6).

For every FY2023 ESRS E1 evidence file with guideline matches, each retrieved
passage is assigned to its rank-1 matched E1 datapoint. For a retained fraction q
of a company's evidenced datapoints (the best-covered ones first; ceil(q * n)
datapoints), the retained evidence share is the share of the company's matched
passages that falls on them. The script reports the mean share across reports
for each q, and writes out/pref_concentration.json.

Usage: python3 pref_concentration.py <path-to-Stoxx-600-Comparison-tool-main> [out_dir]
"""
import glob, json, math, os, statistics as st, sys
import xml.etree.ElementTree as ET
from collections import Counter

BASE = os.path.abspath(sys.argv[1])
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
Q = {'adopted act (Jul 2026)': {'E1': 84 / 187, 'E2': 17 / 44, 'E3': 8 / 27, 'E4': 9 / 54, 'E5': 15 / 42},
     'EFRAG advice (Dec 2025)': {'E1': 85 / 187, 'E2': 16 / 44, 'E3': 8 / 27, 'E4': 12 / 54, 'E5': 15 / 42},
     'submitted schedule': {'E1': 0.43, 'E2': 0.44, 'E3': 0.44, 'E4': 0.22, 'E5': 0.43}}

reports = []
for f in sorted(glob.glob(os.path.join(BASE, 'ESRS', 'xml_output_23', '*_2023_esrs_evidence_E1.xml'))):
    try:
        root = ET.parse(f).getroot()
    except ET.ParseError:
        continue
    c = Counter()
    for m in root.findall('.//guideline_matches/match'):
        g = m.find('ranked_guidelines/guideline')
        if g is not None and g.findtext('label'):
            c[g.findtext('label').strip()] += 1
    if c:
        reports.append(sorted(c.values(), reverse=True))


def share(q):
    out = []
    for v in reports:
        k = max(1, math.ceil(q * len(v)))
        out.append(sum(v[:k]) / sum(v))
    return st.mean(out)


R = dict(n_reports=len(reports), median_evidenced_datapoints=st.median(len(v) for v in reports),
         check={f'{q:.2f}': share(q) for q in (0.22, 0.43, 0.44)},
         schedules={name: {s: dict(retention=q, pref_share=share(q)) for s, q in sched.items()}
                    for name, sched in Q.items()})
print(json.dumps(R, indent=1))
json.dump(R, open(os.path.join(OUT, 'pref_concentration.json'), 'w'), indent=1)
