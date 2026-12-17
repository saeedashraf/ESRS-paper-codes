"""
score_llm.py -- Revision-1 LLM re-run for ERL-125720 (Table 5 and Table 6).

Two tasks, run separately:

  credibility  Scores every company-year on the three disclosure-credibility
               dimensions (commitment, specificity, legal enforceability) with
               GPT-4o and the rubrics of supplementary S3, identically for both
               frameworks:
                 TNFD arm  the 14 retrieval-grounded askNature answers
                           (question + answer; the tool's own <analysis> and
                           <score> are NOT shown to the model)
                 ESRS arm  the impact- and financial-materiality passages of
                           the ESRS Alignment Tool double-materiality export
               Each company-year is scored --reps times (default 3) and the
               scores are averaged downstream; SD > 0.15 is flagged, as in the
               paper's protocol.        -> out/credibility_scores.csv

  sentiment    Classifies every double-materiality passage as C2N-positive,
               C2N-negative, N2C-risk, N2C-opportunity or neutral/procedural
               (taxonomy of section 3.5), in batches.
                                        -> out/sentiment_labels.csv

The script only needs the Python standard library (3.9+). It is resumable:
re-running skips work already in the output file. Your API key is read from
the OPENAI_API_KEY environment variable and is never written to disk.

Usage (run in YOUR OWN terminal, from this folder):

  export OPENAI_API_KEY="sk-..."            # macOS / Linux
  python3 score_llm.py --data ~/Downloads/Stoxx-600-Comparison-tool-main --task credibility --dry-run
  python3 score_llm.py --data ~/Downloads/Stoxx-600-Comparison-tool-main --task credibility --limit 5
  python3 score_llm.py --data ~/Downloads/Stoxx-600-Comparison-tool-main --task credibility
  python3 score_llm.py --data ~/Downloads/Stoxx-600-Comparison-tool-main --task sentiment

  --dry-run   counts items and estimates tokens and cost; no API calls
  --limit N   only the first N company-years per framework (a test run)
  --reps N    scoring replicates per company-year (default 3)
  --years     default 2023 2024 2025
  --workers   parallel requests (default 6; lower it if you hit rate limits)
  --sample F  only a fixed, reproducible fraction F of company-years (e.g. 0.1);
              the same items are drawn every time
  --model M   another OpenAI model (e.g. gpt-4-turbo for the inter-model
              agreement check); results go to a separate file
"""
import argparse, csv, hashlib, json, os, random, sys, threading, time
import urllib.request, urllib.error
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

MODEL = 'gpt-4o-2024-08-06'          # as reported in section 3.5
TEMPERATURE = 0.0
API_URL = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1') + '/chat/completions'
MAX_CHARS = 120000                   # per company-year context cap (~30k tokens); passages
                                     # are in page order, so truncation trims the report end
                                     # evenly across impact and financial materiality
DEFAULT_MODEL = MODEL
PRICES = {'gpt-4o-2024-08-06': (2.50, 10.00), 'gpt-4-turbo': (10.00, 30.00)}  # USD per 1M tokens in/out

TNFD_DIRS = {'2023': 'TNFD/xml_outputs_23', '2024': 'TNFD/xml_outputs_24', '2025': 'TNFD/xml_outputs_25'}
ESRS_DIRS = {'2023': 'ESRS/xml_output_23', '2024': 'ESRS/xml_outputs_24', '2025': 'ESRS/xml_outputs_25'}

