

import os, sys, csv, json, re, math
import xml.etree.ElementTree as ET
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sector_lookup  import get_sector
from country_lookup import get_country

BASE_DIR  = os.path.dirname(os.path.abspath(__file__))
TNFD_DIR  = os.path.join(BASE_DIR, 'TNFD', 'xml_outputs_24')
ESRS_DIR  = os.path.join(BASE_DIR, 'ESRS', 'xml_output_23')

# ── TNFD question → pillar / LEAP / cheap-talk groupings ────────────────────
PILLARS   = {'Governance': [1,2,3], 'Strategy': [4,5,6],
             'Risk & Impact Mgmt': [7,8,9,10,11], 'Metrics & Targets': [12,13,14]}
LEAP      = {'Locate': [7], 'Evaluate': [8,9], 'Assess': [4,10,11],
             'Prepare': [5,6,12,13,14]}
CHEAPTALK = {'Commitment': [5,6,14], 'Specificity': [7,8,12,13],
             'Enforceability': [1,2,3,11]}

# EFRAG 2026 retention rates per standard (1 – reduction_pct)
EFRAG_RETENTION = {'E1': 0.43, 'E2': 0.44, 'E3': 0.44, 'E4': 0.22, 'E5': 0.43}

# ─────────────────────────────────────────────────────────────────────────────
# TNFD parsing
# ─────────────────────────────────────────────────────────────────────────────
def parse_tnfd(path):
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return None
    get = lambda tag: (root.find(tag).text or '').strip() if root.find(tag) is not None else ''
    company_id  = root.attrib.get('company', '')
    company     = get('company_name') or company_id
    raw_sector  = get('company_sector')
    location    = get('company_location')
    avg_raw     = float(get('average_score') or 0)
    sector      = get_sector(raw_sector, company, company_id)
    country     = get_country(location, company, company_id)

    q = {}
    res = root.find('tnfd_results')
    if res is not None:
        for child in res:
            m = re.match(r'tnfd_(\d+)', child.tag)
            if m:
                sc = child.find('score')
                if sc is not None and sc.text:
                    q[int(m.group(1))] = float(sc.text)

    def avg_qs(qs):
        v = [q[i] for i in qs if i in q]
        return round(sum(v)/len(v)/10, 3) if v else 0.0

    row = dict(company=company, company_id=company_id, year='2024',
               sector=sector, raw_sector=raw_sector, location=location,
               country=country, avg_score=round(avg_raw/10, 3), n_q=len(q))
    for k, qs in PILLARS.items():
        row[f'p_{k[:3].lower()}'] = avg_qs(qs)
    for k, qs in LEAP.items():
        row[f'leap_{k.lower()}'] = avg_qs(qs)
    for k, qs in CHEAPTALK.items():
        row[f'ct_{k.lower()[:3]}'] = avg_qs(qs)
    for i, s in q.items():
        row[f'q{i}'] = round(s/10, 3)
    return row

# ─────────────────────────────────────────────────────────────────────────────
# ESRS parsing
# ─────────────────────────────────────────────────────────────────────────────
def parse_esrs_dir(esrs_dir):
    data = defaultdict(lambda: {s: 0 for s in 'E1 E2 E3 E4 E5'.split()} |
                       {'dm_impact': 0, 'dm_financial': 0, 'dm_total': 0, 'year': '2023'})
    for fname in sorted(os.listdir(esrs_dir)):
        if not fname.endswith('.xml'):
            continue
        path = os.path.join(esrs_dir, fname)
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError:
            continue
        cid  = root.attrib.get('company', '')
        year = root.attrib.get('year', '2023')
        data[cid]['year'] = year
        if 'double_materiality' in fname:
            data[cid]['dm_impact']    = len(root.findall('.//impact_materiality//evidence'))
            data[cid]['dm_financial'] = len(root.findall('.//financial_materiality//evidence'))
            data[cid]['dm_total']     = (data[cid]['dm_impact'] + data[cid]['dm_financial']
                                         or len(root.findall('.//evidence')))
        else:
            std = root.attrib.get('standard_code', '')
            if std in data[cid]:
                tot_el = root.find('total_preliminary_evidences')
                n = (int(tot_el.text) if tot_el is not None and tot_el.text
                     else len(root.findall('.//evidence')))
                data[cid][std] += n
    return data

