"""
build_panel.py -- Revision-1 panel analysis for ERL-125720.

Rebuilds the three-year company-year panel directly from the askNature (TNFD)
and ESRS Alignment Tool XML exports and computes every statistic used to
resolve the reviewer TODOs that the XMLs can answer.

Usage:
    python build_panel.py <path-to-Stoxx-600-Comparison-tool-main> [outdir]
    python build_panel.py --from-csv <dir-with-esrs_all.csv-and-tnfd_all.csv> [outdir]

The second form skips the XML parsing and recomputes every statistic from the
two panel tables. It is how the main results are produced: make_clean_inputs.py
writes the cleaned panel (company-years in document_flags.py removed) to
out_clean/, and `build_panel.py --from-csv out_clean out_clean` analyses it.

Outputs (in outdir, default ./out):
    esrs_all.csv     one row per ESRS company-year
    tnfd_all.csv     one row per TNFD company-year
    results.json     every number inserted into main_rev1.tex / response.tex
    results.txt      the same, human-readable

Conventions (match the paper):
    normalised depth  e~ = min(e/100, 1)
    esrs_e1e2         conditional-denominator mean of E1, E2 over standards
                      with e>0; 0 if neither (equation 1)
    fixed-denominator (e~E1 + e~E2) / 2
    TNFD scores       0-100 XML scores / 100
    Simulation        retention applied to the CAPPED score (as implemented in
                      the published analysis); the alternative ordering
                      (retention on raw count, then cap) is reported for S8.
"""
import os, sys, csv, json, math, re, random, statistics as st
import xml.etree.ElementTree as ET
from collections import defaultdict, Counter

FROM_CSV = len(sys.argv) > 1 and sys.argv[1] == '--from-csv'
if FROM_CSV:
    del sys.argv[1]
BASE = os.path.abspath(sys.argv[1])
OUT = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else 'out')
os.makedirs(OUT, exist_ok=True)
if not FROM_CSV:
    sys.path.insert(0, BASE)
    from sector_lookup import get_sector      # noqa: E402
    from country_lookup import get_country    # noqa: E402

YEARS = ['2023', '2024', '2025']
EDIR = {'2023': 'ESRS/xml_output_23', '2024': 'ESRS/xml_outputs_24', '2025': 'ESRS/xml_outputs_25'}
TDIR = {'2023': 'TNFD/xml_outputs_23', '2024': 'TNFD/xml_outputs_24', '2025': 'TNFD/xml_outputs_25'}
STDS = ['E1', 'E2', 'E3', 'E4', 'E5']
# Datapoint schedule (Table 7): adopted act, Delegated Regulation (EU) 2026/1563
# (primary), with the EFRAG December 2025 advice as a sensitivity; see schedule.py.
# Preferential retention: evidence share held by the best-covered retained fraction
# of datapoints, from the E1 guideline-match distribution (pref_concentration.py).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schedule import RET, PREF, RET_ADVICE, PREF_ADVICE      # noqa: E402
EU = {'Austria', 'Belgium', 'Bulgaria', 'Croatia', 'Cyprus', 'Czech Republic', 'Czechia',
      'Denmark', 'Estonia', 'Finland', 'France', 'Germany', 'Greece', 'Hungary', 'Ireland',
      'Italy', 'Latvia', 'Lithuania', 'Luxembourg', 'Malta', 'Netherlands', 'Poland',
      'Portugal', 'Romania', 'Slovakia', 'Slovenia', 'Spain', 'Sweden'}
EEA = {'Norway', 'Iceland', 'Liechtenstein'}


def cap(e):
    return min(e / 100.0, 1.0)


# ---------------------------------------------------------------- country normalisation
# The repo's get_country() returns the raw location string when it is not in its
# lookup table (e.g. "London Wall Place, London ..."). We resolve countries in a
# fixed order so that every table and figure uses one assignment:
#   1. company_id lookup table (COMPANY_ID_COUNTRY)
#   2. country keyword found in the TNFD <company_location> field
#   3. company-name keyword table (COMPANY_NAME_COUNTRY)
#   4. 'Unresolved'
if not FROM_CSV:
    from country_lookup import COMPANY_ID_COUNTRY, COMPANY_NAME_COUNTRY, LOCATION_NORM  # noqa: E402