# ----------------------------------------------------------------- prompts (supplementary S3)
SYSTEM_CRED = (
    "You are an expert sustainability disclosure analyst with deep knowledge of the TNFD "
    "framework, ESRS E4, and biodiversity reporting standards. Your task is to evaluate the "
    "quality of corporate nature-related disclosures. You will be provided with relevant "
    "passages retrieved from a company's sustainability report. For each dimension, provide: "
    "(1) a score from 0 to 100 based on the rubric below, (2) a one-sentence evidence-based "
    "justification citing specific retrieved passages, and (3) a classification of the primary "
    "C2N/N2C sentiment of the most relevant passage.\n\n"
    "COMMITMENT rubric (forward-looking, time-bound commitments on nature-related issues):\n"
    "0-20: No commitments; purely descriptive statements\n"
    "21-40: Vague pledges without targets or timelines\n"
    "41-60: General targets without quantification\n"
    "61-80: Quantified targets with timelines but without baselines or verification mechanisms\n"
    "81-100: Science-aligned, quantified, time-bound commitments with external verification or board accountability\n\n"
    "SPECIFICITY rubric (geographic, metric, and operational specificity of nature-related information):\n"
    "0-20: Sector-generic language, no company-specific data\n"
    "21-40: Some company-specific references, no quantification\n"
    "41-60: Quantified metrics without site-level granularity\n"
    "61-80: Site-specific or supply-chain-specific quantification\n"
    "81-100: Geo-referenced, species-level, or ecosystem-specific data with methodology disclosure\n\n"
    "LEGAL ENFORCEABILITY rubric (legal accountability mechanisms embedded in disclosed commitments):\n"
    "0-20: No accountability; marketing language only\n"
    "21-40: Internal governance references (board awareness)\n"
    "41-60: External reporting obligations acknowledged\n"
    "61-80: Third-party audit or assurance of nature metrics\n"
    "81-100: Regulatory compliance commitment with legal consequences; contractual supply-chain nature requirements\n\n"
    "C2N/N2C categories: C2N-positive (company activities benefit nature), C2N-negative "
    "(company activities harm nature), N2C-risk (nature condition poses risk to the company), "
    "N2C-opportunity (nature creates business opportunity), neutral/procedural.\n\n"
    "Return ONLY a JSON object with exactly these keys:\n"
    '{"commitment": {"score": int, "justification": str}, '
    '"specificity": {"score": int, "justification": str}, '
    '"enforceability": {"score": int, "justification": str}, '
    '"primary_sentiment": one of ["C2N-positive","C2N-negative","N2C-risk","N2C-opportunity","neutral/procedural"]}'
)

SYSTEM_SENT = (
    "You classify passages from corporate sustainability reports into exactly one of five "
    "nature-related categories:\n"
    "C2N-positive: company activities benefit nature (restoration, conservation, reduced pressure).\n"
    "C2N-negative: company activities harm nature (emissions, land conversion, pollution, "
    "biodiversity loss caused or contributed to by the company).\n"
    "N2C-risk: the condition of nature poses a risk to the company (dependency, physical or "
    "transition risk arising from nature).\n"
    "N2C-opportunity: nature creates a business opportunity for the company.\n"
    "neutral/procedural: governance, process, methodology or other text with no directional "
    "nature content.\n"
    "Base the label only on the passage text. Return ONLY a JSON object "
    '{"labels": [{"id": int, "label": str}, ...]} with one entry per passage id.'
)
SENT_LABELS = {'C2N-positive', 'C2N-negative', 'N2C-risk', 'N2C-opportunity', 'neutral/procedural'}
PROMPT_HASH = hashlib.sha256((SYSTEM_CRED + SYSTEM_SENT).encode()).hexdigest()[:12]


# ----------------------------------------------------------------- data
def load_tnfd(base, years):
    items = []
    for y in years:
        d = os.path.join(base, TNFD_DIRS[y])
        for f in sorted(os.listdir(d)):
            if not f.endswith('.xml'):
                continue
            r = ET.parse(os.path.join(d, f)).getroot()
            res = r.find('tnfd_results')
            parts = []
            for i in range(1, 15):
                el = res.find(f'tnfd_{i}') if res is not None else None
                if el is None:
                    continue
                q = (el.findtext('question') or '').strip()
                a = (el.findtext('answer') or '').strip()
                parts.append(f'[TNFD Q{i}] {q}\n{a}')
            items.append(dict(framework='TNFD', company_id=r.attrib.get('company', ''), year=y,
                              text='\n\n'.join(parts)))
    return items


def dm_passages(path):
    r = ET.parse(path).getroot()
    out, seen = [], set()
    for tree in ('impact_materiality', 'financial_materiality'):
        node = r.find(tree)
        if node is None:
            continue
        for ev in node.iter('evidence'):
            t = (ev.findtext('text') or '').strip()
            if t and t not in seen:
                seen.add(t)
                out.append(dict(tree=tree.split('_')[0], page=ev.findtext('page_number') or '', text=t))
    return r.attrib.get('company', ''), out


