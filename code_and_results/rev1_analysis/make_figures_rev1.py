"""
make_figures_rev1.py -- regenerates every country- and sector-dependent figure
of the revised manuscript from one dataset:
  out/esrs_all.csv, out/tnfd_all.csv   (build_panel.py)
  company_overrides.py                 (country and sector of each company)

Writes to <images_dir> (default ../images) under new names, leaving the
submitted figures untouched:
  rev1_fig1_adoption_trends.jpg   main figure 1 (panel D: all-reporter and conditional series)
  rev1_fig2_e4_2023.jpg           main figure 2 (E4 by country and sector)
  rev1_fig3_efrag_sim.jpg         main figure 3 (projection by standard and sector)
  rev1_figS1_country_heatmap.jpg  S1
  rev1_figS2_country_trends.jpg   S2
  rev1_figS3_e1e2_country.jpg     S3
  rev1_figS4_sector_trends.jpg    S4
  rev1_figS5_sector_heatmap.jpg   S5
  rev1_figS6_yoy_movers.jpg       S6 (largest year-on-year TNFD score changes)
  rev1_figS7_pillar_trends.jpg    S7 (pillar means with +/-1 SD bands and Locate Q7)
  rev1_figS8_tnfd_question_heatmap.jpg  S8
  rev1_figS9_esrs_company_heatmap.jpg   S9

Usage: python3 make_figures_rev1.py [out_dir] [images_dir]
"""
import csv, os, sys
from collections import defaultdict
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from company_overrides import lookup, COUNTRY, SECTOR9  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'out')
IMG = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, '..', 'images')
os.makedirs(IMG, exist_ok=True)

NAVY, TEAL, ORANGE, RED, GREY = '#1f3a68', '#0a8290', '#d4880f', '#d9503f', '#b8b8b8'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.grid': True, 'grid.color': '#e4e4e4',
                     'grid.linewidth': 0.8, 'axes.axisbelow': True, 'savefig.dpi': 300,
                     'savefig.bbox': 'tight', 'savefig.pad_inches': 0.15})
YEARS = ['2023', '2024', '2025']
SECTORS = ['Financials', 'Industrials', 'Consumer Goods', 'Materials', 'Healthcare', 'Technology',
           'Real Estate', 'Energy', 'Automotive', 'Other']
SECTOR_COL = dict(zip(SECTORS, ['#1f3a68', '#0a8290', '#d4880f', '#7b5ea7', '#d9503f', '#3c9a5f',
                                '#a0522d', '#555555', '#e377c2', '#9aa5b1']))
from schedule import RET, PREF      # noqa: E402  (adopted-act schedule, Table 7)
cap = lambda e: min(e / 100, 1)
mean = lambda v: float(np.mean(v)) if len(v) else np.nan


def save(fig, name):
    p = os.path.join(IMG, name)
    fig.savefig(p, format='jpeg', pil_kwargs={'quality': 92}, facecolor='white')
    plt.close(fig)
    print('wrote', p)


# ---------------------------------------------------------------- data
E = list(csv.DictReader(open(os.path.join(OUT, 'esrs_all.csv'))))
T = list(csv.DictReader(open(os.path.join(OUT, 'tnfd_all.csv'))))
for r in E + T:
    cc, sec = lookup(r['company_id'])
    r['ctry'], r['sec'] = COUNTRY[cc], SECTOR9[sec]
for r in E:
    for k in ['E1', 'E2', 'E3', 'E4', 'E5']:
        r[k] = int(r[k])
    r['comp'] = float(r['esrs_e1e2']); r['E1n'] = cap(r['E1']); r['E2n'] = cap(r['E2'])
for r in T:
    r['avg'] = float(r['avg'])
    for i in range(1, 15):
        r[f'q{i}'] = float(r[f'q{i}']) if r[f'q{i}'] not in ('', 'None') else np.nan
by = lambda rows, y: [r for r in rows if r['year'] == y]


