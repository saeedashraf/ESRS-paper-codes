"""
classification_table.py -- writes out/company_classification.csv, the company
table behind every country, jurisdiction and sector statistic.

Columns
  company_id          index-constituent identifier used throughout the panel
  name_in_own_report  the company name as printed in the company's own
                      TNFD-aligned report: taken from the most recent TNFD
                      document that is NOT listed in document_flags.py and NOT
                      in NOT_OWN_REPORT below, preferring a name that shares a
                      word with company_id; blank when no such document exists
                      (e.g. ESRS-only companies, or every TNFD document flagged)
  country, country_code, jurisdiction, sector, sector_detail
                      from company_overrides.py (country = operational
                      headquarters; jurisdiction EU / EEA / CH / UK / Other)
  source              where the country came from: "STOXX file" (headquarters
                      column of the STOXX Europe 600 company file),
                      "corrected (file: X)" (file entry replaced), or
                      "added (not in STOXX file)"; kept from the previous build
  panel_years         framework-years in which the company is observed
                      (E = ESRS, T = TNFD); kept from the previous build

Usage: python3 classification_table.py <tool_dir>   (Stoxx-600-Comparison-tool-main)
"""
import csv, glob, html, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from company_overrides import lookup, COUNTRY, SECTOR9, SECTOR_DETAIL, jurisdiction
from document_flags import flagged

# TNFD documents that are not the constituent's own report but are not (yet)
# in document_flags.py; listed in DECISIONS.md for the authors' decision.
NOT_OWN_REPORT = {('DAIMLER', '2024'), ('TERNA', '2023'), ('SCHINDLER P', '2023'),
                  ('ROCHE HLDG P', '2023'), ('ROCHE HLDG P', '2024'), ('SCOR', '2024'),
                  ('SCOR', '2025'), ('OCADO', '2023'), ('OCADO', '2024'),
                  ('LVMH MOET HENNESSY', '2023'), ('REPSOL', '2024'), ('VOESTALPINE', '2024'),
                  ('BANK OF IRELAND', '2024'), ('RUBIS', '2023'), ('BELLWAY', '2024'),
                  ('NN GROUP', '2024')}
# country source after the A6 spot-check (28 Oct 2026)
SOURCE_FIX = {'HISCOX': 'corrected (file: United Kingdom)', 'INDIVIOR': 'STOXX file'}
LEGAL = {'GRP', 'GROUP', 'HLDG', 'HOLDING', 'HOLDINGS', 'PLC', 'AG', 'SA', 'NV', 'AB', 'ASA', 'OYJ',
         'SE', 'SPA', 'PREF', 'THE', 'AND', 'INTL', 'INTERNATIONAL', 'CO', 'INC', 'LTD', 'BEARER', 'SDR'}
norm = lambda s: ' '.join(s.upper().split())
words = lambda s: {t for t in re.split(r'[^A-Z0-9]+', s.upper()) if len(t) >= 3 and t not in LEGAL}

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out', 'company_classification.csv')
TOOL = os.path.expanduser(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, '..', '..', 'Stoxx-600-Comparison-tool-main')

names = {}
for f in glob.glob(os.path.join(TOOL, 'TNFD', 'xml_outputs_*', '*.xml')):
    cid, yr = os.path.basename(f)[:-4].rsplit('_', 1)
    if flagged('TNFD', yr, cid) or (norm(cid), yr) in NOT_OWN_REPORT:
        continue
    t = open(f, encoding='utf-8', errors='ignore').read(20000)
    m = re.search(r'<company_name>([^<]*)', t)
    nm = html.unescape(m[1].strip()) if m else ''
    if nm and nm.upper() not in ('N.A.', 'N/A', 'NA'):
        names.setdefault(norm(cid), []).append((yr, nm))

rows = list(csv.DictReader(open(OUT, encoding='utf-8')))
old_name = 'name_in_reports' if 'name_in_reports' in rows[0] else 'name_in_own_report'
fields = ['company_id', 'name_in_own_report', 'country', 'country_code', 'jurisdiction', 'sector',
          'sector_detail', 'source', 'panel_years']
out = []
for r in rows:
    k = norm(r['company_id']); cc, sec = lookup(r['company_id'])
    cands = [n for _, n in sorted(names.get(k, []), reverse=True)]
    match = [n for n in cands if words(n) & words(k)]
    out.append(dict(company_id=r['company_id'], name_in_own_report=(match or cands or [''])[0],
                    country=COUNTRY[cc], country_code=cc, jurisdiction=jurisdiction(cc),
                    sector=SECTOR9[sec], sector_detail=SECTOR_DETAIL[sec],
                    source=SOURCE_FIX.get(k, r['source']), panel_years=r['panel_years']))
with open(OUT, 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(out)
print(f'wrote {OUT}: {len(out)} companies, {sum(1 for r in out if r["name_in_own_report"])} with a name')