KEYWORDS = [
    ('United Kingdom', ['united kingdom', ' uk', 'uk ', 'england', 'scotland', 'wales', 'london', 'great britain',
                        'edinburgh', 'manchester', 'glasgow', 'birmingham', 'cambridge', 'leicestershire', 'middlesex']),
    ('Switzerland', ['switzerland', 'schweiz', 'suisse', 'zurich', 'zürich', 'geneva', 'genève', 'basel', 'zug', 'baar',
                     'lausanne', 'bern', 'lucerne', 'luzern']),
    ('Germany', ['germany', 'deutschland', 'munich', 'münchen', 'berlin', 'frankfurt', 'düsseldorf', 'duesseldorf',
                 'hamburg', 'stuttgart', 'cologne', 'köln', 'bonn', 'hannover', 'essen', 'bochum', 'wolfsburg']),
    ('France', ['france', 'paris', 'lyon', 'courbevoie', 'puteaux', 'boulogne', 'issy-les', 'clermont', 'cognac']),
    ('Netherlands', ['netherlands', 'amsterdam', 'rotterdam', 'the hague', 'eindhoven', 'utrecht', 'holland']),
    ('Spain', ['spain', 'españa', 'madrid', 'barcelona', 'bilbao', 'valencia', 'navarra', 'sevilla']),
    ('Italy', ['italy', 'italia', 'milan', 'milano', 'rome', 'roma', 'turin', 'torino', 'fiumicino']),
    ('Sweden', ['sweden', 'stockholm', 'gothenburg', 'göteborg', 'malmö']),
    ('Denmark', ['denmark', 'copenhagen', 'københavn', 'ballerup', 'bagsværd', 'aarhus']),
    ('Finland', ['finland', 'helsinki', 'espoo']),
    ('Norway', ['norway', 'oslo', 'stavanger', 'bergen']),
    ('Belgium', ['belgium', 'brussels', 'antwerp', 'leuven', 'bruxelles']),
    ('Austria', ['austria', 'vienna', 'wien']),
    ('Ireland', ['ireland', 'dublin']),
    ('Portugal', ['portugal', 'lisbon', 'lisboa', 'porto']),
    ('Luxembourg', ['luxembourg']),
    ('Poland', ['poland', 'warsaw']),
]


def resolve_country(raw_location, name, cid):
    if cid in COMPANY_ID_COUNTRY:
        return COMPANY_ID_COUNTRY[cid]
    loc = (raw_location or '').strip()
    if LOCATION_NORM.get(loc.lower()):
        return LOCATION_NORM[loc.lower()]
    low = ' ' + loc.lower() + ' '
    for ctry, kws in KEYWORDS:
        if any(k in low for k in kws):
            return ctry
    nm = (name or '').lower()
    for k, ctry in COMPANY_NAME_COUNTRY.items():
        if k in nm or k in (cid or '').lower():
            return ctry
    return 'Unresolved'


def jurisdiction(c):
    if c in EU: return 'EU'
    if c in EEA: return 'EEA'
    if c == 'Switzerland': return 'CH'
    if c == 'United Kingdom': return 'UK'
    return 'other/unknown'


# ---------------------------------------------------------------- parsing
def parse_tnfd(y):
    rows = {}
    d = os.path.join(BASE, TDIR[y])
    for f in sorted(os.listdir(d)):
        if not f.endswith('.xml'):
            continue
        r = ET.parse(os.path.join(d, f)).getroot()
        g = lambda t: (r.find(t).text or '').strip() if r.find(t) is not None else ''
        cid = r.attrib.get('company', '')
        name = g('company_name') or cid
        q = {}
        res = r.find('tnfd_results')
        for ch in (res if res is not None else []):
            m = re.match(r'tnfd_(\d+)', ch.tag)
            if m and ch.find('score') is not None and ch.find('score').text:
                q[int(m.group(1))] = float(ch.find('score').text) / 100
        row = dict(company_id=cid, company=name, year=y,
                   raw_sector=g('company_sector'),
                   sector=get_sector(g('company_sector'), name, cid),
                   country=resolve_country(g('company_location'), name, cid),
                   avg=float(g('average_score') or 0) / 100,
                   pages=int(float(g('total_pages_processed') or 0)))
        for i in range(1, 15):
            row[f'q{i}'] = q.get(i)
        rows[cid] = row
    return rows


