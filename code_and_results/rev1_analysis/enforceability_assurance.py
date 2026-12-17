"""
enforceability_assurance.py -- what places company-years in the enforceability
rubric's 61-80 band ("third-party audit or assurance of nature metrics").

For the Panel A sample of Table 5 (rep 1, FY2023-FY2024, non-empty input) it
reports, per framework, the share of company-years in each enforceability band
and, within the 61-80 band, the share whose enforceability justification cites
third-party assurance or audit (a mention not negated by "no", "lack",
"without" or "absence of" within 40 characters before it).

Usage: python3 enforceability_assurance.py [out_dir] -> out/enforceability_assurance.json
"""
import csv, json, os, re, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
rows = [r for r in csv.DictReader(open(os.path.join(OUT, 'credibility_scores.csv')))
        if r['rep'] == '1' and int(r['n_chars']) > 0 and r['year'] in ('2023', '2024')]
BANDS = [(0, 20), (21, 40), (41, 60), (61, 80), (81, 100)]
CITE = re.compile(r'third[- ]party|assurance|audit', re.I)
NEG = re.compile(r'(lack|no|without|absence of)[^.]{0,40}(third[- ]party|assurance|audit)', re.I)
R = {}
for fw in ['TNFD', 'ESRS']:
    sub = [r for r in rows if r['framework'] == fw]
    band = {f'{a}-{b}': sum(a <= int(r['enf']) <= b for r in sub) / len(sub) for a, b in BANDS}
    hi = [r for r in sub if 61 <= int(r['enf']) <= 80]
    cites = sum(bool(CITE.search(r['enf_just'])) and not NEG.search(r['enf_just']) for r in hi)
    R[fw] = dict(n=len(sub), band_share=band, n_61_80=len(hi),
                 share_61_80_citing_assurance=cites / len(hi) if hi else None)
    print(fw, len(sub), {k: round(100 * v, 1) for k, v in band.items()}, len(hi),
          round(100 * R[fw]['share_61_80_citing_assurance'], 1) if hi else None)
json.dump(R, open(os.path.join(OUT, 'enforceability_assurance.json'), 'w'), indent=1)