# ─────────────────────────────────────────────────────────────────────────────
# Statistics helpers
# ─────────────────────────────────────────────────────────────────────────────
def mean(vals):
    v = [x for x in vals if x is not None]
    return round(sum(v)/len(v), 3) if v else 0.0

def stdev(vals):
    v = [x for x in vals if x is not None]
    if len(v) < 2: return 0.0
    m = sum(v)/len(v)
    return round(math.sqrt(sum((x-m)**2 for x in v)/(len(v)-1)), 3)

def median(vals):
    v = sorted(x for x in vals if x is not None)
    if not v: return 0.0
    n = len(v)
    return round((v[n//2-1]+v[n//2])/2 if n%2==0 else v[n//2], 3)

def cohens_d(g1, g2):
    """Effect size: Cohen's d between two groups."""
    if len(g1) < 2 or len(g2) < 2: return 0.0
    m1, m2 = mean(g1), mean(g2)
    n1, n2 = len(g1), len(g2)
    sp = math.sqrt(((n1-1)*stdev(g1)**2 + (n2-1)*stdev(g2)**2) / (n1+n2-2))
    return round((m1-m2)/sp, 3) if sp else 0.0

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
def main():
    # ── 1. Parse TNFD ────────────────────────────────────────────────────────
    print("="*60); print("Parsing TNFD XMLs …"); print("="*60)
    tnfd_rows = []
    for fname in sorted(os.listdir(TNFD_DIR)):
        if not fname.endswith('.xml'): continue
        r = parse_tnfd(os.path.join(TNFD_DIR, fname))
        if r:
            tnfd_rows.append(r)
            print(f"  {r['company'][:40]:40s} | {r['sector']:22s} | "
                  f"{r['country']:16s} | {r['avg_score']:.2f}")
    print(f"\n→ {len(tnfd_rows)} TNFD companies parsed.")

    if tnfd_rows:
        with open(os.path.join(BASE_DIR,'tnfd_data.csv'),'w',newline='',encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(tnfd_rows[0].keys()))
            w.writeheader(); w.writerows(tnfd_rows)
        print("Written: tnfd_data.csv")

    # ── 2. Parse ESRS ────────────────────────────────────────────────────────
    print("\n"+"="*60); print("Parsing ESRS XMLs …"); print("="*60)
    esrs_raw = parse_esrs_dir(ESRS_DIR)

    tnfd_sector  = {r['company_id']: r['sector']  for r in tnfd_rows}
    tnfd_sector.update({r['company']: r['sector']  for r in tnfd_rows})
    tnfd_country = {r['company_id']: r['country'] for r in tnfd_rows}
    tnfd_country.update({r['company']: r['country'] for r in tnfd_rows})

    esrs_rows = []
    for cid, d in sorted(esrs_raw.items()):
        total  = sum(d[s] for s in 'E1 E2 E3 E4 E5'.split())
        sector  = tnfd_sector.get(cid,  get_sector('', cid, cid))
        country = tnfd_country.get(cid, get_country('', cid, cid))
        esrs_rows.append(dict(company=cid, year=d['year'], sector=sector,
                              country=country,
                              E1=d['E1'], E2=d['E2'], E3=d['E3'],
                              E4=d['E4'], E5=d['E5'], total=total,
                              dm_impact=d['dm_impact'], dm_financial=d['dm_financial'],
                              dm_total=d['dm_total']))
        print(f"  {cid[:40]:40s} | {sector:22s} | {country:16s} | E4={d['E4']:4d}")
    print(f"\n→ {len(esrs_rows)} ESRS companies parsed.")

    # Normalise evidence counts → 0-10 scores
    for std in 'E1 E2 E3 E4 E5'.split():
        mx = max((r[std] for r in esrs_rows), default=1) or 1
        for r in esrs_rows: r[f'{std}_sc'] = round(r[std]/mx*10, 3)
    mx_dm = max((r['dm_total'] for r in esrs_rows), default=1) or 1
    for r in esrs_rows:
        r['dm_sc']    = round(r['dm_total']/mx_dm*10, 3)
        r['total_sc'] = round(mean([r[f'{s}_sc'] for s in 'E1 E2 E3 E4 E5'.split()]), 3)

    if esrs_rows:
        with open(os.path.join(BASE_DIR,'esrs_data.csv'),'w',newline='',encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(esrs_rows[0].keys()))
            w.writeheader(); w.writerows(esrs_rows)
        print("Written: esrs_data.csv")

    # ── 3. Sector summaries ──────────────────────────────────────────────────
    print("\n"+"="*60); print("Computing sector summaries …"); print("="*60)
    tnfd_by_s = defaultdict(list)
    esrs_by_s = defaultdict(list)
    for r in tnfd_rows: tnfd_by_s[r['sector']].append(r)
    for r in esrs_rows: esrs_by_s[r['sector']].append(r)

    all_sectors = sorted(set(list(tnfd_by_s)+list(esrs_by_s)))
    std_cols    = ['E1_sc','E2_sc','E3_sc','E4_sc','E5_sc']
    pillar_keys = ['p_gov','p_str','p_ris','p_met']
    leap_keys   = ['leap_locate','leap_evaluate','leap_assess','leap_prepare']
    ct_keys     = ['ct_com','ct_spe','ct_enf']

    deep_rows = []
    for s in all_sectors:
        tr = tnfd_by_s.get(s, [])
        er = esrs_by_s.get(s, [])
        if not tr and not er: continue
        deep = dict(sector=s, n_tnfd=len(tr), n_esrs=len(er))
        for qi in range(1,15):
            v = [r.get(f'q{qi}') for r in tr if f'q{qi}' in r]
            deep[f'q{qi}_mean'] = mean(v)
        for k in pillar_keys:
            deep[k] = mean([r[k] for r in tr if k in r])
        for k in leap_keys:
            deep[k] = mean([r[k] for r in tr if k in r])
        for k in ct_keys:
            deep[k] = mean([r[k] for r in tr if k in r])
        deep['tnfd_avg'] = mean([r['avg_score'] for r in tr])
        for k in std_cols:
            deep[k] = mean([r[k] for r in er if k in r])
        deep['esrs_avg'] = mean([r['total_sc'] for r in er])
        deep['dm_sc']    = mean([r['dm_sc']    for r in er])
        deep_rows.append(deep)
        print(f"  {s:30s} | TNFD n={len(tr):3d} avg={deep['tnfd_avg']:.2f} | "
              f"ESRS n={len(er):3d} E4={deep['E4_sc']:.2f}")

    with open(os.path.join(BASE_DIR,'sector_deep.csv'),'w',newline='',encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(deep_rows[0].keys()))
        w.writeheader(); w.writerows(deep_rows)
    print("Written: sector_deep.csv")

    # ── 4. Country summaries ─────────────────────────────────────────────────
    print("\n"+"="*60); print("Computing country summaries …"); print("="*60)
    tnfd_by_c = defaultdict(list)
    esrs_by_c = defaultdict(list)
    for r in tnfd_rows: tnfd_by_c[r['country']].append(r)
    for r in esrs_rows: esrs_by_c[r['country']].append(r)

    all_countries = sorted(set(list(tnfd_by_c)+list(esrs_by_c)))
    country_rows = []
    for c in all_countries:
        tr = tnfd_by_c.get(c, [])
        er = esrs_by_c.get(c, [])
        if len(tr) < 2 and len(er) < 2: continue   # skip singletons
        row = dict(country=c, n_tnfd=len(tr), n_esrs=len(er))
        row['tnfd_avg']    = mean([r['avg_score']  for r in tr])
        row['tnfd_sd']     = stdev([r['avg_score'] for r in tr])
        row['ct_com']      = mean([r['ct_com']  for r in tr])
        row['ct_spe']      = mean([r['ct_spe']  for r in tr])
        row['ct_enf']      = mean([r['ct_enf']  for r in tr])
        row['leap_locate'] = mean([r['leap_locate']  for r in tr])
        row['leap_prepare']= mean([r['leap_prepare'] for r in tr])
        row['p_gov']       = mean([r['p_gov'] for r in tr])
        row['p_str']       = mean([r['p_str'] for r in tr])
        row['p_ris']       = mean([r['p_ris'] for r in tr])
        row['p_met']       = mean([r['p_met'] for r in tr])
        for k in std_cols:
            row[k] = mean([r[k] for r in er if k in r])
        row['esrs_avg'] = mean([r['total_sc'] for r in er])
        row['esrs_sd']  = stdev([r['total_sc'] for r in er])
        row['E4_sc']    = mean([r['E4_sc'] for r in er if 'E4_sc' in r])
        row['dm_sc']    = mean([r['dm_sc']  for r in er if 'dm_sc' in r])
        country_rows.append(row)
        print(f"  {c:20s} | TNFD n={len(tr):3d} avg={row['tnfd_avg']:.2f} | "
              f"ESRS n={len(er):3d} E4={row['E4_sc']:.2f}")

    with open(os.path.join(BASE_DIR,'country_summary.csv'),'w',newline='',encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(country_rows[0].keys()))
        w.writeheader(); w.writerows(country_rows)
    print("Written: country_summary.csv")

    # ── 5. Dual-reporter premium ─────────────────────────────────────────────
    print("\n"+"="*60); print("Computing dual-reporter premium …"); print("="*60)
    tnfd_ids = {r['company_id']: r for r in tnfd_rows}
    esrs_ids = {r['company']: r   for r in esrs_rows}

    dual_ids   = set(tnfd_ids) & set(esrs_ids)
    single_tnfd = set(tnfd_ids) - dual_ids
    single_esrs = set(esrs_ids) - dual_ids

    dual_tnfd_scores  = [tnfd_ids[cid]['avg_score']  for cid in dual_ids]
    single_tnfd_scores= [tnfd_ids[cid]['avg_score']  for cid in single_tnfd]
    dual_esrs_scores  = [esrs_ids[cid]['total_sc']   for cid in dual_ids]
    single_esrs_scores= [esrs_ids[cid]['total_sc']   for cid in single_esrs]

    dual_E4 = [esrs_ids[cid]['E4_sc'] for cid in dual_ids   if 'E4_sc' in esrs_ids[cid]]
    sing_E4 = [esrs_ids[cid]['E4_sc'] for cid in single_esrs if 'E4_sc' in esrs_ids[cid]]

    dual_rows = []
    for cid in sorted(dual_ids):
        tr = tnfd_ids[cid]; er = esrs_ids[cid]
        dual_rows.append(dict(
            company_id   = cid,
            sector       = tr['sector'],
            country      = tr['country'],
            tnfd_score   = tr['avg_score'],
            esrs_score   = er['total_sc'],
            E4_sc        = er.get('E4_sc', 0),
            ct_com       = tr['ct_com'],
            ct_spe       = tr['ct_spe'],
            ct_enf       = tr['ct_enf'],
            leap_locate  = tr['leap_locate'],
            leap_prepare = tr['leap_prepare'],
            is_dual      = 1,
        ))

    premium_stats = {
        'n_dual':                len(dual_ids),
        'n_single_tnfd':         len(single_tnfd),
        'n_single_esrs':         len(single_esrs),
        'dual_tnfd_mean':        mean(dual_tnfd_scores),
        'single_tnfd_mean':      mean(single_tnfd_scores),
        'tnfd_premium':          round(mean(dual_tnfd_scores) - mean(single_tnfd_scores), 3),
        'tnfd_premium_d':        cohens_d(dual_tnfd_scores, single_tnfd_scores),
        'dual_esrs_mean':        mean(dual_esrs_scores),
        'single_esrs_mean':      mean(single_esrs_scores),
        'esrs_premium':          round(mean(dual_esrs_scores) - mean(single_esrs_scores), 3),
        'esrs_premium_d':        cohens_d(dual_esrs_scores, single_esrs_scores),
        'dual_E4_mean':          mean(dual_E4),
        'single_E4_mean':        mean(sing_E4),
        'E4_premium':            round(mean(dual_E4) - mean(sing_E4), 3),
    }
    print(f"  Dual reporters: {premium_stats['n_dual']} companies")
    print(f"  TNFD premium:   {premium_stats['tnfd_premium']:+.3f} (d={premium_stats['tnfd_premium_d']:.2f})")
    print(f"  ESRS premium:   {premium_stats['esrs_premium']:+.3f} (d={premium_stats['esrs_premium_d']:.2f})")
    print(f"  E4 premium:     {premium_stats['E4_premium']:+.3f}")

    with open(os.path.join(BASE_DIR,'dual_reporters.csv'),'w',newline='',encoding='utf-8') as f:
        if dual_rows:
            w = csv.DictWriter(f, fieldnames=list(dual_rows[0].keys()))
            w.writeheader(); w.writerows(dual_rows)
    print("Written: dual_reporters.csv")

    # ── 6. EFRAG simplification simulation ───────────────────────────────────
    print("\n"+"="*60); print("Running EFRAG simplification simulation …"); print("="*60)
    efrag_rows = []
    for r in esrs_rows:
        sim = dict(company=r['company'], sector=r['sector'], country=r['country'])
        for std, ret in EFRAG_RETENTION.items():
            sim[f'{std}_current']  = r.get(f'{std}_sc', 0)
            sim[f'{std}_simulated']= round(r.get(f'{std}_sc', 0) * ret, 3)
            sim[f'{std}_lost']     = round(r.get(f'{std}_sc', 0) * (1-ret), 3)
        sim['total_current']   = r.get('total_sc', 0)
        sim['total_simulated'] = round(mean([sim[f'{s}_simulated'] for s in 'E1 E2 E3 E4 E5'.split()]), 3)
        sim['total_lost']      = round(sim['total_current'] - sim['total_simulated'], 3)
        sim['pct_lost']        = round(sim['total_lost'] / sim['total_current'] * 100
                                       if sim['total_current'] > 0 else 0, 1)
        efrag_rows.append(sim)

    current_scores  = [r['total_current']   for r in efrag_rows]
    sim_scores      = [r['total_simulated'] for r in efrag_rows]
    lost_scores     = [r['total_lost']      for r in efrag_rows]
    e4_current      = [r['E4_current']      for r in efrag_rows]
    e4_sim          = [r['E4_simulated']    for r in efrag_rows]

    efrag_stats = {
        'n_companies':       len(efrag_rows),
        'current_mean':      mean(current_scores),
        'simulated_mean':    mean(sim_scores),
        'mean_info_loss':    mean(lost_scores),
        'pct_info_loss':     round(mean(lost_scores)/mean(current_scores)*100
                                   if mean(current_scores) > 0 else 0, 1),
        'E4_current_mean':   mean(e4_current),
        'E4_simulated_mean': mean(e4_sim),
        'E4_pct_loss':       78.0,
        'E1_pct_loss':       57.0,
        'E2_pct_loss':       56.0,
        'E3_pct_loss':       56.0,
        'E5_pct_loss':       57.0,
    }

    # Sector-level simulation
    sim_by_sector = defaultdict(list)
    for r in efrag_rows: sim_by_sector[r['sector']].append(r)
    efrag_sector = {}
    for s, rs in sim_by_sector.items():
        efrag_sector[s] = {
            'n': len(rs),
            'current':   mean([r['total_current']   for r in rs]),
            'simulated': mean([r['total_simulated'] for r in rs]),
            'lost':      mean([r['total_lost']      for r in rs]),
            'E4_current':    mean([r['E4_current']    for r in rs]),
            'E4_simulated':  mean([r['E4_simulated']  for r in rs]),
        }

    # Country-level simulation
    sim_by_country = defaultdict(list)
    for r in efrag_rows: sim_by_country[r['country']].append(r)
    efrag_country = {}
    for c, rs in sim_by_country.items():
        if len(rs) < 2: continue
        efrag_country[c] = {
            'n': len(rs),
            'current':   mean([r['total_current']   for r in rs]),
            'simulated': mean([r['total_simulated'] for r in rs]),
            'E4_current':    mean([r['E4_current']    for r in rs]),
            'E4_simulated':  mean([r['E4_simulated']  for r in rs]),
        }

    with open(os.path.join(BASE_DIR,'efrag_sim.csv'),'w',newline='',encoding='utf-8') as f:
        if efrag_rows:
            w = csv.DictWriter(f, fieldnames=list(efrag_rows[0].keys()))
            w.writeheader(); w.writerows(efrag_rows)
    print(f"  Mean info loss: {efrag_stats['mean_info_loss']:.3f} pts "
          f"({efrag_stats['pct_info_loss']:.1f}%) of ESRS evidence depth")
    print(f"  E4 simulated mean: {efrag_stats['E4_simulated_mean']:.3f} "
          f"(from {efrag_stats['E4_current_mean']:.3f})")
    print("Written: efrag_sim.csv")

    # ── 7. figure_data.json ──────────────────────────────────────────────────
    print("\n"+"="*60); print("Building figure_data.json …"); print("="*60)
    sig = [r for r in deep_rows if r['n_tnfd'] >= 5 or r['n_esrs'] >= 5]
    sig_sorted = sorted(sig, key=lambda x: x['n_tnfd']+x['n_esrs'], reverse=True)

    def gm(rows, key):
        v = [r[key] for r in rows if key in r]
        return mean(v)

    def esrs_ct(er, dim):
        if dim == 'com':  v = [(r['E4_sc']+r['E1_sc'])/2 for r in er]
        elif dim == 'spe':v = [(r['E2_sc']+r['E3_sc'])/2 for r in er]
        else:             v = [r['dm_sc'] for r in er]
        return mean(v)

    # Figures 1–9 (same as v2)
    fig1 = {
        'TNFD': {k: gm(tnfd_rows, f'ct_{k[:3].lower()}') for k in ['Commitment','Specificity','Enforceability']},
        'ESRS': {'Commitment':    esrs_ct(esrs_rows,'com'),
                 'Specificity':   esrs_ct(esrs_rows,'spe'),
                 'Enforceability':esrs_ct(esrs_rows,'enf')},
        'n_tnfd': len(tnfd_rows), 'n_esrs': len(esrs_rows),
    }
    fig3 = {k: gm(tnfd_rows, f'leap_{k.lower()}')
            for k in ['Locate','Evaluate','Assess','Prepare']}
    fig4 = {s: gm(esrs_rows, f'{s}_sc') for s in 'E1 E2 E3 E4 E5'.split()}

    top10 = sig_sorted[:10]
    fig5  = {
        'sectors':     [r['sector'] for r in top10],
        'tnfd_scores': [r['tnfd_avg'] for r in top10],
        'esrs_scores': [r['esrs_avg'] for r in top10],
        'n_tnfd':      [r['n_tnfd'] for r in top10],
        'n_esrs':      [r['n_esrs'] for r in top10],
    }
    pillar_labels = {'p_gov':'Governance','p_str':'Strategy',
                     'p_ris':'Risk & Impact','p_met':'Metrics & Targets'}
    fig7 = {
        'sectors': [r['sector'] for r in sig_sorted if r['n_tnfd'] >= 5],
        'pillars': list(pillar_labels.values()),
        'data':    [[r[k] for k in pillar_labels] for r in sig_sorted if r['n_tnfd'] >= 5],
        'n_tnfd':  [r['n_tnfd'] for r in sig_sorted if r['n_tnfd'] >= 5],
    }
    esrs_sig = [r for r in sig_sorted if r['n_esrs'] >= 5]
    fig8 = {
        'sectors': [r['sector'] for r in esrs_sig],
        'E1': [r['E1_sc'] for r in esrs_sig], 'E2': [r['E2_sc'] for r in esrs_sig],
        'E3': [r['E3_sc'] for r in esrs_sig], 'E4': [r['E4_sc'] for r in esrs_sig],
        'E5': [r['E5_sc'] for r in esrs_sig], 'n_esrs': [r['n_esrs'] for r in esrs_sig],
    }
    ct_sig = sorted([r for r in sig_sorted if r['n_tnfd'] >= 8],
                    key=lambda x: x['tnfd_avg'], reverse=True)[:6]
    fig9 = {
        'sectors':        [r['sector'] for r in ct_sig],
        'Commitment':     [r['ct_com'] for r in ct_sig],
        'Specificity':    [r['ct_spe'] for r in ct_sig],
        'Enforceability': [r['ct_enf'] for r in ct_sig],
        'Locate':         [r['leap_locate'] for r in ct_sig],
        'Prepare':        [r['leap_prepare'] for r in ct_sig],
    }

    # ── Fig 10: Country heatmap (TNFD avg + E4 score) ───────────────────────
    # Keep countries with ≥ 3 TNFD companies for meaningful stats
    country_sig = [r for r in country_rows if r['n_tnfd'] >= 3]
    country_sig_sorted = sorted(country_sig, key=lambda x: x['tnfd_avg'], reverse=True)
    fig10 = {
        'countries':    [r['country']    for r in country_sig_sorted],
        'tnfd_avg':     [r['tnfd_avg']   for r in country_sig_sorted],
        'tnfd_sd':      [r['tnfd_sd']    for r in country_sig_sorted],
        'esrs_E4':      [r['E4_sc']      for r in country_sig_sorted],
        'esrs_avg':     [r['esrs_avg']   for r in country_sig_sorted],
        'n_tnfd':       [r['n_tnfd']     for r in country_sig_sorted],
        'n_esrs':       [r['n_esrs']     for r in country_sig_sorted],
        'ct_com':       [r['ct_com']     for r in country_sig_sorted],
        'ct_spe':       [r['ct_spe']     for r in country_sig_sorted],
        'ct_enf':       [r['ct_enf']     for r in country_sig_sorted],
        'leap_locate':  [r['leap_locate'] for r in country_sig_sorted],
    }

    # ── Fig 11: Dual-reporter premium (grouped bar) ──────────────────────────
    # Compare dual vs single-framework reporters across 5 metrics
    dual_ct_com   = mean([tnfd_ids[c]['ct_com']      for c in dual_ids])
    dual_ct_spe   = mean([tnfd_ids[c]['ct_spe']      for c in dual_ids])
    dual_ct_enf   = mean([tnfd_ids[c]['ct_enf']      for c in dual_ids])
    dual_locate   = mean([tnfd_ids[c]['leap_locate']  for c in dual_ids])
    dual_prepare  = mean([tnfd_ids[c]['leap_prepare'] for c in dual_ids])
    sing_ct_com   = mean([tnfd_ids[c]['ct_com']      for c in single_tnfd])
    sing_ct_spe   = mean([tnfd_ids[c]['ct_spe']      for c in single_tnfd])
    sing_ct_enf   = mean([tnfd_ids[c]['ct_enf']      for c in single_tnfd])
    sing_locate   = mean([tnfd_ids[c]['leap_locate']  for c in single_tnfd])
    sing_prepare  = mean([tnfd_ids[c]['leap_prepare'] for c in single_tnfd])

    fig11 = {
        'metrics':          ['Commitment','Specificity','Enforceability','Locate','Prepare'],
        'dual_scores':      [dual_ct_com, dual_ct_spe, dual_ct_enf, dual_locate, dual_prepare],
        'single_scores':    [sing_ct_com, sing_ct_spe, sing_ct_enf, sing_locate, sing_prepare],
        'dual_esrs':        mean(dual_esrs_scores),
        'single_esrs':      mean(single_esrs_scores),
        'dual_E4':          mean(dual_E4),
        'single_E4':        mean(sing_E4),
        'n_dual':           len(dual_ids),
        'n_single_tnfd':    len(single_tnfd),
        'n_single_esrs':    len(single_esrs),
        'premium_stats':    premium_stats,
        # sector breakdown of duals
        'dual_sectors':     {s: sum(1 for r in dual_rows if r['sector']==s)
                             for s in set(r['sector'] for r in dual_rows)},
    }

    # ── Fig 12: EFRAG simulation — before vs after by sector ─────────────────
    sim_sectors = sorted(efrag_sector.keys(),
                         key=lambda s: efrag_sector[s]['current'], reverse=True)
    # Keep only sectors with n >= 3
    sim_sectors = [s for s in sim_sectors if efrag_sector[s]['n'] >= 3]
    fig12 = {
        'sectors':           sim_sectors,
        'current_total':     [efrag_sector[s]['current']     for s in sim_sectors],
        'simulated_total':   [efrag_sector[s]['simulated']   for s in sim_sectors],
        'current_E4':        [efrag_sector[s]['E4_current']  for s in sim_sectors],
        'simulated_E4':      [efrag_sector[s]['E4_simulated']for s in sim_sectors],
        'n':                 [efrag_sector[s]['n']           for s in sim_sectors],
        'global_current':    efrag_stats['current_mean'],
        'global_simulated':  efrag_stats['simulated_mean'],
        'global_E4_current': efrag_stats['E4_current_mean'],
        'global_E4_sim':     efrag_stats['E4_simulated_mean'],
        'retention_rates':   EFRAG_RETENTION,
        'efrag_stats':       efrag_stats,
        # Country-level for inset
        'country_current':   {c: v['E4_current']   for c,v in efrag_country.items()},
        'country_simulated': {c: v['E4_simulated']  for c,v in efrag_country.items()},
    }

    fig6_simp = {
        'standards': ['E1','E2','E3','E4','E5'],
        'before':    [140, 84, 68, 157, 58],
        'after':     [60,  37, 30,  35, 25],
        'reduction_pct': [57, 56, 56, 78, 57],
        'avg_esrs_E4_score': gm(esrs_rows, 'E4_sc'),
    }
    pillar_avgs = {k: gm(tnfd_rows, f'p_{k.lower()[:3]}')
                   for k in ['Governance','Strategy','Risk & Impact Mgmt','Metrics & Targets']}

    figure_data = {
        'fig1_cheaptalk':       fig1,
        'fig2_sentiment':       {},
        'fig3_leap':            fig3,
        'fig4_esrs_compliance': fig4,
        'fig4_labels': {'E1':'E1 Climate Change','E2':'E2 Pollution',
                        'E3':'E3 Water & Marine','E4':'E4 Biodiversity',
                        'E5':'E5 Resource Use'},
        'fig5_sector':          fig5,
        'fig6_simplification':  fig6_simp,
        'fig7_sector_heatmap':  fig7,
        'fig8_esrs_sector':     fig8,
        'fig9_sector_radar':    fig9,
        'fig10_country':        fig10,
        'fig11_dual_reporter':  fig11,
        'fig12_efrag_sim':      fig12,
        'summary': {
            'n_tnfd_companies':  len(tnfd_rows),
            'n_esrs_companies':  len(esrs_rows),
            'tnfd_global_avg':   gm(tnfd_rows, 'avg_score'),
            'esrs_global_avg':   gm(esrs_rows, 'total_sc'),
            'tnfd_pillars':      pillar_avgs,
            'dual_reporter':     premium_stats,
            'efrag_simulation':  efrag_stats,
            'sector_breakdown':  {r['sector']: {'n_tnfd': r['n_tnfd'], 'n_esrs': r['n_esrs'],
                                                'tnfd_avg': r['tnfd_avg'], 'esrs_E4': r['E4_sc']}
                                  for r in deep_rows},
            'country_breakdown': {r['country']: {'n_tnfd': r['n_tnfd'], 'n_esrs': r['n_esrs'],
                                                  'tnfd_avg': r['tnfd_avg'], 'E4': r['E4_sc']}
                                  for r in country_rows},
        }
    }

    with open(os.path.join(BASE_DIR,'figure_data.json'),'w',encoding='utf-8') as f:
        json.dump(figure_data, f, indent=2)
    print("Written: figure_data.json")

    # ── 8. Print key stats ───────────────────────────────────────────────────
    print("\n"+"="*60); print("KEY STATISTICS"); print("="*60)
    s = figure_data['summary']
    print(f"  TNFD companies : {s['n_tnfd_companies']}")
    print(f"  ESRS companies : {s['n_esrs_companies']}")
    print(f"  TNFD global avg: {s['tnfd_global_avg']:.2f}/10")
    print(f"  ESRS global avg: {s['esrs_global_avg']:.2f}/10")
    pr = s['dual_reporter']
    print(f"\n  Dual-reporter premium:")
    print(f"    n_dual={pr['n_dual']}, TNFD premium={pr['tnfd_premium']:+.3f} "
          f"(d={pr['tnfd_premium_d']:.2f})")
    print(f"    ESRS premium={pr['esrs_premium']:+.3f} (d={pr['esrs_premium_d']:.2f})")
    ef = s['efrag_simulation']
    print(f"\n  EFRAG simulation:")
    print(f"    Current ESRS mean={ef['current_mean']:.3f}, "
          f"Simulated={ef['simulated_mean']:.3f}, "
          f"Loss={ef['pct_info_loss']:.1f}%")
    print(f"    E4: {ef['E4_current_mean']:.3f} → {ef['E4_simulated_mean']:.3f} "
          f"(-78%)")
    print("\n  Top countries by TNFD score:")
    for r in sorted(country_rows, key=lambda x: x['tnfd_avg'], reverse=True)[:8]:
        print(f"    {r['country']:20s} n={r['n_tnfd']:3d} avg={r['tnfd_avg']:.2f} "
              f"E4={r['E4_sc']:.2f}")
    print("\nDone.")

if __name__ == '__main__':
    main()