def parse_esrs(y):
    d = os.path.join(BASE, EDIR[y])
    data = defaultdict(lambda: dict({s: 0 for s in STDS}, has={}, dm=0, has_dm=0, maxpage=0))
    for f in sorted(os.listdir(d)):
        if not f.endswith('.xml'):
            continue
        r = ET.parse(os.path.join(d, f)).getroot()
        cid = r.attrib.get('company', '')
        rec = data[cid]
        for p in r.iter('page_number'):
            try:
                rec['maxpage'] = max(rec['maxpage'], int(float(p.text)))
            except (TypeError, ValueError):
                pass
        if 'double_materiality' in f:
            rec['has_dm'] = 1
            rec['dm'] = len(r.findall('.//impact_materiality//evidence')) + \
                len(r.findall('.//financial_materiality//evidence'))
            continue
        s = r.attrib.get('standard_code', '')
        t = r.find('total_preliminary_evidences')
        n = int(t.text) if t is not None and t.text else len(r.findall('.//evidence'))
        rec[s] += n
        rec['has'][s] = 1
    return data


def load_csv():
    """Panel tables written by an earlier run (or by make_clean_inputs.py)."""
    INT = ['maxpage', 'has_dm', 'dm', 'has_e1e2', 'in_tnfd'] + STDS + [s + '_assessed' for s in STDS]
    FLT = ['esrs_e1e2', 'esrs_e1e2_fixed'] + [s + '_n' for s in STDS]
    T = {y: {} for y in YEARS}; E = {y: {} for y in YEARS}
    for r in csv.DictReader(open(os.path.join(BASE, 'tnfd_all.csv'), encoding='utf-8')):
        r['avg'] = float(r['avg']); r['pages'] = int(r['pages'])
        for i in range(1, 15):
            r[f'q{i}'] = float(r[f'q{i}']) if r[f'q{i}'] not in ('', 'None') else None
        T[r['year']][r['company_id']] = r
    for r in csv.DictReader(open(os.path.join(BASE, 'esrs_all.csv'), encoding='utf-8')):
        for k in INT: r[k] = int(r[k])
        for k in FLT: r[k] = float(r[k])
        E[r['year']][r['company_id']] = r
    return T, E


if FROM_CSV:
    T, E = load_csv()
else:
    T = {y: parse_tnfd(y) for y in YEARS}
    Eraw = {y: parse_esrs(y) for y in YEARS}

    # company -> country/sector (TNFD first, any year), else name lookup
    t_country, t_sector = {}, {}
    for y in YEARS:
        for cid, r in T[y].items():
            t_country.setdefault(cid, r['country'])
            t_sector.setdefault(cid, r['sector'])

    E = {}
    for y in YEARS:
        E[y] = {}
        for cid, d in Eraw[y].items():
            e1, e2 = d['E1'], d['E2']
            ind = (e1 > 0) + (e2 > 0)
            comp = 0.0 if ind == 0 else ((e1 > 0) * cap(e1) + (e2 > 0) * cap(e2)) / ind
            country = t_country.get(cid) or resolve_country('', cid, cid)
            row = dict(company_id=cid, year=y, country=country, jurisdiction=jurisdiction(country),
                       sector=t_sector.get(cid) or get_sector('', cid, cid),
                       in_tnfd=int(cid in T[y]), maxpage=d['maxpage'], has_dm=d['has_dm'], dm=d['dm'],
                       esrs_e1e2=comp, esrs_e1e2_fixed=(cap(e1) + cap(e2)) / 2,
                       has_e1e2=int(e1 + e2 > 0))
            for s in STDS:
                row[s] = d[s]
                row[s + '_n'] = cap(d[s])
                row[s + '_assessed'] = d['has'].get(s, 0)
            E[y][cid] = row

    # ---------------------------------------------------------------- write CSVs
    with open(os.path.join(OUT, 'esrs_all.csv'), 'w', newline='') as f:
        rows = [r for y in YEARS for r in E[y].values()]
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
    with open(os.path.join(OUT, 'tnfd_all.csv'), 'w', newline='') as f:
        rows = [r for y in YEARS for r in T[y].values()]
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

