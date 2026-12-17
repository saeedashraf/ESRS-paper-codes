"""
make_clean_inputs.py -- writes the cleaned panel used for every main result.

The 178 company-years listed in document_flags.py were processed from a
document that is not the index constituent's own report for that year. They are
removed here, per framework: a flagged TNFD company-year is dropped from the
TNFD data only, a flagged ESRS company-year from the ESRS data only (panel
table, credibility scores and sentiment labels). A company whose TNFD document
is flagged but whose ESRS document is not therefore counts as an ESRS-only
reporter in that year, and vice versa.

Usage:  python3 make_clean_inputs.py [full_dir] [clean_dir]
        defaults: out  ->  out_clean
Then run every analysis script with out_clean as its out_dir:
        python3 build_panel.py --from-csv out_clean out_clean
        python3 analyze_credibility.py out_clean      (and the other scripts)
The full panel (out/) is kept as the sensitivity (Table S14).
"""
import csv, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from document_flags import flagged, FLAGS

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'out')
DST = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, 'out_clean')
os.makedirs(DST, exist_ok=True)


def filt(name, keep, fix=None):
    with open(os.path.join(SRC, name), newline='', encoding='utf-8') as f:
        rd = csv.DictReader(f); rows = list(rd); fields = rd.fieldnames
    kept = [r for r in rows if keep(r)]
    if fix:
        for r in kept: fix(r)
    with open(os.path.join(DST, name), 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(kept)
    print(f'{name:48s} {len(rows):7d} -> {len(kept):7d} rows')
    return rows, kept


t_all, t_kept = filt('tnfd_all.csv', lambda r: not flagged('TNFD', r['year'], r['company_id']))
tnfd = {(r['company_id'], r['year']) for r in t_kept}
e_all, e_kept = filt('esrs_all.csv', lambda r: not flagged('ESRS', r['year'], r['company_id']),
                     fix=lambda r: r.__setitem__('in_tnfd', int((r['company_id'], r['year']) in tnfd)))
for name in ('credibility_scores.csv', 'credibility_scores_gpt-4.1-2025-04-14.csv'):
    filt(name, lambda r: not flagged(r['framework'], r['year'], r['company_id']))
filt('sentiment_labels.csv', lambda r: not flagged('ESRS', r['year'], r['company_id']))
for name in ('company_classification.csv', 'document_flags.csv', 'pref_concentration.json'):
    if os.path.exists(os.path.join(SRC, name)):
        shutil.copy(os.path.join(SRC, name), os.path.join(DST, name))

# every flag must match a row of the full panel, otherwise the list and the data disagree
have = {('TNFD', r['year'], ' '.join(r['company_id'].upper().split())) for r in t_all} | \
       {('ESRS', r['year'], ' '.join(r['company_id'].upper().split())) for r in e_all}
missing = [f for f in FLAGS if (f[0], f[1], ' '.join(f[2].upper().split())) not in have]
print(f'{len(FLAGS)} flags; removed {len(t_all) - len(t_kept)} TNFD and {len(e_all) - len(e_kept)} ESRS company-years; '
      f'{len(missing)} flags match no row' + (': ' + str(missing) if missing else ''))