# ---------------------------------------------------------------- Figure 1
def fig1():
    fig, ax = plt.subplots(2, 2, figsize=(13, 9))
    x = np.arange(3); w = 0.27
    nt = [len(by(T, y)) for y in YEARS]; ne = [len(by(E, y)) for y in YEARS]
    nd = [len({r['company_id'] for r in by(T, y)} & {r['company_id'] for r in by(E, y)}) for y in YEARS]
    a = ax[0, 0]
    for k, (v, c, l) in enumerate([(nt, NAVY, 'TNFD'), (ne, TEAL, 'ESRS'), (nd, RED, 'Dual')]):
        b = a.bar(x + (k - 1) * w, v, w, color=c, label=l)
        a.bar_label(b, fontsize=8, padding=2)
    a.set_xticks(x, ['FY2023', 'FY2024', 'FY2025\n(partial)']); a.set_ylabel('Number of companies')
    a.set_title('(A) Reporter counts by year'); a.legend(frameon=True); a.set_ylim(0, 520)
    a = ax[0, 1]
    seen_t, seen_e, newt, newe = set(), set(), [], []
    for y in YEARS:
        ct = {r['company_id'] for r in by(T, y)}; ce = {r['company_id'] for r in by(E, y)}
        newt.append(len(ct - seen_t)); newe.append(len(ce - seen_e)); seen_t |= ct; seen_e |= ce
    x2 = np.arange(2)
    b1 = a.bar(x2 - 0.18, newt[1:], 0.36, color=NAVY, label='New TNFD')
    b2 = a.bar(x2 + 0.18, newe[1:], 0.36, color=TEAL, label='New ESRS')
    a.bar_label(b1, fontsize=8, padding=2); a.bar_label(b2, fontsize=8, padding=2)
    a.set_xticks(x2, ['FY2024', 'FY2025 (partial)']); a.set_ylabel('First-time reporters')
    a.set_title('(B) New reporters'); a.legend()
    a = ax[1, 0]
    v = [mean([r['avg'] for r in by(T, y)]) for y in YEARS]
    a.plot(x, v, '-o', color=NAVY, lw=2.5, ms=8)
    for xi, vi in zip(x, v):
        a.annotate(f'{vi:.3f}', (xi, vi), textcoords='offset points', xytext=(0, 9), ha='center', color=NAVY)
    a.set_ylim(0.50, 0.70); a.set_xticks(x, ['FY2023', 'FY2024', 'FY2025\n(partial)'])
    a.set_ylabel('Mean TNFD score [0,1]'); a.set_title('(C) TNFD mean score')
    a = ax[1, 1]
    allm = [mean([r['comp'] for r in by(E, y)]) for y in YEARS]
    cond = [mean([r['comp'] for r in by(E, y) if r['E1'] + r['E2'] > 0]) for y in YEARS]
    a.plot(x, allm, '-s', color=TEAL, lw=2.5, ms=8, label='All reporters')
    a.plot(x, cond, '--o', color=ORANGE, lw=2, ms=7, label='Reporters with E1/E2 evidence')
    for xi, vi in zip(x, allm):
        a.annotate(f'{vi:.3f}', (xi, vi), textcoords='offset points', xytext=(0, -16), ha='center', color=TEAL)
    for xi, vi in zip(x, cond):
        a.annotate(f'{vi:.3f}', (xi, vi), textcoords='offset points', xytext=(0, 9), ha='center', color=ORANGE)
    share = [mean([r['E1'] + r['E2'] > 0 for r in by(E, y)]) for y in YEARS]
    for xi, s in zip(x, share):
        a.text(xi, 0.705, f'{100 * s:.1f}% with\nevidence', ha='center', fontsize=8, color='#555')
    a.set_ylim(0.68, 0.92); a.set_xticks(x, ['FY2023', 'FY2024', 'FY2025\n(partial)'])
    a.set_ylabel('Mean E1+E2 evidence depth [0,1]'); a.set_title('(D) ESRS E1+E2: all reporters vs. reporters with evidence')
    a.legend(loc='upper right', fontsize=8.5)
    fig.tight_layout()
    save(fig, 'rev1_fig1_adoption_trends.jpg')