# ---------------------------------------------------------------- helpers
Z = 1.959964


def tcrit(df):
    # two-sided 95% t critical value (Cornish-Fisher approximation; exact to 3 dp for df>=10)
    if df <= 0: return float('nan')
    g1 = (Z ** 3 + Z) / 4; g2 = (5 * Z ** 5 + 16 * Z ** 3 + 3 * Z) / 96
    g3 = (3 * Z ** 7 + 19 * Z ** 5 + 17 * Z ** 3 - 15 * Z) / 384
    return Z + g1 / df + g2 / df ** 2 + g3 / df ** 3


def tp(t, df):
    # two-sided p-value of Student t via regularised incomplete beta
    x = df / (df + t * t)
    return betainc(df / 2, 0.5, x)


def betainc(a, b, x):
    if x <= 0: return 0.0
    if x >= 1: return 1.0
    lbeta = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
    front = math.exp(math.log(x) * a + math.log(1 - x) * b + lbeta)
    if x < (a + 1) / (a + b + 2):
        return front * cf(a, b, x) / a
    return 1 - front * cf(b, a, 1 - x) / b


def cf(a, b, x):
    f, c, d = 1.0, 1.0, 0.0
    for i in range(200):
        m = i // 2
        if i == 0: num = 1.0
        elif i % 2 == 0: num = m * (b - m) * x / ((a + 2 * m - 1) * (a + 2 * m))
        else: num = -(a + m) * (a + b + m) * x / ((a + 2 * m) * (a + 2 * m + 1))
        d = 1 + num * d; d = 1 / d if abs(d) > 1e-30 else 1e30
        c = 1 + num / c if abs(c) > 1e-30 else 1e30
        cd = c * d; f *= cd
        if abs(1 - cd) < 1e-12: break
    return f - 1


def welch(a, b):
    ma, mb = st.mean(a), st.mean(b); va, vb = st.variance(a), st.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    df = (va / len(a) + vb / len(b)) ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1))
    sp = math.sqrt(((len(a) - 1) * va + (len(b) - 1) * vb) / (len(a) + len(b) - 2))
    diff = ma - mb; tc = tcrit(df)
    return dict(n1=len(a), n2=len(b), m1=ma, m2=mb, diff=diff, d=diff / sp, sd_pooled=sp,
                ci=[diff - tc * se, diff + tc * se], p=tp(diff / se, df), df=df)


def paired(x):
    m, s = st.mean(x), st.stdev(x); se = s / math.sqrt(len(x)); tc = tcrit(len(x) - 1)
    return dict(n=len(x), mean=m, sd=s, ci=[m - tc * se, m + tc * se], p=tp(m / se, len(x) - 1),
                improved=sum(v > 0 for v in x), declined=sum(v < 0 for v in x), unchanged=sum(v == 0 for v in x))


def pearson(x, y):
    mx, my = st.mean(x), st.mean(y)
    sxy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    r = sxy / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    zf = math.atanh(r); se = 1 / math.sqrt(len(x) - 3)
    return dict(n=len(x), r=r, ci=[math.tanh(zf - Z * se), math.tanh(zf + Z * se)])


def mde_d(n1, n2, power_z=0.841621):
    return (Z + power_z) * math.sqrt(1 / n1 + 1 / n2)


R = {}

# ---------------------------------------------------------------- sample
R['sample'] = {y: dict(N_tnfd=len(T[y]), N_esrs=len(E[y]), dual=len(set(T[y]) & set(E[y])),
                       tnfd_mean=st.mean(r['avg'] for r in T[y].values()),
                       e1e2_mean=st.mean(r['esrs_e1e2'] for r in E[y].values()),
                       e1e2_sd=st.stdev(r['esrs_e1e2'] for r in E[y].values()),
                       has_dm=sum(r['has_dm'] for r in E[y].values()))
               for y in YEARS}

