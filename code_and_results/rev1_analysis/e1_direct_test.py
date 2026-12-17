"""
e1_direct_test.py -- direct test of the proportional-retention assumption on E1
(Referee 2, comment 7; supplementary S2.8).

E1 is the only standard whose retrieved passages are matched to individual
datapoints in the XML output. If each Set 1 E1 datapoint is classified as
retained or deleted under the adopted act (Delegated Regulation (EU) 2026/1563),
the share of a company's matched E1 evidence that falls on retained datapoints
can be measured and compared with the share the projection assumes (84/187 =
0.449 under proportional retention, 0.833 under preferential retention).

Two steps.

1. List the datapoint labels that occur in the evidence, to be classified:

     python3 e1_direct_test.py labels <BASE> [outdir]

   <BASE> is the folder that contains ESRS/xml_output_23 (the same argument
   as pref_concentration.py). Writes <outdir>/e1_datapoint_labels.csv with one
   row per distinct label: label, n_reports, n_passages, and an empty column
   `status` to fill with one of
       retained   the datapoint is a mandatory datapoint of the adopted act
       deleted    it is not (deleted, made voluntary, or moved to guidance)
       merged     it is merged into a retained datapoint (counted as retained;
                  reported separately as a sensitivity)
       unclear    cannot be decided from the adopted text (excluded from the
                  point estimate; bounds are reported with it counted as
                  retained and as deleted)
   and a free-text column `basis` for the paragraph of the adopted act.

2. Run the test with the filled file:

     python3 e1_direct_test.py test <BASE> <mapping.csv> [outdir]

   Writes <outdir>/e1_direct_test.json. Reports flagged in
   <outdir>/document_flags.csv (ESRS, 2023) are excluded, as everywhere else.

Statistics: per report, share = matched passages on retained datapoints /
all matched passages (rank-1 datapoint of each passage, as in
pref_concentration.py). The mean across reports is given with a 95% t interval
and a pooled (passage-weighted) share with a report-level bootstrap interval.
"""
import csv, glob, json, math, os, random, statistics as st, sys
import xml.etree.ElementTree as ET
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
PROPORTIONAL = 84 / 187      # adopted act / Set 1 (schedule.py)
PREFERENTIAL = 0.833         # schedule.py, PREF['E1']
STATUSES = ('retained', 'deleted', 'merged', 'unclear')


def read_reports(base):
    """{company_id: Counter(label -> matched passages)} for FY2023 E1 files."""
    out = {}
    for f in sorted(glob.glob(os.path.join(base, 'ESRS', 'xml_output_23', '*_2023_esrs_evidence_E1.xml'))):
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
            cid = root.attrib.get('company', '') or os.path.basename(f).split('_2023_')[0]
            out[cid] = out.get(cid, Counter()) + c
    return out


def flagged(outdir):
    p = os.path.join(outdir, 'document_flags.csv')
    if not os.path.exists(p):
        return set()
    return {r['company_id'] for r in csv.DictReader(open(p, encoding='utf-8'))
            if r['framework'] == 'ESRS' and r['fiscal_year'] == '2023'}


def t_crit(df):
    try:
        from scipy import stats
        return float(stats.t.ppf(0.975, df))
    except Exception:           # normal approximation with a small-sample correction
        z = 1.959964
        return z + (z ** 3 + z) / (4 * df)