def _page(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 1e9


def load_esrs(base, years):
    items = []
    for y in years:
        d = os.path.join(base, ESRS_DIRS[y])
        for f in sorted(os.listdir(d)):
            if not f.endswith('_double_materiality.xml'):
                continue
            cid, ps = dm_passages(os.path.join(d, f))
            ps.sort(key=lambda p: _page(p['page']))
            text = '\n'.join(f'[{p["tree"]}, p.{p["page"]}] {p["text"]}' for p in ps)
            items.append(dict(framework='ESRS', company_id=cid, year=y, text=text, passages=ps))
    return items


# ----------------------------------------------------------------- API
def call(system, user, key, max_tokens):
    body = json.dumps(dict(model=MODEL, temperature=TEMPERATURE, max_tokens=max_tokens,
                           response_format={'type': 'json_object'},
                           messages=[{'role': 'system', 'content': system},
                                     {'role': 'user', 'content': user}])).encode()
    for attempt in range(8):
        req = urllib.request.Request(API_URL, data=body, method='POST', headers={
            'Authorization': f'Bearer {key}', 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                d = json.loads(resp.read())
            return json.loads(d['choices'][0]['message']['content']), d.get('usage', {})
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(min(60, 2 ** attempt + random.random()))
                continue
            raise RuntimeError(f'HTTP {e.code}: {e.read()[:300]!r}')
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError):
            time.sleep(min(60, 2 ** attempt + random.random()))
    raise RuntimeError('gave up after 8 attempts')


def clip(text):
    return (text, 0) if len(text) <= MAX_CHARS else (text[:MAX_CHARS], 1)


# ----------------------------------------------------------------- tasks
CRED_FIELDS = ['framework', 'company_id', 'year', 'rep', 'com', 'spe', 'enf', 'primary_sentiment',
               'com_just', 'spe_just', 'enf_just', 'n_chars', 'truncated', 'model', 'prompt_hash',
               'tokens_in', 'tokens_out', 'timestamp']


def _norm(k):
    return ''.join(ch for ch in str(k).lower() if ch.isalpha())


DIM_KEYS = {'com': ('commitment',), 'spe': ('specificity',),
            'enf': ('enforceability', 'legalenforceability', 'legal')}


def parse_cred(res):
    """Extract (score, justification) per dimension, tolerating key variants
    ('Specificity', 'legal_enforceability', nesting under 'scores', bare ints)."""
    flat = {}

    def walk(d, depth=0):
        if not isinstance(d, dict) or depth > 2:
            return
        for k, v in d.items():
            flat.setdefault(_norm(k), v)
            if isinstance(v, dict):
                walk(v, depth + 1)
    walk(res)
    out = {}
    for dim, names in DIM_KEYS.items():
        v = next((flat[n] for n in names if n in flat), None)
        score = just = None
        if isinstance(v, dict):
            score = v.get('score', v.get('Score'))
            just = v.get('justification', v.get('Justification'))
        elif isinstance(v, (int, float, str)):
            score = v
        try:
            score = int(round(float(score))) if score not in (None, '') else None
        except (TypeError, ValueError):
            score = None
        out[dim] = (score if score is None or 0 <= score <= 100 else None, just)
    sent = flat.get('primarysentiment')
    return out, sent if isinstance(sent, str) else None


def run_credibility(items, args, key, out_path):
    done = set()
    raw_path = out_path.replace('.csv', '_raw.jsonl')
    if os.path.exists(out_path):
        with open(out_path, newline='', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
        complete = [r for r in rows if r.get('com') and r.get('spe') and r.get('enf')]
        if len(complete) < len(rows):
            # incomplete rows are removed so that they are scored again
            with open(out_path, 'w', newline='', encoding='utf-8') as f:
                w0 = csv.DictWriter(f, fieldnames=CRED_FIELDS, extrasaction='ignore')
                w0.writeheader(); w0.writerows(complete)
            print(f'removed {len(rows) - len(complete)} incomplete rows; they will be scored again')
        done = {(r['framework'], r['company_id'], r['year'], r['rep']) for r in complete}
    jobs = [(it, rep) for it in items for rep in range(1, args.reps + 1)
            if (it['framework'], it['company_id'], it['year'], str(rep)) not in done]
    print(f'credibility: {len(jobs)} calls to make ({len(done)} already done)')
    if not jobs:
        return
    lock = threading.Lock()
    new = not os.path.exists(out_path)
    f = open(out_path, 'a', newline='', encoding='utf-8')
    w = csv.DictWriter(f, fieldnames=CRED_FIELDS)
    if new:
        w.writeheader()
    raw = open(raw_path, 'a', encoding='utf-8')

    def work(job):
        it, rep = job
        text, trunc = clip(it['text'])
        user = (f"Framework of the retrieved material: {it['framework']}. "
                f"Company: {it['company_id']}. Reporting year: FY{it['year']}.\n\n"
                f"Retrieved passages:\n{text}")
        tin = tout = 0
        for attempt in range(3):            # re-ask if a dimension is still missing
            res, usage = call(SYSTEM_CRED, user, key, 600)
            tin += usage.get('prompt_tokens') or 0; tout += usage.get('completion_tokens') or 0
            with lock:
                raw.write(json.dumps(dict(framework=it['framework'], company_id=it['company_id'],
                                          year=it['year'], rep=rep, attempt=attempt + 1, model=MODEL,
                                          response=res), ensure_ascii=False) + '\n'); raw.flush()
            d, sent = parse_cred(res)
            if all(d[k][0] is not None for k in d):
                break
        return dict(framework=it['framework'], company_id=it['company_id'], year=it['year'], rep=rep,
                    com=d['com'][0], spe=d['spe'][0], enf=d['enf'][0], primary_sentiment=sent,
                    com_just=d['com'][1], spe_just=d['spe'][1], enf_just=d['enf'][1],
                    n_chars=len(it['text']), truncated=trunc, model=MODEL, prompt_hash=PROMPT_HASH,
                    tokens_in=tin, tokens_out=tout, timestamp=time.strftime('%Y-%m-%dT%H:%M:%S'))

    n_ok = n_err = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, j): j for j in jobs}
        for fut in as_completed(futs):
            try:
                row = fut.result()
                with lock:
                    w.writerow(row); f.flush()
                n_ok += 1
            except Exception as e:  # noqa: BLE001
                n_err += 1
                it, rep = futs[fut]
                print(f'  ERROR {it["framework"]} {it["company_id"]} {it["year"]} rep{rep}: {e}', file=sys.stderr)
            if (n_ok + n_err) % 25 == 0:
                print(f'  {n_ok + n_err}/{len(jobs)} done ({n_err} errors)')
    f.close(); raw.close()
    print(f'credibility finished: {n_ok} written, {n_err} errors (re-run to retry errors and incomplete rows)')


SENT_FIELDS = ['company_id', 'year', 'passage_idx', 'tree', 'page', 'label', 'model', 'prompt_hash', 'timestamp']


def run_sentiment(items, args, key, out_path, batch=25):
    done = set()
    if os.path.exists(out_path):
        with open(out_path, newline='', encoding='utf-8') as f:
            done = {(r['company_id'], r['year'], r['passage_idx']) for r in csv.DictReader(f)}
    jobs = []
    for it in items:
        ps = [(i, p) for i, p in enumerate(it['passages']) if (it['company_id'], it['year'], str(i)) not in done]
        for k in range(0, len(ps), batch):
            jobs.append((it, ps[k:k + batch]))
    print(f'sentiment: {len(jobs)} batch calls to make ({len(done)} passages already done)')
    if not jobs:
        return
    lock = threading.Lock()
    new = not os.path.exists(out_path)
    f = open(out_path, 'a', newline='', encoding='utf-8')
    w = csv.DictWriter(f, fieldnames=SENT_FIELDS)
    if new:
        w.writeheader()

    def work(job):
        it, chunk = job
        user = 'Classify each passage.\n\n' + '\n\n'.join(f'[id {i}] {p["text"][:2000]}' for i, p in chunk)
        res, _ = call(SYSTEM_SENT, user, key, 40 * len(chunk) + 50)
        got = {int(x['id']): x['label'] for x in res.get('labels', []) if 'id' in x}
        ts = time.strftime('%Y-%m-%dT%H:%M:%S')
        return [dict(company_id=it['company_id'], year=it['year'], passage_idx=i, tree=p['tree'], page=p['page'],
                     label=got.get(i) if got.get(i) in SENT_LABELS else 'INVALID',
                     model=MODEL, prompt_hash=PROMPT_HASH, timestamp=ts) for i, p in chunk]

    n = 0
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for fut in as_completed([ex.submit(work, j) for j in jobs]):
            try:
                rows = fut.result()
                with lock:
                    w.writerows(rows); f.flush()
            except Exception as e:  # noqa: BLE001
                print(f'  ERROR batch: {e}', file=sys.stderr)
            n += 1
            if n % 50 == 0:
                print(f'  {n}/{len(jobs)} batches done')
    f.close()
    print('sentiment finished (re-run to retry any failed batches)')


# ----------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--data', required=True, help='path to Stoxx-600-Comparison-tool-main')
    ap.add_argument('--task', choices=['credibility', 'sentiment'], required=True)
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out'))
    ap.add_argument('--years', nargs='+', default=['2023', '2024', '2025'])
    ap.add_argument('--reps', type=int, default=3)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--workers', type=int, default=6)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--sample', type=float, default=0.0)
    ap.add_argument('--model', default=DEFAULT_MODEL)
    args = ap.parse_args()
    global MODEL
    MODEL = args.model
    suffix = '' if MODEL == DEFAULT_MODEL else '_' + MODEL.replace('/', '-')
    base = os.path.expanduser(args.data)
    os.makedirs(args.out, exist_ok=True)

    esrs = load_esrs(base, args.years)
    tnfd = load_tnfd(base, args.years) if args.task == 'credibility' else []
    if args.limit:
        esrs, tnfd = esrs[:args.limit], tnfd[:args.limit]
    if args.sample:
        keep = lambda it: int(hashlib.sha256(f"{it['framework']}|{it['company_id']}|{it['year']}".encode())
                              .hexdigest()[:8], 16) / 0xFFFFFFFF < args.sample
        esrs, tnfd = [i for i in esrs if keep(i)], [i for i in tnfd if keep(i)]

    if args.task == 'credibility':
        items = tnfd + esrs
        done = set()
        cp = os.path.join(args.out, f'credibility_scores{suffix}.csv')
        if os.path.exists(cp):
            with open(cp, newline='', encoding='utf-8') as f:
                done = {(r['framework'], r['company_id'], r['year'], r['rep']) for r in csv.DictReader(f)
                        if r.get('com') and r.get('spe') and r.get('enf')}
        todo = [(i, rep) for i in items for rep in range(1, args.reps + 1)
                if (i['framework'], i['company_id'], i['year'], str(rep)) not in done]
        chars = sum(min(len(i['text']), MAX_CHARS) + len(SYSTEM_CRED) for i, _ in todo)
        calls = len(todo)
        print(f'Remaining calls: {calls} ({len(done)} complete scores already on file)')
        out_tok = calls * 350
        print(f'TNFD company-years: {len(tnfd)}  ESRS company-years (with DM export): {len(esrs)}  '
              f'reps: {args.reps}  truncated at {MAX_CHARS} chars: {sum(len(i["text"]) > MAX_CHARS for i in items)}')
    else:
        items = esrs
        n_p = sum(len(i['passages']) for i in items)
        calls = sum((len(i['passages']) + 24) // 25 for i in items)
        chars = sum(sum(min(len(p['text']), 2000) for p in i['passages']) for i in items) + calls * len(SYSTEM_SENT)
        out_tok = n_p * 12
        print(f'ESRS company-years: {len(items)}  passages: {n_p}  batch calls: {calls}')
    tok_in = chars / 4
    p_in, p_out = PRICES.get(MODEL, PRICES[DEFAULT_MODEL])
    print(f'Estimated: ~{tok_in / 1e6:.1f}M input tokens, ~{out_tok / 1e6:.2f}M output tokens, '
          f'~USD {tok_in / 1e6 * p_in + out_tok / 1e6 * p_out:,.0f} at {MODEL} list prices.')
    if args.dry_run:
        return

    key = os.environ.get('OPENAI_API_KEY', '').strip()
    if not key:
        sys.exit('OPENAI_API_KEY is not set. Run:  export OPENAI_API_KEY="sk-..."  and try again.')
    if args.task == 'credibility':
        run_credibility(items, args, key, os.path.join(args.out, f'credibility_scores{suffix}.csv'))
    else:
        run_sentiment(items, args, key, os.path.join(args.out, f'sentiment_labels{suffix}.csv'))


if __name__ == '__main__':
    main()