# ---------------------------------------------------------------- Figure 2
def hbars(a, items, title, xlabel):
    items = sorted(items, key=lambda t: t[1])
    y = np.arange(len(items))
    cols = [TEAL if n >= 3 else GREY for _, _, n in items]
    a.barh(y, [m for _, m, _ in items], color=cols, height=0.68)
    for yi, (_, m, n) in zip(y, items):
        a.text(m + 0.01, yi, f'{m:.2f} (n={n})', va='center', fontsize=8.5)
    a.set_yticks(y, [k for k, _, _ in items]); a.set_xlim(0, 1.12); a.set_xlabel(xlabel); a.set_title(title)
    a.grid(axis='y', visible=False)


def fig2():
    e23 = by(E, '2023')
    def tab(key):
        g = defaultdict(list)
        for r in e23:
            if r['E4'] > 0:
                g[r[key]].append(cap(r['E4']))
        return [(k, mean(v), len(v)) for k, v in g.items()]
    fig, ax = plt.subplots(1, 2, figsize=(13, 6.2))
    hbars(ax[0], tab('ctry'), '(A) By country', 'Conditional E4 evidence depth [0,1]')
    hbars(ax[1], tab('sec'), '(B) By sector', 'Conditional E4 evidence depth [0,1]')
    fig.suptitle(f'ESRS E4 (biodiversity and ecosystems) evidence depth, FY2023, '
                 f'{sum(r["E4"] > 0 for r in by(E, "2023"))} reporters with E4 evidence\n'
                 'grey = fewer than three reporters', fontsize=11)
    fig.tight_layout()
    save(fig, 'rev1_fig2_e4_2023.jpg')


# ---------------------------------------------------------------- Figure 3
def fig3():
    e23 = by(E, '2023')
    fig, ax = plt.subplots(1, 2, figsize=(14, 5.4), gridspec_kw={'width_ratios': [1, 1.15]})
    a = ax[0]
    std = ['E1', 'E2', 'E3', 'E4', 'E5']
    lab = {'E1': 'Climate', 'E2': 'Pollution', 'E3': 'Water', 'E4': 'Biodiversity', 'E5': 'Resources'}
    cur = [mean([cap(r[s]) for r in e23 if r[s] > 0]) for s in std]
    ns = [sum(r[s] > 0 for r in e23) for s in std]
    pref = [c * PREF[s] for c, s in zip(cur, std)]; prop = [c * RET[s] for c, s in zip(cur, std)]
    x = np.arange(5); w = 0.27
    for k, (v, c, l) in enumerate([(cur, NAVY, 'Current (FY2023)'), (pref, ORANGE, 'Preferential retention'),
                                   (prop, RED, 'Proportional retention')]):
        b = a.bar(x + (k - 1) * w, v, w, color=c, label=l)
        a.bar_label(b, labels=[f'{vi:.2f}' for vi in v], fontsize=8, padding=2)
    a.set_xticks(x, [f'{s}\n{lab[s]}\n(n={n})' for s, n in zip(std, ns)]); a.set_ylim(0, 1.05)
    a.set_ylabel('Mean evidence depth [0,1]'); a.set_title('(a) Evidence depth by standard, reporters with evidence')
    a.legend(fontsize=9)
    a = ax[1]
    g = defaultdict(list)
    for r in e23:
        if r['E4'] > 0:
            g[r['sec']].append(cap(r['E4']))
    items = sorted([(k, mean(v), len(v)) for k, v in g.items() if len(v) >= 3], key=lambda t: t[1])
    y = np.arange(len(items)); h = 0.26
    a.barh(y + h, [m for _, m, _ in items], h, color=NAVY, label='Current (FY2023)')
    a.barh(y, [m * PREF['E4'] for _, m, _ in items], h, color=ORANGE, label='Preferential retention')
    a.barh(y - h, [m * RET['E4'] for _, m, _ in items], h, color=RED, label='Proportional retention')
    a.set_yticks(y, [f'{k} (n={n})' for k, _, n in items]); a.set_xlim(0, 0.8)
    a.set_xlabel('Mean E4 evidence depth [0,1]')
    a.set_title('(b) E4 evidence by sector, reporters with evidence (n ≥ 3)')
    a.legend(loc='lower right', fontsize=9); a.grid(axis='y', visible=False)
    fig.tight_layout()
    save(fig, 'rev1_fig3_efrag_sim.jpg')