# ---------------------------------------------------------------- Table 3 coverage / conditional depth
cov = {}
for y in YEARS:
    v = [r['esrs_e1e2'] for r in E[y].values()]
    c = [r['esrs_e1e2'] for r in E[y].values() if r['has_e1e2']]
    cov[y] = dict(N=len(v), n=len(c), share=len(c) / len(v), cond_mean=st.mean(c), cond_sd=st.stdev(c),
                  all_mean=st.mean(v), all_sd=st.stdev(v))
R['coverage'] = cov

# paired ESRS composite FY2023 -> FY2024
pe = sorted(set(E['2023']) & set(E['2024']))
R['paired_esrs'] = paired([E['2024'][k]['esrs_e1e2'] - E['2023'][k]['esrs_e1e2'] for k in pe])
R['paired_esrs_fixed'] = paired([E['2024'][k]['esrs_e1e2_fixed'] - E['2023'][k]['esrs_e1e2_fixed'] for k in pe])
pe_both = [k for k in pe if E['2023'][k]['has_e1e2'] and E['2024'][k]['has_e1e2']]
R['paired_esrs_conditional'] = paired([E['2024'][k]['esrs_e1e2'] - E['2023'][k]['esrs_e1e2'] for k in pe_both])

# paired TNFD FY2023 -> FY2024
pt = sorted(set(T['2023']) & set(T['2024']))
R['paired_tnfd'] = paired([T['2024'][k]['avg'] - T['2023'][k]['avg'] for k in pt])

# ---------------------------------------------------------------- dual-reporter contrasts FY2024
t24, e24 = T['2024'], E['2024']
dual = set(t24) & set(e24)
R['tnfdonly_minus_dual_tnfd'] = welch([t24[k]['avg'] for k in set(t24) - dual], [t24[k]['avg'] for k in dual])
R['dual_minus_esrsonly_e1e2'] = welch([e24[k]['esrs_e1e2'] for k in dual], [e24[k]['esrs_e1e2'] for k in set(e24) - dual])
R['dual_minus_esrsonly_e1e2_fixed'] = welch([e24[k]['esrs_e1e2_fixed'] for k in dual],
                                           [e24[k]['esrs_e1e2_fixed'] for k in set(e24) - dual])
R['locate_tnfdonly_minus_dual'] = welch([t24[k]['q7'] for k in set(t24) - dual if t24[k]['q7'] is not None],
                                        [t24[k]['q7'] for k in dual if t24[k]['q7'] is not None])
n1, n2 = R['tnfdonly_minus_dual_tnfd']['n1'], R['tnfdonly_minus_dual_tnfd']['n2']
md = mde_d(n1, n2)
R['mde'] = dict(n1=n1, n2=n2, d=md, unit=md * R['tnfdonly_minus_dual_tnfd']['sd_pooled'])

# ---------------------------------------------------------------- fixed-denominator composite
R['fixed'] = {y: dict(mean=st.mean(r['esrs_e1e2_fixed'] for r in E[y].values()),
                      sd=st.stdev(r['esrs_e1e2_fixed'] for r in E[y].values())) for y in YEARS}

# ---------------------------------------------------------------- pillars, LEAP, Q7 placement (FY2024)
def qmean(rows, qs):
    vals = []
    for r in rows:
        v = [r[f'q{i}'] for i in qs if r[f'q{i}'] is not None]
        if v: vals.append(sum(v) / len(v))
    return st.mean(vals)


rows24 = list(t24.values())
R['pillars_fy2024'] = dict(
    askNature=dict(Governance=qmean(rows24, [1, 2, 3]), Strategy=qmean(rows24, [4, 5, 6]),
                   RIM=qmean(rows24, [7, 8, 9, 10, 11]), MT=qmean(rows24, [12, 13, 14])),
    Q7_under_Strategy=dict(Strategy=qmean(rows24, [4, 5, 6, 7]), RIM=qmean(rows24, [8, 9, 10, 11])),
    Locate=qmean(rows24, [7]))
# pillars pooled over years (the paper's 0.683 / 0.540 are FY2024)

