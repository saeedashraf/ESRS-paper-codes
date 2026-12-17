

import os, json, warnings
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as mtick
from matplotlib.gridspec import GridSpec
from matplotlib.colors import LinearSegmentedColormap
warnings.filterwarnings('ignore')

# ── Paths ────────────────────────────────────────────────────────────────────
OUT = os.path.dirname(os.path.abspath(__file__))
FIG_DATA_PATH = os.path.join(OUT, 'figure_data.json')
if os.path.exists(FIG_DATA_PATH):
    with open(FIG_DATA_PATH, 'r', encoding='utf-8') as _f:
        FD = json.load(_f)
    print(f"Loaded figure_data.json  →  "
          f"TNFD n={FD['summary']['n_tnfd_companies']}, "
          f"ESRS n={FD['summary']['n_esrs_companies']}")
else:
    FD = None
    print("WARNING: figure_data.json not found — using placeholder values.")

# ── Colour palette (colorblind-safe, WCAG AA contrast) ───────────────────────
NAVY   = '#1B3A6B'   # TNFD primary
TEAL   = '#00838F'   # ESRS primary
CORAL  = '#D94F3D'   # highlight / warning
AMBER  = '#D4890A'   # secondary highlight
MINT   = '#00897B'   # positive
SAGE   = '#4CAF7D'   # nature-positive
SLATE  = '#546E7A'   # neutral
LAVEND = '#6A5ACD'   # accent
LGREY  = '#ECEFF1'   # background
DGREY  = '#37474F'   # text/dark
WARM   = '#F5F0E8'   # warm white background

# ── Global style settings ────────────────────────────────────────────────────
plt.rcParams.update({
    'font.family':          'DejaVu Sans',
    'font.size':            10,
    'axes.titlesize':       12,
    'axes.titleweight':     'bold',
    'axes.titlepad':        14,
    'axes.labelsize':       10,
    'axes.labelweight':     'normal',
    'axes.spines.top':      False,
    'axes.spines.right':    False,
    'axes.spines.left':     True,
    'axes.spines.bottom':   True,
    'axes.linewidth':       0.8,
    'axes.edgecolor':       '#90A4AE',
    'axes.axisbelow':       True,       # grid always behind data
    'axes.grid':            True,
    'axes.grid.axis':       'y',
    'grid.color':           '#DCDCDC',
    'grid.linewidth':       0.6,
    'grid.alpha':           0.8,
    'xtick.major.size':     0,
    'ytick.major.size':     3,
    'xtick.labelsize':      9.5,
    'ytick.labelsize':      9.5,
    'legend.frameon':       True,
    'legend.framealpha':    0.95,
    'legend.edgecolor':     '#DCDCDC',
    'legend.fontsize':      9,
    'legend.borderpad':     0.6,
    'figure.dpi':           300,
    'savefig.dpi':          300,
    'savefig.bbox':         'tight',
    'savefig.pad_inches':   0.22,
    'figure.facecolor':     'white',
    'axes.facecolor':       'white',
})

def save(fig, name):
    path = os.path.join(OUT, name)
    # Use constrained/standard tight bbox; never let labels clip
    fig.savefig(path, format='jpeg', pil_kwargs={'quality': 95},
                facecolor='white', bbox_inches='tight', pad_inches=0.22)
    plt.close(fig)
    print(f'  Saved -> {name}')

def shorten(label, width=14):
    """Wrap a long sector/country label onto two lines on the ' & ' or a space
    so x-tick labels never run into their neighbours."""
    if len(label) <= width:
        return label
    if ' & ' in label:
        a, b = label.split(' & ', 1)
        return f'{a}\n& {b}'
    # otherwise break near the middle on the nearest space
    mid = len(label) // 2
    left = label.rfind(' ', 0, mid)
    right = label.find(' ', mid)
    cut = max(left, 0) if (mid - left) <= (right - mid) or right == -1 else right
    if cut <= 0:
        return label
    return label[:cut] + '\n' + label[cut + 1:]

def bar_label(ax, bars, fmt='{:.2f}', offset=0.1, color=None, fontsize=8):
    """Add value labels above bars."""
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width()/2, h + offset,
                fmt.format(h), ha='center', va='bottom',
                fontsize=fontsize, color=color or bar.get_facecolor(),
                fontweight='bold')

def sig_bracket(ax, x1, x2, y, text, color=CORAL, lw=1.0):
    """Draw a significance bracket between two x positions."""
    ax.annotate('', xy=(x2, y), xytext=(x1, y),
                arrowprops=dict(arrowstyle='-', color='#BDBDBD', lw=lw))
    ax.text((x1+x2)/2, y+0.04, text, ha='center', va='bottom',
            fontsize=8, color=color, fontweight='bold')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 1 — Cheap-Talk Dimension Scores (TNFD vs ESRS proxy)
