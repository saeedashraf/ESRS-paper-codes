"""
intermodel_icc.py -- Table S4, inter-model row: GPT-4o vs a second model on the
fixed 10% subsample (score_llm.py --sample 0.1), and the ESRS-minus-TNFD
premium under each model on the same company-years.

GPT-4-turbo was shut down by OpenAI on 23 October 2026; the second model is
gpt-4.1-2025-04-14, run with the same prompt, input and settings.
Source: OpenAI API deprecations page, entry "2026-04-22: Legacy GPT model
snapshots" (announced 22 April 2026; "Access to these models was shut down on
October 23, 2026"; gpt-4-turbo / gpt-4-turbo-2024-04-09, recommended
replacement gpt-5.6-sol), https://developers.openai.com/api/docs/deprecations
(accessed 29 October 2026).

ICC(2,1) = two-way random effects, absolute agreement, single rater, with the
McGraw & Wong (1996) 95% CI. Requires numpy and scipy.

Usage: python3 intermodel_icc.py [out_dir] [second_model_csv]
"""
import csv, json, os, sys
import numpy as np
from scipy import stats

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out')
SECOND = sys.argv[2] if len(sys.argv) > 2 else 'credibility_scores_gpt-4.1-2025-04-14.csv'
A = {(r['framework'], r['company_id'], r['year']): r for r in csv.DictReader(open(os.path.join(OUT, 'credibility_scores.csv'))) if r['rep'] == '1'}
B = {(r['framework'], r['company_id'], r['year']): r for r in csv.DictReader(open(os.path.join(OUT, SECOND)))}
keys = sorted(k for k in B if int(B[k]['n_chars']) > 0 and k in A and int(A[k]['n_chars']) > 0)


def icc21(Y):
    n, k = Y.shape; gm = Y.mean()
    MSR = k * ((Y.mean(1) - gm) ** 2).sum() / (n - 1)
    MSC = n * ((Y.mean(0) - gm) ** 2).sum() / (k - 1)
    MSE = ((Y - Y.mean(1, keepdims=True) - Y.mean(0, keepdims=True) + gm) ** 2).sum() / ((n - 1) * (k - 1))
    icc = (MSR - MSE) / (MSR + (k - 1) * MSE + k * (MSC - MSE) / n)
    a = k * icc / (n * (1 - icc)); b = 1 + k * icc * (n - 1) / (n * (1 - icc))
    v = (a * MSC + b * MSE) ** 2 / ((a * MSC) ** 2 / (k - 1) + (b * MSE) ** 2 / ((n - 1) * (k - 1)))
    Fs, Fi = stats.f.ppf(.975, n - 1, v), stats.f.ppf(.975, v, n - 1)
    lo = n * (MSR - Fs * MSE) / (Fs * (k * MSC + (k * n - k - n) * MSE) + n * MSR)
    hi = n * (Fi * MSR - MSE) / (k * MSC + (k * n - k - n) * MSE + n * Fi * MSR)
    return icc, lo, hi


R = dict(n=len(keys), n_tnfd=sum(k[0] == 'TNFD' for k in keys), n_esrs=sum(k[0] == 'ESRS' for k in keys), dims={})
for d in ['com', 'spe', 'enf']:
    Y = np.array([[int(A[k][d]) / 100, int(B[k][d]) / 100] for k in keys])
    i, lo, hi = icc21(Y)
    prem = lambda M, j: np.mean([Y[x, j] for x, k in enumerate(keys) if k[0] == 'ESRS']) - np.mean([Y[x, j] for x, k in enumerate(keys) if k[0] == 'TNFD'])
    R['dims'][d] = dict(icc=i, ci=[lo, hi], mean_gpt4o=Y[:, 0].mean(), mean_second=Y[:, 1].mean(),
                        mad=np.abs(Y[:, 1] - Y[:, 0]).mean(), premium_gpt4o=prem(A, 0), premium_second=prem(B, 1))
    print(f"{d}: ICC(2,1) {i:.2f} [{lo:.2f}, {hi:.2f}]  premium 4o {R['dims'][d]['premium_gpt4o']:+.3f}  second {R['dims'][d]['premium_second']:+.3f}")
json.dump(R, open(os.path.join(OUT, 'intermodel_icc.json'), 'w'), indent=1, default=float)