# ---------------------------------------------------------------- S1 / S2 / S3 (countries)
def country_year(rows, val, mincount):
    g = defaultdict(lambda: defaultdict(list))
    for r in rows:
        g[r['ctry']][r['year']].append(r[val])
    keep = [c for c in g if max(len(g[c][y]) for y in YEARS) >= mincount]
    return g, keep


def figS1():
    g, keep = country_year(T, 'avg', 2)
    keep = sorted(keep, key=lambda c: -mean(g[c]['2024']) if len(g[c]['2024']) >= 2 else 0)
    M = np.array([[mean(g[c][y]) if len(g[c][y]) >= 2 else np.nan for y in YEARS] for c in keep])
    fig, a = plt.subplots(figsize=(7.5, 0.42 * len(keep) + 1.5))
    cmap = LinearSegmentedColormap.from_list('b', ['#f2f6fb', NAVY]); cmap.set_bad('#dddddd')
    im = a.imshow(np.ma.masked_invalid(M), cmap=cmap, vmin=0.45, vmax=0.72, aspect='auto')
    for i, c in enumerate(keep):
        for j, y in enumerate(YEARS):
            n = len(g[c][y])
            txt = f'{M[i, j]:.3f}\n(n={n})' if not np.isnan(M[i, j]) else (f'n={n}' if n else '')
            a.text(j, i, txt, ha='center', va='center', fontsize=7.5,
                   color='white' if not np.isnan(M[i, j]) and M[i, j] > 0.62 else '#222')
    a.set_xticks(range(3), ['FY2023', 'FY2024', 'FY2025 (partial)']); a.set_yticks(range(len(keep)), keep)
    a.grid(False); plt.colorbar(im, ax=a, label='Mean TNFD score [0,1]', shrink=0.7)
    a.set_title('Mean TNFD score by country and year\n(grey = fewer than two reporters)', fontsize=10)
    save(fig, 'rev1_figS1_country_heatmap.jpg')


def figS2():
    g, _ = country_year(T, 'avg', 3)
    keep = [c for c in g if len(g[c]['2023']) >= 3 and len(g[c]['2024']) >= 3]
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.5))
    a = ax[0]
    cols = plt.cm.tab20(np.linspace(0, 1, len(keep)))
    for c, col in zip(sorted(keep), cols):
        ys = [y for y in YEARS if len(g[c][y]) >= 3]
        a.plot([YEARS.index(y) for y in ys], [mean(g[c][y]) for y in ys], '-o', color=col, label=c, ms=4)
    a.set_xticks(range(3), ['FY2023', 'FY2024', 'FY2025\n(partial)']); a.set_ylabel('Mean TNFD score [0,1]')
    a.set_title('(A) Country trajectories (n ≥ 3 in a year)'); a.legend(fontsize=7, ncol=2)
    a = ax[1]
    d = sorted([(c, mean(g[c]['2024']) - mean(g[c]['2023'])) for c in keep], key=lambda t: t[1])
    a.barh(range(len(d)), [v for _, v in d], color=[TEAL if v >= 0 else RED for _, v in d])
    a.set_yticks(range(len(d)), [f'{c} ({len(g[c]["2023"])}/{len(g[c]["2024"])})' for c, _ in d])
    a.axvline(0, color='#333', ls='--', lw=1); a.set_xlabel('Change in mean TNFD score, FY2023→FY2024')
    a.set_title('(B) FY2023→FY2024 change (n FY2023/FY2024)'); a.grid(axis='y', visible=False)
    fig.tight_layout()
    save(fig, 'rev1_figS2_country_trends.jpg')


