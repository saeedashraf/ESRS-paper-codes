"""
schedule.py -- datapoint schedule used in the information-loss projection
(Table 7, section 4.4, supplementary S2.6 and S2.8). Imported by build_panel.py,
country_sector.py and make_figures_rev1.py, so all three use the same rates.

Counts are mandatory ("shall") datapoints from EFRAG's draft list of datapoints
for the adopted act (Revised ESRS, Commission Delegated Act of 3 July 2026,
Delegated Regulation (EU) 2026/1563; EFRAG Secretariat supporting material,
version 28 August 2026, "Statistics" sheet), excluding the references to the
general disclosure requirements of ESRS 2 (GDR-P, GDR-A, GDR-T, GDR-M), as in
EFRAG's own statistics. Columns: Set 1 (Delegated Act of July 2023), EFRAG
technical advice (December 2025), adopted act (July 2026).

Primary schedule (decided 30 Oct 2026): the adopted act. The EFRAG-advice rates
are kept as a sensitivity; the rates of the submitted version, which have no
traceable source, are kept for reference only.

PREF: preferential-retention evidence shares from pref_concentration.py (mean
share of a company's E1 evidence held by its best-covered q of evidenced
datapoints, q = the retention rate; 302 FY2023 reports).
"""
COUNTS = {'E1': (187, 85, 84), 'E2': (44, 16, 17), 'E3': (27, 8, 8), 'E4': (54, 12, 9), 'E5': (42, 15, 15)}
COUNTS_ALL_ESRS = (783, 314, 292)

# primary: adopted act (Delegated Regulation (EU) 2026/1563)
RET = {s: c[2] / c[0] for s, c in COUNTS.items()}
PREF = {'E1': 0.833, 'E2': 0.792, 'E3': 0.717, 'E4': 0.552, 'E5': 0.770}

# sensitivity: EFRAG technical advice, December 2025
RET_ADVICE = {s: c[1] / c[0] for s, c in COUNTS.items()}
PREF_ADVICE = {'E1': 0.835, 'E2': 0.774, 'E3': 0.717, 'E4': 0.633, 'E5': 0.770}

# reference only: rates used in the submitted version (no traceable source)
# RET_SUBMITTED = {'E1': 0.43, 'E2': 0.44, 'E3': 0.44, 'E4': 0.22, 'E5': 0.43}
# PREF_SUBMITTED = {'E1': 0.82, 'E2': 0.83, 'E3': 0.83, 'E4': 0.633, 'E5': 0.82}