def summarise(shares, pooled_num, pooled_den, seed=20261111):
    n = len(shares); m = st.mean(shares); sd = st.stdev(shares) if n > 1 else 0.0
    h = t_crit(n - 1) * sd / math.sqrt(n) if n > 1 else 0.0
    rng = random.Random(seed); idx = list(range(n)); boot = []
    for _ in range(5000):
        s = [rng.choice(idx) for _ in idx]
        boot.append(sum(pooled_num[i] for i in s) / sum(pooled_den[i] for i in s))
    boot.sort()
    return dict(n_reports=n, mean_share=m, sd=sd, ci=[m - h, m + h],
                median_share=st.median(shares),
                pooled_share=sum(pooled_num) / sum(pooled_den),
                pooled_ci=[boot[int(0.025 * len(boot))], boot[int(0.975 * len(boot)) - 1]],
                reports_above_proportional=sum(1 for x in shares if x > PROPORTIONAL))


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('labels', 'test'):
        sys.exit(__doc__)
    mode, base = sys.argv[1], os.path.abspath(sys.argv[2])
    reports = read_reports(base)
    if not reports:
        sys.exit(f'no E1 evidence files with guideline matches under {base}/ESRS/xml_output_23')

    if mode == 'labels':
        outdir = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'out_clean')
        drop = flagged(outdir)
        reps = Counter(); pas = Counter()
        for cid, c in reports.items():
            if cid in drop:
                continue
            for lab, n in c.items():
                reps[lab] += 1; pas[lab] += n
        p = os.path.join(outdir, 'e1_datapoint_labels.csv')
        with open(p, 'w', newline='', encoding='utf-8') as fh:
            w = csv.writer(fh); w.writerow(['label', 'n_reports', 'n_passages', 'status', 'basis'])
            for lab in sorted(pas, key=lambda k: (-pas[k], k)):
                w.writerow([lab, reps[lab], pas[lab], '', ''])
        print(f'{len(pas)} distinct E1 datapoint labels in {len(reports) - len(drop & set(reports))} reports '
              f'({len(drop & set(reports))} flagged reports excluded) -> {p}')
        return

    if len(sys.argv) < 4:
        sys.exit(__doc__)
    mapping_file = sys.argv[3]
    outdir = sys.argv[4] if len(sys.argv) > 4 else os.path.join(HERE, 'out_clean')
    status = {}
    for r in csv.DictReader(open(mapping_file, encoding='utf-8-sig')):
        s = (r.get('status') or '').strip().lower()
        if s not in STATUSES:
            sys.exit(f'label {r["label"]!r}: status must be one of {STATUSES}, found {s!r}')
        status[r['label'].strip()] = s
    drop = flagged(outdir)
    use = {cid: c for cid, c in reports.items() if cid not in drop}
    missing = sorted({lab for c in use.values() for lab in c} - set(status))
    if missing:
        sys.exit(f'{len(missing)} labels in the evidence have no status in {mapping_file}, e.g. {missing[:5]}')

    def run(retained, exclude=()):
        shares, num, den = [], [], []
        for c in use.values():
            d = sum(n for lab, n in c.items() if status[lab] not in exclude)
            if d == 0:
                continue
            k = sum(n for lab, n in c.items() if status[lab] in retained)
            shares.append(k / d); num.append(k); den.append(d)
        return summarise(shares, num, den)

    labs = {lab for c in use.values() for lab in c}
    R = dict(
        n_reports_read=len(reports), n_flagged_excluded=len(drop & set(reports)),
        labels_in_evidence={s: sum(1 for lab in labs if status[lab] == s) for s in STATUSES},
        passages_in_evidence={s: sum(n for c in use.values() for lab, n in c.items() if status[lab] == s)
                              for s in STATUSES},
        assumed_share=dict(proportional=PROPORTIONAL, preferential=PREFERENTIAL),
        primary=run(('retained', 'merged'), exclude=('unclear',)),
        merged_as_deleted=run(('retained',), exclude=('unclear',)),
        unclear_as_retained=run(('retained', 'merged', 'unclear')),
        unclear_as_deleted=run(('retained', 'merged')),
    )
    p = R['primary']
    R['verdict'] = ('observed retained share above the proportional assumption' if p['ci'][0] > PROPORTIONAL else
                    'observed retained share below the proportional assumption' if p['ci'][1] < PROPORTIONAL else
                    'observed retained share not distinguishable from the proportional assumption')
    print(json.dumps(R, indent=1))
    json.dump(R, open(os.path.join(outdir, 'e1_direct_test.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