def figS3():
    g, _ = country_year(E, 'comp', 5)
    keep = sorted([c for c in g if len(g[c]['2024']) >= 5], key=lambda c: -mean(g[c]['2024']))
    fig, a = plt.subplots(figsize=(13, 5))
    x = np.arange(len(keep)); w = 0.27
    for k, (y, col) in enumerate(zip(YEARS, [NAVY, TEAL, ORANGE])):
        v = [mean(g[c][y]) if len(g[c][y]) >= 2 else np.nan for c in keep]
        a.bar(x + (k - 1) * w, v, w, color=col, label=f'FY{y}' + (' (partial)' if y == '2025' else ''))
    a.set_xticks(x, [f'{c.replace(" ", chr(10))}\n(n={len(g[c]["2024"])})' for c in keep], fontsize=8)
    a.set_ylim(0, 1.05); a.set_ylabel('Mean E1+E2 evidence depth [0,1]')
    a.set_title('ESRS E1+E2 evidence depth by country (countries with ≥ 5 FY2024 reporters; n = FY2024)')
    a.legend(ncol=3)
    save(fig, 'rev1_figS3_e1e2_country.jpg')


# ---------------------------------------------------------------- S4 / S5 (sectors)
def figS4():
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.5))
    a = ax[0]
    for s in SECTORS:
        ys = [y for y in YEARS if sum(r['sec'] == s for r in by(T, y)) >= 3]
        a.plot([YEARS.index(y) for y in ys], [mean([r['avg'] for r in by(T, y) if r['sec'] == s]) for y in ys],
               '-o', color=SECTOR_COL[s], label=s, ms=5, lw=2)
    a.set_xticks(range(3), ['FY2023', 'FY2024', 'FY2025\n(partial)']); a.set_ylabel('Mean TNFD score [0,1]')
    a.set_title('(A) Sector trajectories (n ≥ 3 in a year)'); a.legend(fontsize=8, ncol=2)
    a = ax[1]
    t23 = {r['company_id']: r for r in by(T, '2023')}
    for r in by(T, '2024'):
        if r['company_id'] in t23:
            a.scatter(t23[r['company_id']]['avg'], r['avg'], s=14, color=SECTOR_COL[r['sec']], alpha=0.75)
    a.plot([0, 0.9], [0, 0.9], '--', color='#333', lw=1)
    a.set_xlim(0, 0.9); a.set_ylim(0, 0.9); a.set_xlabel('TNFD score FY2023'); a.set_ylabel('TNFD score FY2024')
    a.set_title(f'(B) FY2023 vs FY2024, {sum(r["company_id"] in t23 for r in by(T, "2024"))} paired companies (colour = sector)')
    fig.tight_layout()
    save(fig, 'rev1_figS4_sector_trends.jpg')


def figS5():
    fig, ax = plt.subplots(2, 1, figsize=(8.5, 9))
    for a, rows, val, title, vmin, vmax, cm in [
            (ax[0], T, 'avg', 'TNFD mean score', 0.30, 0.70, ['#f2f6fb', NAVY]),
            (ax[1], E, 'comp', 'ESRS E1+E2 mean evidence depth', 0.65, 1.0, ['#fff4e6', '#c4620c'])]:
        M = np.array([[mean([r[val] for r in by(rows, y) if r['sec'] == s]) for y in YEARS] for s in SECTORS])
        N = [[sum(r['sec'] == s for r in by(rows, y)) for y in YEARS] for s in SECTORS]
        im = a.imshow(M, cmap=LinearSegmentedColormap.from_list('c', cm), vmin=vmin, vmax=vmax, aspect='auto')
        for i in range(len(SECTORS)):
            for j in range(3):
                a.text(j, i, f'{M[i, j]:.3f} (n={N[i][j]})', ha='center', va='center', fontsize=7.5,
                       color='white' if M[i, j] > vmin + 0.7 * (vmax - vmin) else '#222')
        a.set_xticks(range(3), ['FY2023', 'FY2024', 'FY2025 (partial)']); a.set_yticks(range(len(SECTORS)), SECTORS)
        a.grid(False); a.set_title(title, fontsize=10); plt.colorbar(im, ax=a, shrink=0.8)
    fig.tight_layout()
    save(fig, 'rev1_figS5_sector_heatmap.jpg')