# ---------------------------------------------------------------- length (FY2023 ESRS; page proxy = highest cited page)
e23 = [r for r in E['2023'].values() if r['maxpage'] > 0]
R['length'] = dict(
    proxy='highest page number cited in any ESRS evidence file of the company-year',
    r_raw=pearson([r['E1'] + r['E2'] for r in e23], [r['maxpage'] for r in e23]),
    r_capped=pearson([r['esrs_e1e2'] for r in e23], [r['maxpage'] for r in e23]))
# robustness: TNFD-processed page count for the same company-year (dual reporters)
dd = [(E['2023'][k], T['2023'][k]['pages']) for k in set(E['2023']) & set(T['2023']) if T['2023'][k]['pages'] > 0]
R['length']['r_raw_tnfdpages'] = pearson([a['E1'] + a['E2'] for a, p in dd], [p for a, p in dd])
R['length']['r_capped_tnfdpages'] = pearson([a['esrs_e1e2'] for a, p in dd], [p for a, p in dd])
per100 = lambda r: (r['E1'] + r['E2']) / r['maxpage'] * 100
e24l = {k: r for k, r in e24.items() if r['maxpage'] > 0}
R['length']['dual_minus_esrsonly_per100p_fy2024'] = welch([per100(e24l[k]) for k in e24l if k in dual],
                                                         [per100(e24l[k]) for k in e24l if k not in dual])
R['length']['dual_minus_esrsonly_raw_fy2024'] = welch([e24[k]['E1'] + e24[k]['E2'] for k in dual],
                                                     [e24[k]['E1'] + e24[k]['E2'] for k in set(e24) - dual])