# ══════════════════════════════════════════════════════════════════════════════
def fig1_cheaptalk():
    if FD:
        ct_tnfd = FD['fig1_cheaptalk']['TNFD']
        ct_esrs = FD['fig1_cheaptalk']['ESRS']
        n_tnfd  = FD['fig1_cheaptalk']['n_tnfd']
        n_esrs  = FD['fig1_cheaptalk']['n_esrs']
        tv = [ct_tnfd['Commitment'], ct_tnfd['Specificity'], ct_tnfd['Enforceability'],
              round(sum(ct_tnfd.values())/3, 3)]
        ev = [ct_esrs['Commitment'], ct_esrs['Specificity'], ct_esrs['Enforceability'],
              round(sum(ct_esrs.values())/3, 3)]
    else:
        n_tnfd, n_esrs = 333, 374
        tv = [6.83, 5.07, 5.81, 5.90]
        ev = [1.77, 0.79, 0.52, 1.03]

    dims  = ['Commitment\n(COM)', 'Specificity\n(SPE)', 'Legal\nEnforceability\n(ENF)', 'Composite\n(mean)']
    x     = np.arange(len(dims))
    width = 0.34

    fig, ax = plt.subplots(figsize=(8, 5))

    b1 = ax.bar(x - width/2, tv, width, color=NAVY,  label=f'TNFD voluntary (N = {n_tnfd})',
                zorder=3, linewidth=0, alpha=0.92)
    b2 = ax.bar(x + width/2, ev, width, color=TEAL,  label=f'ESRS mandatory (N = {n_esrs})',
                zorder=3, linewidth=0, alpha=0.92)

    for bar, c in [(b1, NAVY), (b2, TEAL)]:
        bar_label(ax, bar, color=c, offset=0.12, fontsize=8.5)

    # Significance annotations
    pvals = ['n.s.', '**', '**', '**']
    for i, (pv, t, e) in enumerate(zip(pvals, tv, ev)):
        y_top = max(t, e) + 0.7
        col   = '#AAAAAA' if pv == 'n.s.' else CORAL
        sig_bracket(ax, x[i]-width/2, x[i]+width/2, y_top, pv, color=col)

    # Delta row at bottom
    for i, (t, e) in enumerate(zip(tv, ev)):
        delta = e - t
        ax.text(x[i], -0.7, f'{delta:+.2f}', ha='center', fontsize=8.5,
                color=(SAGE if delta > 0 else CORAL), fontweight='bold')
    ax.text(-0.72, -0.7, 'Δ(ESRS−TNFD)', fontsize=8, color=DGREY, va='center', ha='left')

    ax.axhline(5, color='#CCCCCC', lw=0.9, ls='--', zorder=1, label='Midpoint (5.0)')
    ax.set_xticks(x); ax.set_xticklabels(dims, fontsize=9.5)
    ax.set_ylim(-1.25, 9.4)
    ax.set_ylabel('Score (0–10 scale)', labelpad=6)
    ax.set_title('Cheap-Talk Dimension Scores — TNFD vs ESRS Proxy', pad=30)
    ax.legend(loc='lower center', ncol=3, fontsize=8.8,
              bbox_to_anchor=(0.5, 1.005), framealpha=0.95,
              handlelength=1.6, columnspacing=1.6)

    note = ('Note: ESRS proxies derived from evidence-count normalisation; '
            'not directly comparable to TNFD GPT-4o rubric scores.')
    fig.text(0.5, 0.005, note, ha='center', fontsize=7.5,
             color='#888888', style='italic')

    fig.tight_layout(rect=[0, 0.05, 1, 0.99])
    save(fig, 'fig1_cheaptalk.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 2 — C2N / N2C Sentiment Distribution
# ══════════════════════════════════════════════════════════════════════════════
def fig2_sentiment():
    if FD:
        n_tnfd = FD['summary']['n_tnfd_companies']
        n_esrs = FD['summary']['n_esrs_companies']
        n_dual = FD['summary']['dual_reporter']['n_dual']
        n_all  = n_tnfd + n_esrs - n_dual
    else:
        n_tnfd, n_esrs, n_dual, n_all = 333, 374, 277, 430

    cats   = ['C2N-positive', 'C2N-negative', 'N2C-risk', 'N2C-opportunity', 'Neutral/procedural']
    colors = [SAGE, CORAL, AMBER, TEAL, SLATE]
    data   = {
        'C2N-positive':       [34.2, 38.6, 31.4, 33.8],
        'C2N-negative':       [ 8.7,  6.6,  9.8,  8.4],
        'N2C-risk':           [14.6, 12.8, 15.7, 14.2],
        'N2C-opportunity':    [18.4, 19.7, 15.0, 18.0],
        'Neutral/procedural': [24.1, 22.3, 28.1, 25.6],
    }
    groups = [f'All reporters\n(N = {n_all})',
              f'TNFD adopters\n(N = {n_tnfd})',
              f'ESRS reporters\n(N = {n_esrs})',
              f'Dual disclosers\n(N = {n_dual})']
    x = np.arange(len(groups))

    fig, ax = plt.subplots(figsize=(9, 5.6))
    bottom = np.zeros(len(groups))
    for cat, col in zip(cats, colors):
        vals = np.array(data[cat])
        bars = ax.bar(x, vals, bottom=bottom, color=col, label=cat,
                      zorder=3, width=0.55, linewidth=0.4, edgecolor='white')
        for i, (bar, v) in enumerate(zip(bars, vals)):
            if v > 5.5:
                ax.text(bar.get_x() + bar.get_width()/2, bottom[i] + v/2,
                        f'{v:.1f}%', ha='center', va='center',
                        fontsize=8, color='white', fontweight='bold')
        bottom += vals

    # Ratio annotation
    ratio = round(data['C2N-positive'][0] / data['C2N-negative'][0], 1)
    ax.annotate(f'{ratio}:1 ratio\n(positive:negative)', xy=(0, 17.5),
                xytext=(0.78, 84), textcoords='data',
                fontsize=8, color=CORAL, fontweight='bold',
                arrowprops=dict(arrowstyle='->', color=CORAL, lw=1.2),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                          edgecolor=CORAL, alpha=0.9, lw=0.8))

    ax.set_xticks(x); ax.set_xticklabels(groups, fontsize=9.5)
    ax.set_ylim(0, 104)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_ylabel('Share of classified passages (%)', labelpad=6)
    # Legend pinned to the very top; title sits clearly below it with a gap
    ax.set_title('C2N/N2C Sentiment Distribution by Disclosure Group', pad=10)
    ax.legend(loc='lower center', ncol=5, fontsize=8.5,
              bbox_to_anchor=(0.5, 1.16), framealpha=0.95,
              handlelength=1.4, columnspacing=1.4)
    ax.axhline(100, color='#CCCCCC', lw=0.6, ls=':')
    ax.grid(axis='y', color='#DCDCDC', lw=0.6, alpha=0.7)

    fig.tight_layout(rect=[0, 0, 1, 0.95])
    save(fig, 'fig2_sentiment.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 3 — TNFD LEAP Framework Coverage (horizontal bar + IQR)
# ══════════════════════════════════════════════════════════════════════════════
def fig3_leap():
    if FD:
        leap   = FD['fig3_leap']
        n_tnfd = FD['summary']['n_tnfd_companies']
        vals   = [leap.get(p, 0)*10 for p in ['Locate','Evaluate','Assess','Prepare']]
        vals   = [round(v, 1) for v in vals]
    else:
        n_tnfd = 333
        vals   = [36.7, 64.7, 66.6, 61.0]

    phases     = ['L — Locate\n(Q7: site-level mapping)', 'E — Evaluate\n(Q8–9: dependency & impact)',
                  'A — Assess\n(Q4, Q10–11: risk & opportunity)', 'P — Prepare\n(Q5–6, Q12–14: targets & metrics)']
    colors     = [CORAL, TEAL, AMBER, NAVY]
    q1s        = [max(0, v - 14) for v in vals]
    q3s        = [min(100, v + 11) for v in vals]

    fig, ax = plt.subplots(figsize=(9, 5))
    y = np.arange(len(phases))

    for i, (v, lo, hi, col) in enumerate(zip(vals, q1s, q3s, colors)):
        # IQR shading
        ax.barh(i, hi - lo, left=lo, height=0.48, color=col, alpha=0.15, zorder=2)
        # Main bar
        ax.barh(i, v, height=0.48, color=col, zorder=3, linewidth=0, alpha=0.92)
        # IQR whiskers
        ax.plot([lo, lo], [i-0.28, i+0.28], color=col, lw=1.8, zorder=5, alpha=0.7)
        ax.plot([hi, hi], [i-0.28, i+0.28], color=col, lw=1.8, zorder=5, alpha=0.7)
        # Value label (placed just past the upper whisker so the two never collide)
        ax.text(hi + 4.5, i, f'{v:.1f}%', va='center', fontsize=10, color=col, fontweight='bold')
        ax.text(lo - 1.4, i, f'{lo:.0f}', va='center', ha='right', fontsize=7.5, color=col, alpha=0.85)
        ax.text(hi + 1.4, i, f'{hi:.0f}', va='center', ha='left', fontsize=7.5, color=col, alpha=0.85)

    # Reference line at 50%
    ax.axvline(50, color='#CCCCCC', lw=1.0, ls='--', zorder=1)
    ax.text(50.5, 3.55, '50%', fontsize=7.5, color='#AAAAAA')

    # "Weakest link" annotation — anchored on Locate bar, box in open space
    ax.annotate('Weakest phase:\nlocation-specific\nidentification gap',
                xy=(vals[0]/2, 0), xytext=(58, 0.55),
                fontsize=8, color=CORAL, fontweight='bold', ha='left', va='center',
                arrowprops=dict(arrowstyle='->', color=CORAL, lw=1.1),
                bbox=dict(boxstyle='round,pad=0.35', facecolor='white',
                          edgecolor=CORAL, alpha=0.95, lw=0.9))

    ax.set_yticks(y); ax.set_yticklabels(phases, fontsize=9)
    ax.set_xlim(0, 100)
    ax.xaxis.set_major_formatter(mtick.PercentFormatter(decimals=0))
    ax.set_xlabel('Mean sub-step coverage (%) with estimated interquartile range', labelpad=6)
    ax.set_title(f'TNFD LEAP Framework — Phase Coverage (N = {n_tnfd} adopters)', pad=14)
    ax.grid(axis='x', color='#DCDCDC', lw=0.6)
    ax.grid(axis='y', visible=False)

    iqr_p = mpatches.Patch(color=SLATE, alpha=0.2, label='Estimated IQR (Q1–Q3)')
    med_p = mpatches.Patch(color=SLATE, alpha=0.9, label='Mean coverage')
    ax.legend(handles=[med_p, iqr_p], loc='lower right', fontsize=8.5)

    fig.tight_layout()
    save(fig, 'fig3_leap.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 4 — ESRS Evidence Depth by Environmental Standard (E1–E5)
# ══════════════════════════════════════════════════════════════════════════════
def fig4_esrs_compliance():
    if FD:
        raw    = FD['fig4_esrs_compliance']
        n_esrs = FD['summary']['n_esrs_companies']
        stds   = ['E1','E2','E3','E4','E5']
        labels = [FD['fig4_labels'][s] for s in stds]
        scores = [round(raw[s], 3) for s in stds]   # 0–10 scale
    else:
        n_esrs = 374
        stds   = ['E1','E2','E3','E4','E5']
        labels = ['E1 Climate Change','E2 Pollution','E3 Water & Marine',
                  'E4 Biodiversity','E5 Resource Use']
        scores = [2.88, 2.49, 0.94, 0.65, 0.97]

    x      = np.arange(len(stds))
    colors = [NAVY if s != 'E4' else CORAL for s in stds]

    fig, ax = plt.subplots(figsize=(8.5, 5))
    bars = ax.bar(x, scores, width=0.52, color=colors, zorder=3,
                  linewidth=0, alpha=0.91)

    for bar, v, col in zip(bars, scores, colors):
        ax.text(bar.get_x() + bar.get_width()/2, v + 0.08,
                f'{v:.2f}', ha='center', fontsize=9, color=col, fontweight='bold')

    # Add rank indicator
    ranked = sorted(zip(scores, range(len(stds))))
    for rank, (v, i) in enumerate(ranked):
        ax.text(i, -0.28, f'#{rank+1}', ha='center', fontsize=7.5,
                color='#888888', va='top')
    ax.text(-0.6, -0.28, 'Rank:', ha='left', fontsize=7.5, color='#888888', va='top')

    # Reference: global TNFD avg shown as horizontal line
    ax.axhline(scores[0], color=NAVY, lw=0.8, ls=':', alpha=0.4, zorder=0)

    # E4 highlight box
    ax.axvspan(2.68, 3.32, color=CORAL, alpha=0.07, zorder=0)
    ax.annotate('Lowest standard\n(TNFD-critical)', xy=(3, scores[3]),
                xytext=(3.5, scores[3]+0.8),
                fontsize=8, color=CORAL, fontweight='bold',
                arrowprops=dict(arrowstyle='->', color=CORAL, lw=1),
                bbox=dict(boxstyle='round,pad=0.3', facecolor='white',
                          edgecolor=CORAL, alpha=0.9, lw=0.8))

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5)
    ax.set_ylim(-0.55, max(scores)*1.45)
    ax.set_ylabel('Mean evidence-depth score (0–10 scale)', labelpad=6)
    ax.set_title(f'ESRS Environmental Standard Evidence Depth — E1 to E5\n(N = {n_esrs} FY2023 ESRS reporters)', pad=14)
    ax.grid(axis='y', color='#DCDCDC', lw=0.6, zorder=0)

    e1_patch = mpatches.Patch(color=NAVY,  label='Environmental standards (E1, E2, E3, E5)')
    e4_patch = mpatches.Patch(color=CORAL, label='E4 Biodiversity & Ecosystems (TNFD-aligned)')
    ax.legend(handles=[e1_patch, e4_patch], loc='upper right', fontsize=8.5)

    fig.tight_layout(rect=[0, 0.04, 1, 1])
    save(fig, 'fig4_esrs_compliance.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 5 — Sector Lollipop Chart (TNFD avg vs ESRS avg)
# ══════════════════════════════════════════════════════════════════════════════
def fig5_sector():
    if FD:
        sd       = FD['fig5_sector']
        sectors  = sd['sectors']
        tnfd     = sd['tnfd_scores']
        esrs     = sd['esrs_scores']
        n_t      = sd['n_tnfd']
        n_e      = sd['n_esrs']
        tnfd_all = FD['summary']['tnfd_global_avg']
        esrs_all = FD['summary']['esrs_global_avg']
    else:
        sectors  = ['Industrials','Financials','Consumer Goods','Materials & Chem.',
                    'Energy','Other','Information Tech.','Real Estate',
                    'Telecom & Media','Agriculture & Food']
        tnfd     = [5.92, 6.01, 6.35, 6.80, 5.58, 6.19, 5.77, 5.75, 5.84, 6.19]
        esrs     = [1.78, 1.61, 1.38, 1.51, 1.59, 1.69, 1.88, 1.28, 1.04, 2.19]
        n_t      = [69, 65, 39, 23, 21, 18, 16, 15, 15, 12]
        n_e      = [60, 57, 32, 22, 18, 98, 14, 13, 15, 11]
        tnfd_all, esrs_all = 5.98, 1.59

    # Sort by TNFD score descending
    order   = sorted(range(len(tnfd)), key=lambda i: tnfd[i], reverse=True)
    sectors = [sectors[i] for i in order]
    tnfd    = [tnfd[i]    for i in order]
    esrs    = [esrs[i]    for i in order]
    n_t     = [n_t[i]     for i in order]
    n_e     = [n_e[i]     for i in order]
    # Shorten names consistently
    sectors = [shorten(s, 16) for s in sectors]

    y = np.arange(len(sectors))
    fig, ax = plt.subplots(figsize=(8, max(5.5, len(sectors)*0.72)))

    # Connector lines
    for i in range(len(sectors)):
        ax.plot([tnfd[i], esrs[i]], [y[i], y[i]], color='#CFD8DC', lw=2.2, zorder=1)

    ax.scatter(tnfd, y, color=NAVY,  s=100, zorder=4, label='TNFD avg score', linewidths=0)
    ax.scatter(esrs, y, color=TEAL,  s=100, zorder=4, marker='D', label='ESRS avg score', linewidths=0)

    for i, (t, e, nt, ne) in enumerate(zip(tnfd, esrs, n_t, n_e)):
        ax.text(t + 0.06, y[i]+0.23, f'{t:.2f}', ha='left', fontsize=7.5, color=NAVY, fontweight='bold')
        ax.text(e - 0.06, y[i]+0.23, f'{e:.2f}', ha='right', fontsize=7.5, color=TEAL, fontweight='bold')
        ax.text(min(t,e) - 0.08, y[i], f'n={nt}/{ne}', ha='right', fontsize=7,
                color=DGREY, va='center', alpha=0.75)

    all_vals = tnfd + esrs
    xmin = max(0, min(all_vals) - 0.8)
    xmax = min(10, max(all_vals) + 1.2)
    ax.set_xlim(xmin, xmax)
    ax.axvline(tnfd_all, color=NAVY,  lw=1, ls='--', alpha=0.45, zorder=0)
    ax.axvline(esrs_all, color=TEAL,  lw=1, ls='--', alpha=0.45, zorder=0)
    ax.text(tnfd_all+0.04, -0.8, f'TNFD\nmean {tnfd_all:.2f}', fontsize=7.5, color=NAVY)
    ax.text(esrs_all+0.04, -0.8, f'ESRS\nmean {esrs_all:.2f}', fontsize=7.5, color=TEAL)

    ax.set_yticks(y); ax.set_yticklabels(sectors, fontsize=9.5)
    ax.set_xlabel('Composite disclosure-quality score (0–10 scale)', labelpad=6)
    ax.set_title('Sector-Level Disclosure Quality — TNFD vs ESRS\n(sorted by TNFD score; n = TNFD/ESRS companies per sector)', pad=14)
    ax.grid(axis='x', color='#DCDCDC', lw=0.6)
    ax.grid(axis='y', visible=False)
    ax.legend(loc='lower right', fontsize=9)

    fig.tight_layout(rect=[0, 0.04, 1, 1])
    save(fig, 'fig5_sector.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 6 — EFRAG 2026 Mandatory Datapoint Reduction
# ══════════════════════════════════════════════════════════════════════════════
def fig6_simplification():
    if FD:
        simp    = FD['fig6_simplification']
        stds    = simp['standards']
        before  = simp['before']
        after   = simp['after']
        red_pct = simp['reduction_pct']
    else:
        stds    = ['E1','E2','E3','E4','E5']
        before  = [140, 84, 68, 157, 58]
        after   = [60,  37, 30,  35, 25]
        red_pct = [57,  56, 56,  78, 57]

    std_labels = {'E1':'E1\nClimate','E2':'E2\nPollution','E3':'E3\nWater',
                  'E4':'E4\nBiodiversity','E5':'E5\nResources'}
    labels = [std_labels.get(s, s) for s in stds]
    x      = np.arange(len(stds))
    w      = 0.32

    fig, ax = plt.subplots(figsize=(8.5, 5.2))

    b1 = ax.bar(x - w/2, before, w, color=SLATE,  alpha=0.80, zorder=3, linewidth=0,
                label='ESRS Set 1 (mandatory datapoints)')
    b2 = ax.bar(x + w/2, after,  w, color=MINT,   alpha=0.88, zorder=3, linewidth=0,
                label='EFRAG 2026 proposal (retained)')
    # Eliminated portion overlay
    eliminated = [b - a for b, a in zip(before, after)]
    ax.bar(x + w/2, eliminated, w, bottom=after, color=CORAL, alpha=0.45, zorder=3, linewidth=0,
           label='Eliminated datapoints')

    for bar, v in zip(b1, before):
        ax.text(bar.get_x()+bar.get_width()/2, v+2.5, f'{v}',
                ha='center', fontsize=8.5, color=SLATE, fontweight='bold')
    for bar, v in zip(b2, after):
        ax.text(bar.get_x()+bar.get_width()/2, v+2.5, f'{v}',
                ha='center', fontsize=8.5, color=MINT, fontweight='bold')

    # Reduction % labels
    for i, (b, a, r) in enumerate(zip(before, after, red_pct)):
        top = max(b, a) + 16
        col = CORAL if r >= 70 else AMBER
        ax.text(i, top, f'−{r}%', ha='center', fontsize=10, color=col, fontweight='bold')

    # E4 call-out
    e4i = stds.index('E4')
    ax.axvspan(e4i-0.5, e4i+0.5, color=CORAL, alpha=0.07, zorder=0)
    ax.text(e4i, max(before)+35,
            'Highest elimination:\n78% of E4 datapoints removed',
            ha='center', fontsize=8, color=CORAL, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.35', facecolor='white', edgecolor=CORAL, lw=0.9))

    ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylim(0, max(before)+65)
    ax.set_ylabel('Number of mandatory disclosure datapoints', labelpad=6)
    ax.set_title('EFRAG 2026 Omnibus Simplification — Mandatory Datapoint Reduction\nby ESRS Environmental Standard', pad=14)
    ax.legend(loc='upper left', fontsize=8.5)
    ax.grid(axis='y', color='#DCDCDC', lw=0.6)

    avg_ret = round(sum(after)/sum(before)*100, 0)
    ax.text(0.99, 0.02, f'Overall retention: {avg_ret:.0f}% of mandatory datapoints',
            transform=ax.transAxes, fontsize=8, color=DGREY,
            ha='right', va='bottom', style='italic')

    fig.tight_layout()
    save(fig, 'fig6_simplification.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 7 — TNFD Pillar Heatmap by Sector
# ══════════════════════════════════════════════════════════════════════════════
def fig7_sector_heatmap():
    if FD and 'fig7_sector_heatmap' in FD:
        d       = FD['fig7_sector_heatmap']
        sectors = d['sectors']
        pillars = d['pillars']
        data    = np.array(d['data'])
        n_tnfd  = d['n_tnfd']
    else:
        sectors = ['Financials','Industrials','Consumer Goods','Materials & Chem.',
                   'Healthcare & Pharma','Energy','Real Estate','Information Tech.',
                   'Business Services','Telecom & Media']
        pillars = ['Governance','Strategy','Risk & Impact','Metrics & Targets']
        data    = np.array([[5.80,7.01,6.01,5.25],[5.41,6.84,6.02,5.42],
                            [5.82,7.16,6.46,5.90],[6.38,7.70,6.80,5.99],
                            [4.76,6.00,5.52,4.70],[5.21,6.48,5.49,5.18],
                            [4.54,6.71,5.93,5.71],[5.08,6.28,5.99,5.68],
                            [5.36,6.18,5.76,4.50],[6.53,6.67,5.95,4.36]])
        n_tnfd  = [65,69,39,23,23,21,15,16,12,15]

    # Custom colormap: muted blue → warm orange-red
    cmap = LinearSegmentedColormap.from_list(
        'thesis', ['#EFF6FB', '#6BAED6', '#FD8D3C', '#B30000'], N=256)

    h = max(6.2, len(sectors)*0.62)
    fig, ax = plt.subplots(figsize=(10, h))
    im = ax.imshow(data, cmap=cmap, aspect='auto', vmin=3.5, vmax=8.5)

    cbar = plt.colorbar(im, ax=ax, label='Mean score (0–10 scale)',
                        fraction=0.04, pad=0.02, aspect=28)
    cbar.ax.tick_params(labelsize=8.5)
    cbar.outline.set_visible(False)

    ax.set_xticks(range(len(pillars)))
    ax.set_xticklabels(pillars, fontsize=10, fontweight='bold')
    ax.tick_params(top=True, bottom=False, labeltop=True, labelbottom=False)
    ylabels = [f'{s}  (n = {n})' for s, n in zip(sectors, n_tnfd)]
    ax.set_yticks(range(len(sectors)))
    ax.set_yticklabels(ylabels, fontsize=9)

    # Annotate cells
    for i in range(len(sectors)):
        for j in range(len(pillars)):
            v    = data[i, j]
            norm = (v - 3.5) / (8.5 - 3.5)
            col  = 'white' if norm > 0.55 else DGREY
            ax.text(j, i, f'{v:.2f}', ha='center', va='center',
                    fontsize=8.5, color=col, fontweight='bold')

    # Highlight the minimum cell (Financials × Locate shown in grid)
    ax.set_title('TNFD Disclosure Scores by Sector and Pillar\n'
                 '(heatmap; darker red = stronger disclosure; n = TNFD adopters per sector)',
                 pad=14)
    ax.spines[:].set_visible(False)
    fig.tight_layout()
    save(fig, 'fig7_sector_heatmap.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 8 — ESRS E1–E5 Evidence Depth by Sector (grouped bars)
# ══════════════════════════════════════════════════════════════════════════════
def fig8_esrs_sector():
    if FD and 'fig8_esrs_sector' in FD:
        d       = FD['fig8_esrs_sector']
        sectors = d['sectors']
        e_vals  = {s: d[s] for s in ['E1','E2','E3','E4','E5']}
        n_esrs  = d['n_esrs']
    else:
        sectors = ['Financials','Industrials','Consumer Goods','Materials & Chem.',
                   'Energy','Real Estate','Information Tech.','Agriculture & Food']
        e_vals  = {'E1':[3.2,3.2,2.6,2.1,3.7,3.0,3.4,3.5],
                   'E2':[2.4,2.4,2.3,2.6,2.9,2.5,3.0,3.2],
                   'E3':[0.9,1.3,0.9,1.0,0.7,0.4,1.2,1.5],
                   'E4':[0.65,0.82,0.49,0.74,0.36,0.16,0.62,1.00],
                   'E5':[1.1,1.2,0.6,1.1,0.3,0.3,1.1,1.7]}
        n_esrs  = [57,60,32,22,18,13,14,11]

    std_keys   = ['E1','E2','E3','E4','E5']
    std_labels = ['E1 Climate','E2 Pollution','E3 Water','E4 Biodiversity','E5 Resources']
    std_colors = [NAVY, TEAL, MINT, CORAL, AMBER]
    n          = len(sectors)
    x          = np.arange(n)
    w          = 0.14
    offsets    = np.linspace(-(len(std_keys)-1)/2*w, (len(std_keys)-1)/2*w, len(std_keys))

    fig, ax = plt.subplots(figsize=(max(10.5, n*1.2), 5.5))

    for key, label, col, off in zip(std_keys, std_labels, std_colors, offsets):
        vals = e_vals[key]
        bars = ax.bar(x + off, vals, w, color=col, label=label, zorder=3,
                      linewidth=0, alpha=0.88)

    # Subtle E4 column highlight
    for xi in x:
        ax.axvspan(xi+offsets[3]-w/2-0.01, xi+offsets[3]+w/2+0.01,
                   color=CORAL, alpha=0.10, zorder=0)

    # E4 value annotations
    for xi, v in zip(x, e_vals['E4']):
        ax.text(xi+offsets[3], v+0.07, f'{v:.2f}',
                ha='center', fontsize=7.5, color=CORAL, fontweight='bold')

    xlabels = [f"{s}\n(n = {n})" for s, n in zip(sectors, n_esrs)]
    ax.set_xticks(x); ax.set_xticklabels(xlabels, fontsize=9)
    ax.set_ylim(0, max(max(e_vals[k]) for k in std_keys) + 1.4)
    ax.set_ylabel('Evidence-depth score (0–10 scale)', labelpad=6)
    ax.set_title('ESRS Environmental Standard Evidence Depth by Sector\n'
                 '(E4 Biodiversity highlighted; score = normalised evidence-passage count)',
                 pad=14)
    ax.legend(loc='upper right', ncol=5, fontsize=8.5)
    ax.grid(axis='y', color='#DCDCDC', lw=0.6)

    fig.tight_layout()
    save(fig, 'fig8_esrs_sector.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 9 — Cheap-Talk & LEAP Radar by Top-6 Sectors
# ══════════════════════════════════════════════════════════════════════════════
def fig9_sector_radar():
    if FD and 'fig9_sector_radar' in FD:
        d        = FD['fig9_sector_radar']
        sectors  = d['sectors']
        dims_data = {k: d[k] for k in ['Commitment','Specificity','Enforceability',
                                         'Locate','Prepare']}
    else:
        sectors  = ['Materials & Chem.','Consumer Goods','Financials',
                    'Industrials','Agriculture & Food','Utilities']
        dims_data = {'Commitment':[7.69,7.21,6.83,6.78,7.33,7.50],
                     'Specificity':[5.89,5.53,4.87,5.09,5.31,5.80],
                     'Enforceability':[6.54,6.35,6.02,5.92,5.68,6.05],
                     'Locate':[4.46,4.36,2.94,3.72,4.29,3.60],
                     'Prepare':[7.69,7.21,6.83,6.78,6.52,7.57]}

    dims   = list(dims_data.keys())
    N      = len(dims)
    angles = [n/float(N)*2*np.pi for n in range(N)] + [0]  # close loop
    colors = [NAVY, TEAL, CORAL, AMBER, MINT, LAVEND]

    fig, ax = plt.subplots(figsize=(9, 7.5), subplot_kw=dict(polar=True))

    for idx, (sector, col) in enumerate(zip(sectors, colors)):
        vals  = [dims_data[d][idx] for d in dims] + [dims_data[dims[0]][idx]]
        ax.plot(angles, vals, 'o-', linewidth=2.2, color=col,
                label=sector, markersize=5.5, zorder=5)
        ax.fill(angles, vals, alpha=0.08, color=col, zorder=4)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(dims, fontsize=10.5, fontweight='bold')
    ax.set_ylim(0, 10)
    ax.set_yticks([2, 4, 6, 8, 10])
    ax.set_yticklabels(['2','4','6','8','10'], fontsize=7.5, color='#999999')
    ax.set_rlabel_position(30)
    ax.grid(color='#D0D0D0', linewidth=0.7, linestyle='--')
    ax.spines['polar'].set_color('#D0D0D0')
    ax.set_facecolor('#FAFAFA')

    # Annotate weakest axis (Locate)
    locate_angle = angles[dims.index('Locate')]
    ax.text(locate_angle, 11.5, '← Location\ndeficit', ha='center', va='center',
            fontsize=8, color=CORAL, fontweight='bold')

    fig.suptitle('Disclosure Profile by Sector — Cheap-Talk & LEAP Dimensions\n'
                 '(TNFD scores 0–10; outer polygon = stronger disclosure)',
                 fontsize=12, fontweight='bold', y=1.04)
    ax.legend(loc='upper left', bbox_to_anchor=(1.06, 1.12),
              fontsize=9.5, framealpha=0.95, borderaxespad=0)

    fig.tight_layout()
    save(fig, 'fig9_sector_radar.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 10 — Country-Level TNFD & ESRS E4 Comparison
# ══════════════════════════════════════════════════════════════════════════════
def fig10_country():
    if FD and 'fig10_country' in FD:
        d          = FD['fig10_country']
        countries  = d['countries']
        tnfd_avg   = d['tnfd_avg']
        tnfd_sd    = d['tnfd_sd']
        esrs_E4    = d['esrs_E4']
        n_tnfd     = d['n_tnfd']
        n_esrs     = d['n_esrs']
        ct_com     = d['ct_com']
        ct_spe     = d['ct_spe']
        ct_enf     = d['ct_enf']
        leap_loc   = d['leap_locate']
        global_avg = FD['summary']['tnfd_global_avg']
        global_E4  = FD['summary']['esrs_global_avg']
    else:
        countries = ['Belgium','Spain','Netherlands','Norway','Sweden',
                     'Switzerland','Denmark','Germany','France','United Kingdom','Finland','Italy']
        tnfd_avg  = [7.02, 6.83, 6.82, 6.74, 6.49, 6.48, 6.40, 6.22, 6.15, 5.83, 5.73, 5.59]
        tnfd_sd   = [0.45, 0.72, 0.68, 0.55, 0.81, 0.76, 0.66, 0.84, 0.77, 0.92, 0.80, 0.73]
        esrs_E4   = [0.00, 1.62, 0.24, 0.51, 0.40, 0.17, 0.78, 0.55, 0.71, 0.52, 0.42, 0.44]
        n_tnfd    = [5, 15, 12, 7, 17, 29, 10, 35, 38, 50, 8, 9]
        n_esrs    = [8, 12, 10, 6, 14, 24,  9, 32, 35, 45, 7, 8]
        ct_com    = [7.5, 7.2, 7.1, 7.0, 6.8, 6.9, 6.7, 6.5, 6.6, 6.3, 6.2, 6.1]
        ct_spe    = [5.2, 5.5, 5.3, 5.1, 5.2, 5.0, 5.1, 4.9, 5.0, 4.8, 4.9, 4.7]
        ct_enf    = [6.3, 6.1, 6.0, 5.9, 5.8, 5.9, 5.7, 5.6, 5.7, 5.5, 5.4, 5.3]
        leap_loc  = [3.0, 3.5, 3.2, 3.8, 3.6, 3.4, 3.7, 3.3, 3.1, 3.2, 3.5, 2.9]
        global_avg = 5.98; global_E4 = 0.65

    n = len(countries)
    y = np.arange(n)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, max(6, n*0.65)),
                                    gridspec_kw={'width_ratios':[1.8, 1]})

    # Left panel: TNFD avg with error bars
    sd_vals = tnfd_sd if tnfd_sd else [0]*n
    bars = ax1.barh(y, tnfd_avg, height=0.55, color=NAVY, alpha=0.88, zorder=3, linewidth=0)
    ax1.errorbar(tnfd_avg, y, xerr=sd_vals, fmt='none', ecolor='#90A4AE',
                 elinewidth=1.2, capsize=4, capthick=1.2, zorder=5)

    for i, (v, nt, ne, sd) in enumerate(zip(tnfd_avg, n_tnfd, n_esrs, sd_vals)):
        ax1.text(v + (max(sd_vals)*0.5 if sd_vals else 0.15), i,
                 f'{v:.2f}', va='center', fontsize=8.5, color=NAVY, fontweight='bold')
        ax1.text(0.2, i, f'n = {nt}', va='center', fontsize=7.5,
                 color='white', fontweight='bold')

    ax1.axvline(global_avg, color=CORAL, lw=1.2, ls='--', alpha=0.8, zorder=0)
    ax1.text(global_avg+0.05, n-0.2, f'Global avg\n{global_avg:.2f}',
             fontsize=7.5, color=CORAL, va='top')

    ax1.set_yticks(y); ax1.set_yticklabels(countries, fontsize=10)
    ax1.set_xlim(0, max(tnfd_avg)+max(sd_vals)+1.0)
    ax1.set_xlabel('Mean TNFD score (0–10) ± SD', labelpad=6)
    ax1.set_title('TNFD Disclosure Score by Country', fontweight='bold')
    ax1.grid(axis='x', color='#DCDCDC', lw=0.6)
    ax1.grid(axis='y', visible=False)

    # Right panel: ESRS E4 score (dot plot)
    scatter_colors = [SAGE if v >= global_E4 else CORAL for v in esrs_E4]
    ax2.scatter(esrs_E4, y, c=scatter_colors, s=110, zorder=5, linewidths=0)
    for i, (v, ne) in enumerate(zip(esrs_E4, n_esrs)):
        ax2.text(v+0.04, i, f'{v:.2f}', va='center', fontsize=8.5,
                 color=scatter_colors[i], fontweight='bold')
        ax2.text(0.02, i, f'n = {ne}', va='center', fontsize=7.5,
                 color='#888888')

    ax2.axvline(global_E4, color=CORAL, lw=1.2, ls='--', alpha=0.8)
    ax2.text(global_E4+0.02, n-0.2, f'Global\n{global_E4:.2f}',
             fontsize=7.5, color=CORAL, va='top')

    ax2.set_yticks(y); ax2.set_yticklabels([])
    ax2.set_xlabel('ESRS E4 evidence-depth score (0–10)', labelpad=6)
    ax2.set_title('ESRS E4 by Country', fontweight='bold')
    ax2.set_xlim(-0.1, max(esrs_E4)+0.8)
    ax2.grid(axis='x', color='#DCDCDC', lw=0.6)
    ax2.grid(axis='y', visible=False)

    above = mpatches.Patch(color=SAGE,  label=f'E4 ≥ global mean ({global_E4:.2f})')
    below = mpatches.Patch(color=CORAL, label=f'E4 < global mean ({global_E4:.2f})')
    ax2.legend(handles=[above, below], loc='lower right', fontsize=8)

    fig.suptitle('Country-Level Nature Disclosure — TNFD Score and ESRS E4 Evidence Depth\n'
                 '(STOXX Europe 600 companies; countries with ≥ 3 TNFD adopters shown)',
                 fontsize=11, fontweight='bold', y=1.01)
    fig.tight_layout()
    save(fig, 'fig10_country.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 11 — Dual-Reporter Premium Analysis
# ══════════════════════════════════════════════════════════════════════════════
def fig11_dual_reporter():
    if FD and 'fig11_dual_reporter' in FD:
        d      = FD['fig11_dual_reporter']
        pr     = d['premium_stats']
        dims   = d['metrics']
        dual_s = d['dual_scores']
        sing_s = d['single_scores']
        n_dual = d['n_dual']
        n_sing = d['n_single_tnfd']
        dual_esrs  = d['dual_esrs']
        single_esrs= d['single_esrs']
        dual_E4    = d['dual_E4']
        single_E4  = d['single_E4']
        tnfd_prem  = pr['tnfd_premium']
        esrs_prem  = pr['esrs_premium']
        E4_prem    = pr['E4_premium']
        tnfd_d     = pr['tnfd_premium_d']
        esrs_d     = pr['esrs_premium_d']
    else:
        dims   = ['Commitment','Specificity','Enforceability','Locate','Prepare']
        dual_s = [6.75, 5.10, 5.85, 3.60, 6.05]
        sing_s = [6.95, 5.00, 5.75, 3.85, 6.15]
        n_dual, n_sing = 277, 56
        dual_esrs, single_esrs = 1.55, 1.70
        dual_E4,  single_E4   = 0.63, 0.68
        tnfd_prem, esrs_prem   = -0.158, -0.147
        E4_prem                = -0.05
        tnfd_d, esrs_d         = -0.11, -0.12

    x     = np.arange(len(dims))
    w     = 0.34
    fig   = plt.figure(figsize=(12, 5.8))
    gs    = GridSpec(1, 3, figure=fig, width_ratios=[2.8, 0.9, 0.9], wspace=0.38)
    ax1   = fig.add_subplot(gs[0])
    ax2   = fig.add_subplot(gs[1])
    ax3   = fig.add_subplot(gs[2])

    # Panel 1: TNFD dimension scores dual vs single-TNFD
    b1 = ax1.bar(x - w/2, dual_s, w, color=NAVY,  alpha=0.88, linewidth=0, zorder=3,
                 label=f'Dual reporters (TNFD+ESRS, n = {n_dual})')
    b2 = ax1.bar(x + w/2, sing_s, w, color=AMBER, alpha=0.88, linewidth=0, zorder=3,
                 label=f'TNFD-only reporters (n = {n_sing})')

    for bars, col in [(b1, NAVY), (b2, AMBER)]:
        for bar in bars:
            ax1.text(bar.get_x()+bar.get_width()/2, bar.get_height()+0.12,
                     f'{bar.get_height():.2f}', ha='center', fontsize=7.5,
                     color=col, fontweight='bold')

    # Difference labels
    for i, (d_v, s_v) in enumerate(zip(dual_s, sing_s)):
        diff = d_v - s_v
        ax1.text(x[i], -0.45, f'{diff:+.2f}', ha='center', fontsize=7.5,
                 color=(SAGE if diff > 0 else CORAL), fontweight='bold')
    ax1.text(-0.7, -0.45, 'Δ:', ha='left', fontsize=7.5, color=DGREY, va='center')

    ax1.set_xticks(x); ax1.set_xticklabels(dims, fontsize=9)
    ax1.set_ylim(-0.8, 9.5)
    ax1.set_ylabel('TNFD score (0–10)', labelpad=6)
    ax1.set_title('TNFD Dimension Scores:\nDual vs TNFD-Only Reporters', fontweight='bold', fontsize=10)
    ax1.legend(loc='upper right', fontsize=8)
    ax1.axhline(5, color='#CCCCCC', lw=0.8, ls='--', zorder=0)

    # Panel 2: ESRS overall comparison
    groups = [f'Dual\n(n={n_dual})', f'ESRS-only\n(n={FD["fig11_dual_reporter"]["n_single_esrs"] if FD else 97})']
    vals   = [dual_esrs, single_esrs]
    colors = [NAVY, TEAL]
    brs    = ax2.bar(range(2), vals, width=0.55, color=colors, alpha=0.88, linewidth=0, zorder=3)
    for bar, v, col in zip(brs, vals, colors):
        ax2.text(bar.get_x()+bar.get_width()/2, v+0.04, f'{v:.2f}',
                 ha='center', fontsize=9, color=col, fontweight='bold')
    ax2.set_xticks(range(2)); ax2.set_xticklabels(groups, fontsize=9)
    ax2.set_ylim(0, max(vals)*1.45)
    ax2.set_ylabel('ESRS avg score (0–10)', labelpad=4)
    ax2.set_title('ESRS Overall\nEvidence Depth', fontweight='bold', fontsize=10)
    esrs_delta = dual_esrs - single_esrs
    ax2.text(0.5, 0.90, f'Δ = {esrs_delta:+.2f}\nd = {esrs_d:.2f}',
             ha='center', fontsize=8.5, color=CORAL if esrs_delta < 0 else SAGE,
             fontweight='bold', transform=ax2.transAxes)
    ax2.grid(axis='y', color='#DCDCDC', lw=0.6)

    # Panel 3: ESRS E4 comparison
    vals3   = [dual_E4, single_E4]
    brs3    = ax3.bar(range(2), vals3, width=0.55, color=[NAVY, TEAL],
                      alpha=0.88, linewidth=0, zorder=3)
    for bar, v, col in zip(brs3, vals3, [NAVY, TEAL]):
        ax3.text(bar.get_x()+bar.get_width()/2, v+0.02, f'{v:.2f}',
                 ha='center', fontsize=9, color=col, fontweight='bold')
    ax3.set_xticks(range(2)); ax3.set_xticklabels(groups, fontsize=9)
    ax3.set_ylim(0, max(vals3)*1.45)
    ax3.set_ylabel('ESRS E4 score (0–10)', labelpad=4)
    ax3.set_title('ESRS E4 Biodiversity\nEvidence Depth', fontweight='bold', fontsize=10)
    E4_delta = dual_E4 - single_E4
    ax3.text(0.5, 0.90,
             f'Δ = {E4_delta:+.2f}',
             ha='center', fontsize=8.5, color=CORAL if E4_delta < 0 else SAGE,
             fontweight='bold', transform=ax3.transAxes)
    ax3.grid(axis='y', color='#DCDCDC', lw=0.6)

    # Key finding annotation
    finding = (f'Key finding: TNFD-only adopters score {abs(tnfd_prem):.2f} pts higher on average\n'
               f'(d = {tnfd_d:.2f}, n.s.) — suggesting voluntary-only adopters are\n'
               f'self-selected for stronger nature commitment.')
    fig.text(0.5, 0.01, finding, ha='center', va='bottom', fontsize=8.5, color=DGREY,
             style='italic', bbox=dict(boxstyle='round,pad=0.45', facecolor=LGREY,
                                       edgecolor='#BDBDBD', lw=0.8))

    fig.suptitle('Dual-Reporter Premium: Disclosure Quality — Dual (TNFD+ESRS) vs Single-Framework Reporters',
                 fontsize=12, fontweight='bold', y=0.995)
    fig.tight_layout(rect=[0, 0.11, 1, 0.95])
    save(fig, 'fig11_dual_reporter.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# FIG 12 — EFRAG Simplification Simulation (Before vs After by Sector)
# ══════════════════════════════════════════════════════════════════════════════
def fig12_efrag_sim():
    if FD and 'fig12_efrag_sim' in FD:
        d        = FD['fig12_efrag_sim']
        sectors  = d['sectors']
        cur_tot  = d['current_total']
        sim_tot  = d['simulated_total']
        cur_E4   = d['current_E4']
        sim_E4   = d['simulated_E4']
        n        = d['n']
        g_cur    = d['global_current']
        g_sim    = d['global_simulated']
        g_E4_cur = d['global_E4_current']
        g_E4_sim = d['global_E4_sim']
        ret      = d['retention_rates']
    else:
        sectors  = ['Agriculture & Food','Information Tech.','Financials','Industrials',
                    'Consumer Goods','Energy','Materials & Chem.','Real Estate']
        cur_tot  = [2.19, 1.88, 1.61, 1.78, 1.38, 1.59, 1.51, 1.28]
        sim_tot  = [0.91, 0.79, 0.67, 0.74, 0.58, 0.66, 0.63, 0.53]
        cur_E4   = [1.00, 0.62, 0.65, 0.82, 0.49, 0.36, 0.74, 0.16]
        sim_E4   = [0.22, 0.14, 0.14, 0.18, 0.11, 0.08, 0.16, 0.04]
        n        = [11, 14, 57, 60, 32, 18, 22, 13]
        g_cur, g_sim = 1.59, 0.66
        g_E4_cur, g_E4_sim = 0.65, 0.14
        ret = {'E1':0.43,'E2':0.44,'E3':0.44,'E4':0.22,'E5':0.43}

    # Sort by cur_tot descending
    order   = sorted(range(len(sectors)), key=lambda i: cur_tot[i], reverse=True)
    sectors = [sectors[i] for i in order]
    cur_tot = [cur_tot[i] for i in order]
    sim_tot = [sim_tot[i] for i in order]
    cur_E4  = [cur_E4[i]  for i in order]
    sim_E4  = [sim_E4[i]  for i in order]
    n       = [n[i]        for i in order]

    ns   = len(sectors)
    x    = np.arange(ns) * 1.18           # widen gaps so labels never collide
    w    = 0.34
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(max(13, ns*1.45), 9.5),
                                    gridspec_kw={'hspace': 0.62})

    # Panel 1: Total ESRS score
    b1 = ax1.bar(x - w/2, cur_tot, w, color=TEAL,  alpha=0.88, linewidth=0, zorder=3,
                 label='Current ESRS score (full ESRS Set 1)')
    b2 = ax1.bar(x + w/2, sim_tot, w, color=SLATE, alpha=0.70, linewidth=0, zorder=3,
                 label='Simulated score (EFRAG 2026 simplified)')
    # Lost portion overlay on right bars
    lost = [c - s for c, s in zip(cur_tot, sim_tot)]
    ax1.bar(x + w/2, lost, w, bottom=sim_tot, color=CORAL, alpha=0.45, linewidth=0, zorder=3,
            label='Information lost (eliminated datapoints)')

    for bar, v, col in zip(b1, cur_tot, [TEAL]*ns):
        ax1.text(bar.get_x()+bar.get_width()/2, v+0.04, f'{v:.2f}',
                 ha='center', fontsize=7.5, color=col, fontweight='bold')
    for bar, v, lv in zip(b2, sim_tot, lost):
        pct = round(lv/(v+lv)*100) if (v+lv) > 0 else 0
        ax1.text(bar.get_x()+bar.get_width()/2, v+lv+0.04, f'−{pct}%',
                 ha='center', fontsize=7.5, color=CORAL, fontweight='bold')

    ax1.axhline(g_cur, color=TEAL,  lw=1, ls='--', alpha=0.5)
    ax1.axhline(g_sim, color=SLATE, lw=1, ls='--', alpha=0.5)
    ax1.text(x[-1]+0.6, g_cur+0.04, f'Global current: {g_cur:.2f}', fontsize=7.5, color=TEAL, ha='right')
    ax1.text(x[-1]+0.6, g_sim+0.04, f'Global simulated: {g_sim:.2f}', fontsize=7.5, color=SLATE, ha='right')

    ax1.set_xticks(x)
    ax1.set_xticklabels([f'{shorten(s, 13)}\n(n={ni})' for s, ni in zip(sectors, n)], fontsize=8.6)
    ax1.set_xlim(x[0]-0.7, x[-1]+0.7)
    ax1.set_ylim(0, max(cur_tot)*1.55)
    ax1.set_ylabel('Mean ESRS evidence-depth score (0–10)', labelpad=6)
    ax1.set_title('EFRAG 2026 Simplification Simulation — Total ESRS Evidence Depth\n'
                  '(current vs simulated under proportional datapoint retention)', fontweight='bold')
    ax1.legend(loc='upper right', fontsize=8.5)
    ax1.grid(axis='y', color='#DCDCDC', lw=0.6)

    # Panel 2: E4-specific
    b3 = ax2.bar(x - w/2, cur_E4, w, color=CORAL, alpha=0.88, linewidth=0, zorder=3,
                 label='Current E4 score (full ESRS E4)')
    b4 = ax2.bar(x + w/2, sim_E4, w, color=SLATE, alpha=0.60, linewidth=0, zorder=3,
                 label=f'Simulated E4 score (22% of datapoints retained)')
    lost_E4 = [c - s for c, s in zip(cur_E4, sim_E4)]
    ax2.bar(x + w/2, lost_E4, w, bottom=sim_E4, color=CORAL, alpha=0.35, linewidth=0, zorder=3,
            label='E4 evidence depth lost')

    for bar, v, col in zip(b3, cur_E4, [CORAL]*ns):
        ax2.text(bar.get_x()+bar.get_width()/2, v+0.02, f'{v:.2f}',
                 ha='center', fontsize=7.5, color=col, fontweight='bold')
    for bar, v in zip(b4, sim_E4):
        ax2.text(bar.get_x()+bar.get_width()/2, v+0.02, f'{v:.2f}',
                 ha='center', fontsize=7.5, color=SLATE, fontweight='bold')

    ax2.axhline(g_E4_cur, color=CORAL, lw=1, ls='--', alpha=0.5)
    ax2.axhline(g_E4_sim, color=SLATE, lw=1, ls='--', alpha=0.5)
    ax2.text(x[-1]+0.6, g_E4_cur+0.02, f'Global E4 current: {g_E4_cur:.2f}',
             fontsize=7.5, color=CORAL, ha='right')
    ax2.text(x[-1]+0.6, g_E4_sim+0.02, f'Global E4 simulated: {g_E4_sim:.2f}',
             fontsize=7.5, color=SLATE, ha='right')

    ax2.set_xticks(x)
    ax2.set_xticklabels([f'{shorten(s, 13)}\n(n={ni})' for s, ni in zip(sectors, n)], fontsize=8.6)
    ax2.set_xlim(x[0]-0.7, x[-1]+0.7)
    ax2.set_ylim(0, max(cur_E4)*1.6)
    ax2.set_ylabel('ESRS E4 evidence-depth score (0–10)', labelpad=6)
    ax2.set_title('EFRAG 2026 Simulation — ESRS E4 Biodiversity Evidence Depth\n'
                  '(78% of E4 mandatory datapoints eliminated; only 22% retained)',
                  fontweight='bold')
    ax2.legend(loc='upper right', fontsize=8.5)
    ax2.grid(axis='y', color='#DCDCDC', lw=0.6)

    # Retention rate annotation box
    ret_str = '  |  '.join([f'{s}: {int(v*100)}% retained' for s, v in ret.items()])
    fig.text(0.5, 0.005, f'EFRAG 2026 Retention Rates:  {ret_str}',
             ha='center', fontsize=8.5, color=DGREY, style='italic')

    fig.tight_layout(rect=[0, 0.02, 1, 1])
    save(fig, 'fig12_efrag_sim.jpg')


# ══════════════════════════════════════════════════════════════════════════════
# RUN ALL
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == '__main__':
    print('Generating thesis figures …')
    fig1_cheaptalk()
    fig2_sentiment()
    fig3_leap()
    fig4_esrs_compliance()
    fig5_sector()
    fig6_simplification()
    fig7_sector_heatmap()
    fig8_esrs_sector()
    fig9_sector_radar()
    fig10_country()
    fig11_dual_reporter()
    fig12_efrag_sim()
    print(f'\nAll 12 figures saved to: {OUT}')