# ---------------------------------------------------------------- S7 (TNFD pillar trajectories)
PILLARS = [('Governance', [1, 2, 3], NAVY), ('Strategy', [4, 5, 6], TEAL),
           ('Risk & Impact Management', [7, 8, 9, 10, 11], ORANGE), ('Metrics & Targets', [12, 13, 14], RED)]


def figS6():
    """Largest year-on-year TNFD score changes among the companies scored in both FY2023 and FY2024."""
    t23 = {r['company_id']: r for r in by(T, '2023')}
    d = sorted(((r['avg'] - t23[r['company_id']]['avg'], r) for r in by(T, '2024') if r['company_id'] in t23),
               key=lambda x: x[0])
    fig, ax = plt.subplots(1, 2, figsize=(14, 6))
    for a, items, col, ttl in [(ax[0], d[::-1][:8], TEAL, '(A) Top improvers, FY2023→FY2024'),
                               (ax[1], d[:8], RED, '(B) Top decliners, FY2023→FY2024')]:
        y = np.arange(len(items))[::-1]
        a.barh(y, [x for x, _ in items], color=col, height=0.6)
        a.set_yticks(y, [f"{r['company_id'][:26]}\n({r['sec']})" for _, r in items], fontsize=8.5)
        for yi, (x, r) in zip(y, items):
            a.text(x + (0.008 if x > 0 else -0.008), yi, f"{t23[r['company_id']]['avg']:.2f}→{r['avg']:.2f}",
                   va='center', ha='left' if x > 0 else 'right', fontsize=8.5)
        a.axvline(0, color='#333', lw=1); a.set_xlabel('Change in TNFD score'); a.set_title(ttl)
        lo, hi = a.get_xlim(); a.set_xlim(lo * 1.22 if lo < 0 else lo, hi * 1.22 if hi > 0 else hi)
    n = len(d)
    fig.suptitle(f'Year-on-year TNFD score changes, {n} companies scored in both years '
                 f'(mean {np.mean([x for x, _ in d]):+.3f}; {100 * np.mean([x > 0 for x, _ in d]):.1f}% improved)',
                 fontsize=12, fontweight='bold')
    fig.tight_layout()
    save(fig, 'rev1_figS6_yoy_movers.jpg')


def figS7():
    def comp(r, qs):
        v = [r[f'q{q}'] for q in qs if not np.isnan(r[f'q{q}'])]
        return np.mean(v) if v else np.nan
    st = {}
    for name, qs, _ in PILLARS + [('Locate (Q7)', [7], GREY)]:
        st[name] = []
        for y in YEARS:
            v = np.array([comp(r, qs) for r in by(T, y)]); v = v[~np.isnan(v)]
            st[name].append((v.mean(), v.std(ddof=1), len(v)))
    ns = [len(by(T, y)) for y in YEARS]
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.6), gridspec_kw={'width_ratios': [1.15, 1]})
    a = ax[0]; x = np.arange(len(PILLARS)); w = 0.26
    for k, (y, col) in enumerate(zip(YEARS, [NAVY, TEAL, ORANGE])):
        m = [st[n][k][0] for n, _, _ in PILLARS]; sd = [st[n][k][1] for n, _, _ in PILLARS]
        a.bar(x + (k - 1) * w, m, w, yerr=sd, capsize=3, color=col, error_kw=dict(lw=0.8, ecolor='#444'),
              label=f'FY{y}' + (' (partial)' if y == '2025' else '') + f', n={ns[k]}')
        for xi, mi in zip(x + (k - 1) * w, m):
            a.text(xi, 0.03, f'{mi:.2f}', ha='center', va='bottom', fontsize=8, color='white', rotation=90)
    a.set_xticks(x, ['Governance', 'Strategy', 'Risk & Impact\nManagement', 'Metrics &\nTargets'])
    a.set_ylim(0, 1); a.set_ylabel('Mean pillar score [0,1]')
    a.set_title('(A) Pillar means by year (error bars = ±1 SD)')
    a.legend(fontsize=8.5, loc='upper right')
    a = ax[1]
    for name, _, col in PILLARS:
        m = np.array([v[0] for v in st[name]]); sd = np.array([v[1] for v in st[name]])
        a.plot(range(3), m, '-o', color=col, lw=2.2, ms=6, label=name)
        a.annotate(f'{m[-1]:.3f}', (2, m[-1]), textcoords='offset points', xytext=(6, 0), va='center', color=col, fontsize=8.5)
    m = np.array([v[0] for v in st['Locate (Q7)']])
    a.plot(range(3), m, '--o', color='#555555', lw=1.8, ms=5, label='Locate sub-score (Q7)')
    a.annotate(f'{m[-1]:.3f}', (2, m[-1]), textcoords='offset points', xytext=(6, 0), va='center', color='#555555', fontsize=8.5)
    a.set_xticks(range(3), ['FY2023', 'FY2024', 'FY2025\n(partial)']); a.set_xlim(-0.15, 2.4)
    a.set_ylim(0.3, 0.78); a.set_ylabel('Mean score [0,1]')
    a.set_title('(B) Pillar trajectories and Locate sub-score')
    a.legend(fontsize=8.5, loc='upper left', ncol=2)
    fig.tight_layout()
    save(fig, 'rev1_figS7_pillar_trends.jpg')
    for n, v in st.items():
        print(' ', n, ' '.join(f'{a_:.3f}({b_:.3f})' for a_, b_, _ in v))