# coverage by length tercile (pooled cut-offs)
allp = sorted(r['maxpage'] for y in YEARS for r in E[y].values() if r['maxpage'] > 0)
c1, c2 = allp[len(allp) // 3], allp[2 * len(allp) // 3]
terc = {}
for y in YEARS:
    terc[y] = {}
    for lab, lo, hi in [('short', 0, c1), ('medium', c1, c2), ('long', c2, 10 ** 9)]:
        g = [r for r in E[y].values() if r['maxpage'] > 0 and lo < r['maxpage'] <= hi] if lab != 'short' else \
            [r for r in E[y].values() if 0 < r['maxpage'] <= c1]
        terc[y][lab] = dict(n=len(g), share=(sum(r['has_e1e2'] for r in g) / len(g)) if g else None)
R['length']['coverage_by_tercile'] = dict(cutoffs=[c1, c2], by_year=terc)
R['length']['zero_maxpage'] = {y: sum(r['maxpage'] == 0 for r in E[y].values()) for y in YEARS}

# ---------------------------------------------------------------- simulation (FY2023)
sim = dict(prop_capped=[], prop_raw=[], pref_capped=[], pref_raw=[], cur=[])
for r in E['2023'].values():
    ev = [s for s in STDS if r[s] > 0]
    if not ev: continue
    sim['cur'].append(st.mean(cap(r[s]) for s in ev))
    sim['prop_capped'].append(st.mean(cap(r[s]) * RET[s] for s in ev))
    sim['prop_raw'].append(st.mean(cap(r[s] * RET[s]) for s in ev))
    sim['pref_capped'].append(st.mean(cap(r[s]) * PREF[s] for s in ev))
    sim['pref_raw'].append(st.mean(cap(r[s] * PREF[s]) for s in ev))
e4 = [r['E4'] for r in E['2023'].values() if r['E4'] > 0]
R['simulation'] = dict(
    N=len(sim['cur']), current=st.mean(sim['cur']),
    prop_capped=st.mean(sim['prop_capped']), prop_raw=st.mean(sim['prop_raw']),
    pref_capped=st.mean(sim['pref_capped']), pref_raw=st.mean(sim['pref_raw']),
    E4_current=st.mean(cap(x) for x in e4), E4_prop_capped=st.mean(cap(x) * RET['E4'] for x in e4),
    E4_prop_raw=st.mean(cap(x * RET['E4']) for x in e4), E4_pref_capped=st.mean(cap(x) * PREF['E4'] for x in e4),
    E4_pref_raw=st.mean(cap(x * PREF['E4']) for x in e4), E4_n=len(e4), E4_max_raw=max(e4),
    E1_at_cap=sum(r['E1'] >= 100 for r in E['2023'].values()),
    E1_evidenced=sum(r['E1'] > 0 for r in E['2023'].values()))

# sensitivity: the same projection under the EFRAG December 2025 advice
sa = dict(prop_capped=[], prop_raw=[], pref_capped=[], pref_raw=[])
for r in E['2023'].values():
    ev = [s for s in STDS if r[s] > 0]
    if not ev: continue
    sa['prop_capped'].append(st.mean(cap(r[s]) * RET_ADVICE[s] for s in ev))
    sa['prop_raw'].append(st.mean(cap(r[s] * RET_ADVICE[s]) for s in ev))
    sa['pref_capped'].append(st.mean(cap(r[s]) * PREF_ADVICE[s] for s in ev))
    sa['pref_raw'].append(st.mean(cap(r[s] * PREF_ADVICE[s]) for s in ev))
R['simulation_advice'] = dict(
    {k: st.mean(v) for k, v in sa.items()},
    E4_prop_capped=st.mean(cap(x) * RET_ADVICE['E4'] for x in e4),
    E4_prop_raw=st.mean(cap(x * RET_ADVICE['E4']) for x in e4),
    E4_pref_capped=st.mean(cap(x) * PREF_ADVICE['E4'] for x in e4),
    E4_pref_raw=st.mean(cap(x * PREF_ADVICE['E4']) for x in e4))

# threshold illustration (reporter level)
e4n = sorted(cap(x) for x in e4)
med = st.median(e4n)
R['threshold'] = dict(median=med, above_now=sum(x > med for x in e4n), at_or_above_now=sum(x >= med for x in e4n),
                      above_after=sum(x * RET['E4'] > med for x in e4n), max_after=max(e4n) * RET['E4'],
                      n=len(e4n), at_cap=sum(x >= 1 for x in e4n))

# ---------------------------------------------------------------- E4 by country (FY2023)
bc = defaultdict(list)
for r in E['2023'].values():
    bc[r['country']].append(r)
R['e4_country'] = {c: dict(N=len(g), n=sum(r['E4'] > 0 for r in g),
                           mean=(st.mean(r['E4_n'] for r in g if r['E4'] > 0) if any(r['E4'] > 0 for r in g) else None),
                           e1e2_fy23=st.mean(r['esrs_e1e2'] for r in g))
                   for c, g in sorted(bc.items())}
bc24 = defaultdict(list)
for r in E['2024'].values():
    bc24[r['country']].append(r)
R['e1e2_country_fy2024'] = {c: dict(N=len(g), mean=st.mean(r['esrs_e1e2'] for r in g)) for c, g in sorted(bc24.items())}
tc24 = defaultdict(list)
for r in t24.values():
    tc24[r['country']].append(r['avg'])
R['tnfd_country_fy2024'] = {c: dict(N=len(v), mean=st.mean(v)) for c, v in sorted(tc24.items())}

# ---------------------------------------------------------------- jurisdiction counts
R['jurisdiction'] = dict(
    ESRS={y: dict(Counter(r['jurisdiction'] for r in E[y].values())) for y in YEARS},
    TNFD={y: dict(Counter(jurisdiction(r['country']) for r in T[y].values())) for y in YEARS})

# ---------------------------------------------------------------- sector 'Other' under repo lookup
R['sector_repo_lookup_fy2024'] = dict(Counter(r['sector'] for r in t24.values()))

with open(os.path.join(OUT, 'results.json'), 'w') as f:
    json.dump(R, f, indent=1, default=float)


def fmt(o, ind=0):
    pad = '  ' * ind; out = []
    for k, v in o.items():
        if isinstance(v, dict):
            out.append(f'{pad}{k}:'); out += fmt(v, ind + 1)
        elif isinstance(v, float):
            out.append(f'{pad}{k}: {v:.4f}')
        elif isinstance(v, list):
            out.append(f'{pad}{k}: ' + ', '.join(f'{x:.4f}' if isinstance(x, float) else str(x) for x in v))
        else:
            out.append(f'{pad}{k}: {v}')
    return out


with open(os.path.join(OUT, 'results.txt'), 'w') as f:
    f.write('\n'.join(fmt(R)))
print('\n'.join(fmt(R)))