# ---------------------------------------------------------------- S8 / S9 (company heatmaps)
def company_panels(rows, cols, labels, rank, title, fname, cmap, footer):
    cnt = defaultdict(int)
    for r in rows:
        cnt[r['ctry']] += 1
    top = sorted(cnt, key=lambda c: -cnt[c])[:8]
    fig, axes = plt.subplots(2, 4, figsize=(20, 13))
    for a, c in zip(axes.ravel(), top):
        rs = sorted([r for r in rows if r['ctry'] == c], key=lambda r: -rank(r))[:15]
        M = np.array([[r[k] for k in cols] for r in rs])
        a.imshow(M, cmap=cmap, vmin=0, vmax=1, aspect='auto')
        if len(cols) <= 3:
            for i in range(M.shape[0]):
                for j in range(M.shape[1]):
                    a.text(j, i, f'{M[i, j]:.2f}', ha='center', va='center', fontsize=7,
                           color='white' if M[i, j] > 0.6 else '#222')
        a.set_yticks(range(len(rs)), [r['company_id'][:24] for r in rs], fontsize=7)
        a.set_xticks(range(len(cols)), labels, fontsize=7 if len(cols) > 3 else 8)
        a.grid(False); a.set_title(f'{c}  (n={cnt[c]})', fontsize=10, fontweight='bold')
    fig.suptitle(title, fontsize=14, fontweight='bold')
    fig.text(0.5, 0.005, footer, ha='center', fontsize=10)
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    save(fig, fname)


def figS8():
    rows = by(T, '2024')
    company_panels(rows, [f'q{i}' for i in range(1, 15)], [f'Q{i}' for i in range(1, 15)], lambda r: r['avg'],
                   'TNFD question-level scores by company and country (FY2024)', 'rev1_figS8_tnfd_question_heatmap.jpg',
                   LinearSegmentedColormap.from_list('g', ['#ffffff', '#1b6e3a']),
                   'Q1–Q3 Governance · Q4–Q6 Strategy · Q7–Q11 Risk & Impact Management · '
                   'Q12–Q14 Metrics & Targets   |   top 15 companies per country by average score')


def figS9():
    rows = by(E, '2024')
    company_panels(rows, ['E1n', 'E2n', 'comp'], ['E1', 'E2', 'E1+E2'], lambda r: r['comp'],
                   'ESRS E1 / E2 evidence depth by company and country (FY2024)', 'rev1_figS9_esrs_company_heatmap.jpg',
                   LinearSegmentedColormap.from_list('o', ['#fff8ec', '#e0560b']),
                   'E1 Climate change · E2 Pollution · E1+E2 composite   |   top 15 companies per country by E1+E2')


if __name__ == '__main__':
    for f in [fig1, fig2, fig3, figS1, figS2, figS3, figS4, figS5, figS6, figS7, figS8, figS9]:
        f()
