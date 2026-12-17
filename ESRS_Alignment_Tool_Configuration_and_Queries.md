# ESRS Alignment Tool — Configuration, Query List and De‑duplication Rule

*Supplementary material for the paper. All values below were read directly from the production code base (`chatclimate-ai/ESRS-inspector`, branch `main`, November 2026) and from the guideline databases shipped with it. Where the repository README and the code disagree, the code is reported.*

---

## 1. System overview

The ESRS Alignment Tool (https://esrsalign.app) assesses a sustainability report (PDF) against three guideline sets:

| Module | Guideline source | Output |
|---|---|---|
| **ESRS topical evidence extraction (E1–E5)** | ESRS Delegated Act data‑point lists (`src/db/esrs_e1.csv` … `esrs_e5.csv`) | Literal evidence quotes with page numbers, each matched to the top‑k most similar ESRS data points |
| **Double materiality assessment** | WWF *Foundation* criteria (`src/db/wwf_foundations.json`: `impact_materiality_analysis`, `financial_materiality_analysis`) | Impact and financial materiality evidences matched to ESRS‑2 / E‑series data points |
| **Governance assessment** | WWF *Governance* criteria (`src/db/wwf_governance.json`: 5 governance levels) | Governance evidences matched per level; top‑3 levels by coverage, top‑10 evidence–guideline pairs each |

Every module follows the same two‑stage design:

1. **LLM extraction (Gemini, multimodal).** The *whole PDF* is uploaded once to the Google Gemini Files API and a single structured‑output prompt extracts verbatim evidence quotes with page numbers. No chunking/RAG is applied at this stage; the model reads the entire document.
2. **Embedding matching (OpenAI).** Each unique evidence is embedded and compared by cosine similarity to the pre‑embedded guideline data points; the top‑k matches above a similarity threshold are retained.

An optional third step produces an investor‑oriented narrative summary (Gemini, free text).

---

## 2. Model and runtime configuration

### 2.1 Large language model (extraction and summaries) — `conf/google/gemini.yaml`

| Parameter | Value |
|---|---|
| Model | `gemini-2.5-flash` |
| Temperature | **0.0** (deterministic decoding) |
| top_p | 0.95 |
| top_k | 20 |
| max_output_tokens (extraction calls) | 65 536 |
| Response format (extraction calls) | `application/json`, constrained by a JSON schema (`response_schema`) |
| Response format (summary calls) | `text/plain` |
| Document input | Native PDF upload via Gemini Files API (`client.files.upload`), polled until `ACTIVE`, deleted after the run |
| Priority levels (config only) | HIGH = 3, MEDIUM = 2, LOW = 1 |

### 2.2 Embedding model (semantic matching) — `conf/openai/embeddings.yaml`

| Parameter | Value |
|---|---|
| Model | `text-embedding-3-small` |
| Similarity metric | Cosine similarity (`sklearn.metrics.pairwise.cosine_similarity`) |
| Batch size (guideline embedding) | 100 |
| Parallel workers (guideline embedding) | 5 (`ThreadPoolExecutor`) |
| Guideline embedding cache | `./embeddings_cache/esrs_<code>_embeddings.pkl`, `wwf_<code>_embeddings.pkl` (pickle; embedded once per guideline set and reused) |
| Text embedded for each guideline | The data‑point **`Name`** (ESRS CSV) or **`description`** (WWF JSON) only |
| Text embedded for each evidence | The full literal evidence quote |

### 2.3 Matching parameters (API defaults; identical in web front end, internal API and public API)

| Parameter | Default | Allowed range | Where set |
|---|---|---|---|
| `top_k_matches` | **3** | 1–10 | `src/agent/api.py` (`DocumentProcessingRequest`), `public_api.py`, `frontend/src/lib/api-client.ts`, `compliance-data.ts`, `document-upload.tsx` |
| `min_similarity` | **0.3** | 0.0–1.0 | same |
| `match_to_guidelines` | `true` | — | same |

The web front end always calls the back end with `top_k_matches: 3, min_similarity: 0.3`. All results reported from the web application therefore use these values.

### 2.4 Hydra configuration tree — `conf/config.yaml`

```yaml
defaults:
  - parser: docling     # optional local PDF parser (src/parser/local.py) – NOT used by the alignment pipeline
  - google: gemini      # LLM
  - openai: embeddings  # embeddings
```

Note: the Docling parser configuration (`conf/parser/docling.yaml`: OCR on, table structure "accurate", EasyOCR en, confidence 0.6) ships with the repository for offline document conversion experiments, but the production alignment pipeline sends the PDF directly to Gemini and does not invoke Docling.

---

## 3. Pipeline and number of queries per standard

### 3.1 ESRS topical standards (E1–E5) — `EvidenceProcessor.analyze_document_for_standard()`

For **each** requested standard the tool performs:

| Step | Component | Calls | Notes |
|---|---|---|---|
| 1. Upload PDF | Gemini Files API | 1 upload | one per standard run (file deleted afterwards) |
| 2. **Preliminary evidence extraction** | Gemini `gemini-2.5-flash`, prompt `preliminary_evidence_retriever.jinja`, schema `preliminary_ts_analysis.json` | **1 LLM query** | whole document, JSON output `{preliminary_evidences:[{evidence,page_number}]}`; schema requires **≥ 50 items** |
| 3. Lenient validation | Pydantic (`PreliminaryEvidencesResponse`) | — | accepts alternative keys (`evidences`, `findings`, …), coerces page numbers, skips malformed items |
| 4. **De‑duplication** | code (§4) | — | exact, case‑insensitive text match |
| 5. **Semantic matching** | OpenAI `text-embedding-3-small` | **1 embedding query per unique evidence** (+ one‑off batch to embed the standard's data points, cached) | each evidence → top‑3 data points with cosine ≥ 0.3 |
| 6. (optional) Narrative summary | Gemini, prompt `summarize_climate_change_assessment.jinja` | 1 LLM query | free‑text Markdown; E1 only in the UI |

**So, per standard and per document: exactly one extraction LLM query, one embedding query per unique evidence, and (optionally) one summary LLM query.** There is no per‑reporting‑area or per‑data‑point LLM call in production.

> Implementation note. The repository also contains a second‑pass prompt (`evidence_retriever.jinja`, schema `ts_analysis.json`) that would ask the LLM to return exactly *N* alignment judgements (one per data point, with a 0/1 `alignment` flag and justification). Its builder `generate_evidence_prompt()` exists but is **not invoked** by any production entry point (`api.py`, `public_api.py`, `backend_with_agent.py`). Alignment to data points is therefore produced by embedding similarity, not by a second LLM judgement.

The guideline sets that each standard is matched against (rows with non‑empty `Name` and `Data Type`):

| Standard | Topic | Data points (matching targets) | Reporting areas (count of data points) |
|---|---|---|---|
| **E1** | Climate change | **56** | Governance 3 · Strategy 7 · Impact‑Risk‑Opportunity 16 · Transition 16 · Targets 2 · Metrics 12 |
| **E2** | Pollution | **48** | Governance 4 · Strategy 3 · Impact‑Risk‑Opportunity 2 · Targets 6 · Metrics 33 |
| **E3** | Water and marine resources | **30** | Governance 9 · Strategy 2 · Impact‑Risk‑Opportunity 3 · Targets 5 · Metrics 11 |
| **E4** | Biodiversity and ecosystems | **58** | Governance 11 · Strategy 18 · Impact‑Risk‑Opportunity 12 · Targets 10 · Metrics 7 |
| **E5** | Resource use and circular economy | **65** | Governance 3 · Strategy 1 · Impact‑Risk‑Opportunity 7 · Transition 1 · Targets 11 · Metrics 42 |
| S1 | Own workforce | 81 | Governance 30 · Strategy 11 · IRO 11 · Transition 2 · Targets 5 · Metrics 22 |
| S2 | Workers in the value chain | 51 | Governance 25 · Strategy 12 · IRO 9 · Targets 4 · Metrics 1 |
| S3 | Affected communities | 49 | Governance 24 · Strategy 13 · IRO 8 · Targets 4 |
| S4 | Consumers and end‑users | 47 | Governance 22 · Strategy 13 · IRO 8 · Targets 4 |
| BC | Business conduct (G1) | 43 | Governance 32 · Strategy 1 · Metrics 10 |

The LLM extraction endpoint accepts `E1`–`E5` only (`pattern="^E[1-5]$"`); S1–S4 and BC are present as guideline databases for the embedding matcher but have no topical extraction prompt. In the web application the upload flow runs **E1** automatically; E2–E5 are available through the API (`/analysis/esrs-evidence`, `/analyze/esrs-evidence`).

Each E‑standard prompt is instantiated with the six "context areas" from `src/agent/assets/env_topical_standards.json` (listed in Appendix A). These six bullet points per standard are the *only* standard‑specific content of the extraction query; the ESRS data‑point list is **not** shown to the LLM — it is used only as the embedding‑matching target.

### 3.2 Double materiality — `DoubleMaterialityAssessment.analyze_document_for_double_materiality()`

| Step | Calls |
|---|---|
| Upload PDF | 1 (shared by both extractions) |
| Impact‑materiality extraction (`wwf_impact_materiality_retriever.jinja`, schema `impact_materiality.json`, ≥ 40 items) | **1 LLM query** |
| Financial‑materiality extraction (`wwf_financial_materiality_retriever.jinja`, schema `financial_materiality.json`, ≥ 40 items) | **1 LLM query** (run in parallel with the above, `ThreadPoolExecutor(max_workers=2)`) |
| De‑duplication within and across categories (§4) | — |
| Embedding matching: impact evidences → `impact_materiality_analysis` (7 data points); financial evidences → `financial_materiality_analysis` (4 data points) | 1 embedding query per unique evidence |
| (optional) Narrative summary (`summarize_db_assessment.jinja`) | 1 LLM query |

Criteria shown to the LLM: 12 impact‑materiality criteria and 12 financial‑materiality criteria (Appendix B).

### 3.3 Governance — `GovernanceAssessment.analyze_document_for_governance()`

| Step | Calls |
|---|---|
| Upload PDF | 1 |
| Governance extraction (`wwf_governance_retriever.jinja`, schema `governance.json`, ≥ 40 items) — a single prompt listing all five levels and their 15 criteria | **1 LLM query** |
| Embedding matching of the *same* evidence list against each of the 5 governance levels (`board_level` 2 data points; `executive_management` 2; `other_management_and_supporting_level` 1; `incentives_and_remuneration` 1; `competencies_and_expertise` 1) | 5 matching runs; 1 embedding query per evidence per run |
| Ranking: top‑3 levels by coverage rate; within each, top‑10 evidence–guideline pairs by similarity | — |
| (optional) Narrative summary (`summarize_governance_assessment.jinja`) | 1 LLM query |

### 3.4 Summary of query counts per document

| Module | Gemini extraction queries | Gemini summary queries (optional) | Embedding queries |
|---|---|---|---|
| ESRS E‑standard (each) | 1 | 1 | *n*ᵤ (= number of unique evidences) |
| All five E‑standards | 5 | 5 | Σ *n*ᵤ |
| Double materiality | 2 | 1 | *n*ᵤ,impact + *n*ᵤ,financial |
| Governance | 1 | 1 | 5 × *n* |

---

## 4. De‑duplication rule

De‑duplication is applied at two levels.

### 4.1 Prompt level (soft)

Every extraction prompt instructs the model: *"Ensure each evidence is unique"* (ESRS) / *"Ensure each evidence is unique and not redundant"* (WWF). This is advisory only.

### 4.2 Code level (hard, deterministic)

After the LLM response is parsed, evidences are de‑duplicated by **exact string equality of the evidence text after whitespace stripping and lower‑casing**:

```python
seen = set()
unique = []
for ev in evidences:
    key = ev.get("evidence", "").strip().lower()
    if key and key not in seen:        # drop empty strings; keep first occurrence
        seen.add(key)
        unique.append(ev)
```

Properties of the rule:

* **Key** = normalised evidence text only. The page number is *not* part of the key, so the same quote reported on two pages is kept once (the first occurrence, with its page number).
* **Order‑preserving, first‑wins.** The LLM's output order is retained; later duplicates are discarded.
* **Exact match only.** No fuzzy, token‑overlap or embedding‑based near‑duplicate removal is performed; two quotes that differ by one character are both kept.
* **Empty quotes are discarded.**

Where it is applied:

| Module | Within‑category de‑dup | Cross‑category de‑dup |
|---|---|---|
| ESRS E1–E5 (`evidence_processor.py`) | yes, before embedding matching | n/a |
| Double materiality (`double_materiality_assessment.py`) | yes, for impact and for financial lists separately | yes — impact evidences are inserted first, then financial; a quote appearing in both lists is attributed to **impact** and removed from financial |
| Governance (`gorvernance.py`) | a `_remove_duplicates_from_evidences()` helper with the same rule exists but is **not called** in the governance path; the raw LLM list is matched directly | n/a |

### 4.3 What is *not* de‑duplicated at the matching stage

* A guideline data point may be matched by many evidences; matches are per evidence (top‑3, cosine ≥ 0.3) and are not made unique across evidences.
* Reported statistics: `coverage_rate` = (evidences with ≥ 1 match) / (unique evidences); `avg_matches_per_evidence` = total matches / unique evidences.

---

## 5. Prompt (query) inventory

| File (`src/agent/templates/`) | Used in production | Role | Output schema (`src/agent/tools/`) |
|---|---|---|---|
| `preliminary_evidence_retriever.jinja` | **yes** — E1–E5 extraction | exhaustive literal‑quote extraction for one standard | `preliminary_ts_analysis.json` (`minItems: 50`) |
| `wwf_impact_materiality_retriever.jinja` | **yes** — DM | literal quotes evidencing 12 impact‑materiality criteria | `impact_materiality.json` (`minItems: 40`) |
| `wwf_financial_materiality_retriever.jinja` | **yes** — DM | literal quotes evidencing 12 financial‑materiality criteria | `financial_materiality.json` (`minItems: 40`) |
| `wwf_governance_retriever.jinja` | **yes** — Governance | literal quotes evidencing 15 governance criteria in 5 levels | `governance.json` (`minItems: 40`) |
| `summarize_climate_change_assessment.jinja` | yes (optional) | investor‑oriented Markdown summary of an E1 run | free text |
| `summarize_db_assessment.jinja` | yes (optional) | investor‑oriented Markdown summary of a DM run | free text |
| `summarize_governance_assessment.jinja` | yes (optional) | narrative summary of top governance levels | free text |
| `evidence_retriever.jinja` | no (builder defined, never called) | second‑pass per‑data‑point 0/1 alignment with justification | `ts_analysis.json` |
| `dm_retriever.jinja` | no (`assess_dm.py` not wired to the API) | pre‑screen: which of E1–E5 are present | `dm_output.json` |

All extraction prompts share the same structure: role framing ("forensic document analyst"), the standard‑/criteria‑specific focus list, a step‑wise procedure (read full document → systematic analysis → extraction rules → quality standards → mandatory JSON output), and the rules *"extract the exact literal text … do not paraphrase"*, *"note the exact page number"*, *"be exhaustive"*, and *"ensure each evidence is unique"*.

The verbatim prompts as rendered for the production runs are reproduced in Appendix C.

---

## 6. Reproducibility notes

* Temperature 0.0 with schema‑constrained JSON output makes extraction near‑deterministic for a fixed model version; Gemini "flash" models are nonetheless updated by the provider, so the model string `gemini-2.5-flash` and the run date should be reported together.
* The guideline embeddings are computed once per guideline set and cached; evidence embeddings are computed per run.
* `top_k_matches = 3` and `min_similarity = 0.3` are the defaults used for all web‑application results.
* Processing time per standard is dominated by the single extraction call (typically 1–5 min for a 100–300 page report).

---

## Appendix A. Standard‑specific "context areas" injected into the E1–E5 extraction query

Source: `src/agent/assets/env_topical_standards.json`. These six bullets are the only standard‑specific content in the extraction prompt (see §3.1).

**E1 — Climate change.** *Covers greenhouse gas emissions, climate adaptation, and transition to a low‑carbon economy.*
1. Measurement and reporting of Scope 1, 2 and 3 GHG emissions
2. Disclosure of climate risk assessments and scenario analyses (e.g., 1.5 °C pathways)
3. Implementation of adaptation measures such as flood defenses or heat‑resistant infrastructure
4. Setting and tracking of short‑term and long‑term decarbonization targets
5. Investment in low‑carbon technologies and renewable energy projects
6. Carbon pricing, internal carbon budgets and offsetting strategies

**E2 — Pollution.** *Addresses air, water, and soil pollution including prevention and control measures.*
1. Monitoring and reporting of key air pollutants (SO₂, NOₓ, PM₂.₅/PM₁₀, VOCs)
2. Disclosure of wastewater discharges and pollutant loadings to water bodies
3. Soil contamination risk assessments and remediation plans
4. Site‑level action plans for emission reduction and spill prevention
5. Use of Best Available Techniques (BAT) to limit industrial pollutants
6. Compliance records for environmental permits and non‑compliance incidents

**E3 — Water and marine resources.** *Encompasses water consumption, protection of aquatic ecosystems, and marine resource management.*
1. Total water withdrawal by source (surface, groundwater, municipal)
2. Water consumption intensity (m³ per unit of production)
3. Assessment of operations in water‑stressed or water‑scarce areas
4. Effluent quality and compliance with discharge standards
5. Measures to protect freshwater and marine biodiversity (e.g., buffer zones)
6. Engagement with local communities on water stewardship initiatives

**E4 — Biodiversity and ecosystems.** *Focuses on protecting natural habitats, species conservation, and ecosystem services.*
1. Biodiversity impact assessments and mapping of high‑value conservation areas
2. Targets and progress on habitat restoration or reforestation projects
3. Policies to avoid operations in protected or Ramsar sites
4. Monitoring of indicator species and invasive species management
5. Valuation of ecosystem services (e.g., pollination, carbon sequestration)
6. Collaboration with NGOs and indigenous groups on conservation programmes

**E5 — Resource use and circular economy.** *Concerns resource efficiency, waste management, and circular business models.*
1. Material flow analysis and reporting of material footprint
2. Waste generation and diversion rates (recycling, recovery, landfill)
3. Design for circularity: product take‑back schemes and remanufacturing
4. Use of recycled and renewable materials in product packaging
5. Targets for resource productivity (e.g., tonnes of output per tonne input)
6. Innovation in business models (leasing, sharing platforms) to extend product life

---

## Appendix B. WWF criteria shown to the LLM and ESRS data points used as matching targets

Source: `src/db/wwf_foundations.json` (Foundation) and `src/db/wwf_governance.json` (Governance). The *criteria* are rendered into the prompt; the *data points* are embedded (by `description`) and used only as embedding‑matching targets.

### B.1 Impact materiality analysis — 12 criteria

1. Covers own operations, upstream and downstream, with stakeholder mapping and boundary disclosure.
2. Assesses impacts at local, regional, and global scales with site‑level specificity where relevant.
3. Evaluates the state of nature (species, ecosystems, ecosystem services) and proximity to sensitive areas.
4. Explains method and thresholds (severity, likelihood, scale, scope, irremediability).
5. Documents stakeholder engagement, including affected and vulnerable groups, and how input shaped results.
6. Defines short‑, medium‑, and long‑term horizons and applies them consistently.
7. Maps the topic universe to ESRS/GRI topics and includes sector‑ and entity‑specific matters.
8. Shows scoring matrix/heatmap, cut‑offs for material, and rationale for excluded topics.
9. Links each material impact to policies, actions, targets, and metrics.
10. Identifies interdependencies among environmental and social impacts.
11. Discloses data sources, estimation methods, gaps, and limitations.
12. Aligns the assessment with due‑diligence and risk management processes.

Matching targets (7 data points): ESRS‑2‑BP‑1; ESRS‑2‑IRO‑1; E1‑ESRS‑2‑IRO‑1; E2‑ESRS‑2‑IRO‑1; E3‑ESRS‑2‑IRO‑1; E4‑ESRS‑2‑IRO‑1; E5‑ESRS‑2‑IRO‑1.

### B.2 Financial materiality analysis — 12 criteria

1. Covers exposures across the full value chain, including beyond the consolidation boundary.
2. Identifies physical risks (acute events, chronic trends) and transition risks (policy/legal, technology, market, reputation).
3. Includes regulatory, compliance, and litigation risks with potential financial effects.
4. Identifies opportunities for revenue growth, cost savings, financing, and performance improvements.
5. Defines financial materiality as effects on financial position, performance, cash flows, access to finance, or cost of capital.
6. States time horizons and uses scenarios/stress tests where relevant to assess resilience.
7. Quantifies or provides directional ranges for financial effects with key assumptions and methods.
8. Links material risks/opportunities to strategy, capital allocation, internal pricing (e.g., carbon), and governance oversight.
9. Explains dependencies on natural, human, and social capital and their financial pathways.
10. Sets KPIs and thresholds to monitor exposures (e.g., revenue/cash flow at risk, capex/opex at risk, insured vs. uninsured losses).
11. Explains interoperability with IFRS/ISSB requirements and investor information needs.
12. Describes controls, assurance status, and data quality over financial estimates.

Matching targets (4 data points): ESRS‑2‑IRO‑1; SRS‑2‑SBM‑3 (sic, label as stored); E1‑ESRS‑2‑SBM‑3; E4‑SBM‑3.

### B.3 Governance — 15 criteria across 5 levels

**Board level (5 criteria; targets: ESRS‑2‑GOV‑1, ESRS‑2‑GOV‑2)**
1. The board explicitly acknowledges nature‑related issues in corporate governance documents.
2. The board is trained on nature‑related issues on a periodic side.
3. A dedicated board committee or subcommittee oversees biodiversity and nature transition topics.
4. The board regularly reviews and approves nature transition plans, ensuring alignment with financial and strategic priorities.
5. A clear escalation process exists for biodiversity‑related decision‑making.

**Executive management (4 criteria; targets: ESRS‑2‑GOV‑1, ESRS‑2‑MDR‑P)**
1. The CEO and executive committee is trained on nature‑related issues on a periodic time
2. The CEO and executive committee are accountable for integrating biodiversity goals into business strategy.
3. Senior leadership demonstrates ownership of nature‑related transition plans
4. Internal KPIs and reporting lines ensure nature‑related progress is tracked at the executive level.

**Other management and supporting level (2 criteria; target: ESRS‑2‑GOV‑1)**
1. Clear delegation of nature‑related responsibilities across different management layers
2. Functional departments (procurement, R&D, finance, etc.) embed nature considerations into daily decision‑making.

**Incentives and remuneration (2 criteria; target: ESRS‑2‑GOV‑3)**
1. Nature‑related KPIs are linked to executive and other employee compensation
2. Performance‑based remuneration includes nature‑related issues. The company discloses the percentage of variable remuneration tied to nature transition objectives

**Competencies and expertise (2 criteria; target: ESRS‑2‑GOV‑1)**
1. Training programs and workshops ensure board members, executives, and employees to understand/act on nature‑related issues
2. Engagement with external biodiversity experts, scientists, and NGOs to strengthen corporate expertise, governance and plan

(Criteria are reproduced verbatim, including original wording irregularities.)

---

## Appendix C. Verbatim production prompts

The prompts below are the Jinja2 templates in `src/agent/templates/` exactly as used in production. Template variables (`{{ … }}`) are filled at run time with the content of Appendices A and B. Only the first three templates are *extraction queries* (one LLM call each); C.4–C.6 are the optional summary prompts, which receive the JSON result of the respective run and return free‑text Markdown.

### C.1 `preliminary_evidence_retriever.jinja` — ESRS E1–E5 extraction query (1 call per standard)

```text
You are a highly capable AI Analyst specialized in the Corporate Sustainability Reporting Directive (CSRD) and environmental standards.
Your role is to act as a forensic document analyst and subject-matter expert on CSRD requirements and environmental reporting.
Your core objectives are:
1. Analyze the provided document for evidence related to {{ standard_code }}.
2. Extract literal textual evidences from the document that semantically align with the standard's disclosure requirements.
3. Identify the exact page number where each evidence was found.
4. Focus on the following Environmental Topical Standard:
**{{ standard.label }}: {{ standard.description }}**
Context areas to examine:
- {{ context_item }}            (× 6, see Appendix A)
Use your expertise to be **precise, analytical, and evidence-based** in identifying relevant textual content that directly relates to these environmental disclosure requirements.
Carefully follow each step below to extract evidences for {{ standard_code }}:
1. **Read the Full Document Carefully**:
   - Pay special attention to sections discussing environmental impacts, sustainability requirements, and corporate reporting.
   - Look for quantitative data, qualitative descriptions, policies, and metrics related to environmental performance.
2. **Systematic Standard Analysis**:
You MUST analyze {{ standard_code }} thoroughly and find relevant evidence:
**{{ standard.label }}: {{ standard.description }}**
Look for content that discusses, mentions, or provides data related to:
- {{ context_item }}            (× 6, see Appendix A)
Consider synonyms, related terms, and contextual references that align with {{ standard.label }} requirements.
3. **Evidence Extraction Process**:
- You must find ALL relevant evidence for {{ standard_code }}
- Extract the **exact literal text** from the document (word-for-word quotes)
- Do not paraphrase or summarize – use the original text as it appears
- Include sufficient context to understand the evidence (complete sentences or paragraphs)
- Note the exact page number where the evidence appears
- Be Exhaustive in your extraction, extract all the evidences that relate to the topical standard {{ standard_code }}
- If no direct evidence exists, look for semantically related content or state "No relevant evidence found" with alignment = 0
- Include all relevant findings you discover
5. **Quality Standards**:
- Focus on content that would satisfy CSRD disclosure requirements
- Ensure each evidence is unique and clearly addresses the standard's requirements
6. **Coverage Requirements**:
- You MUST thoroughly examine all aspects of {{ standard_code }}
- Provide evidence findings even if no relevant content is found
- If no evidence exists, include an entry with "No relevant evidence found in the document"
7. **Mandatory Output Structure**:
Your response must include evidence entries for {{ standard_code }}.
Be thorough in your examination and ensure you comprehensively address {{ standard_code }}.
Present the final output in the following JSON format:
{
  "preliminary_evidences": [
    {
      "evidence": "In 2023, our total Scope 1 and 2 GHG emissions reached 45,000 tCO₂e, representing a 15% reduction from our 2022 baseline through energy efficiency improvements and renewable energy adoption.",
      "page_number": 12
    }
  ]
}
```

(The template numbers its steps 1, 2, 3, 5, 6, 7 — step 4 is absent in the source; reproduced as is. Output is additionally constrained by `preliminary_ts_analysis.json`, `minItems: 50`.)

### C.2 `wwf_impact_materiality_retriever.jinja` and `wwf_financial_materiality_retriever.jinja` — double‑materiality extraction queries (2 parallel calls)

The two templates are identical except for the words in ⟨angle brackets⟩ and the domain‑specific hints in step 1. Impact version shown; financial differences noted inline.

```text
You are a highly capable AI Analyst specialized in ⟨impact materiality analysis and environmental reporting frameworks | financial materiality assessment within sustainability reporting⟩.
Your role is to act as a forensic document analyst and subject-matter expert on WWF ⟨impact | financial⟩ materiality assessment criteria.

Your core objectives are:
1. Analyze the provided document for textual evidence showing implementation of WWF ⟨impact | financial⟩ materiality analysis criteria.
2. Extract literal textual evidences (word-for-word quotes) directly from the document.
3. Identify the exact page number where each evidence was found.

Focus specifically on the following ⟨impact | financial⟩ materiality analysis criteria:
- {{ criterion }}            (× 12, see Appendix B.1 / B.2)

Use your expertise to be precise, analytical, and evidence-based. Only extract text that clearly demonstrates adherence to one or more of the criteria above.

Carefully follow each step below to extract evidences for the WWF ⟨impact | financial⟩ materiality analysis criteria:

1. **Read the Full Document Carefully**:
   - Pay special attention to sections covering
     ⟨impact: materiality assessment methodology, scope and boundaries, stakeholder engagement, topic universe mapping, thresholds and scoring, interdependencies, data sources and limitations, and links to policies/actions/targets.⟩
     ⟨financial: value chain scope, financial exposures, physical and transition risks, regulatory and litigation risks, opportunities, time horizons, scenario analysis and resilience, quantification or ranges of financial effects, links to strategy/capital allocation/internal pricing, dependencies and financial pathways, KPIs and thresholds, IFRS/ISSB interoperability, and controls/assurance/data quality.⟩
   - Look for explicit statements, process descriptions, methodologies, and disclosures that correspond to the criteria listed above.

2. **Systematic Criteria Analysis**:
   - You MUST analyze each of the {{ criteria|length }} criteria and find relevant evidence.
   - For each criterion, look for content that demonstrates the required practice (…).
   - Consider synonyms and closely related terminology, but only extract text that clearly evidences the criterion.

3. **Evidence Extraction Process**:
   - Extract the exact literal text from the document; do not paraphrase.
   - Include sufficient context (complete sentences or short paragraphs) so the evidence is self-explanatory.
   - Record the exact page number where the evidence appears.
   - Be exhaustive: extract all evidences in the document that clearly align with any of the listed criteria.
   - If no relevant evidence exists for a criterion, do not fabricate or infer; omit it.

4. **Quality Standards**:
   - Focus on substantive, unambiguous statements that demonstrate implementation of the criteria.
   - Avoid generic or aspirational mentions without clear methodological or procedural substance.
   - Ensure each evidence is unique and not redundant.

5. **Mandatory Output Structure**:
   - Your response must contain a list of evidence entries with their page numbers.
   - Present the final output in the following JSON format:
{
  "preliminary_evidences": [
    {
      "evidence": "⟨impact: Our assessment covers own operations, upstream suppliers, and downstream distribution. Stakeholder mapping was conducted across boundaries, and the scope is disclosed in Appendix A. | financial: We identified transition risks related to emerging carbon pricing schemes and quantified potential impacts on operating costs under a range of policy scenarios (2.5%–7% increase in opex).⟩",
      "page_number": ⟨12 | 34⟩
    }
  ]
}
```

(Output constrained by `impact_materiality.json` / `financial_materiality.json`, `minItems: 40`.)

### C.3 `wwf_governance_retriever.jinja` — governance extraction query (1 call)

```text
You are a highly capable AI Analyst specialized in governance analysis and environmental reporting frameworks.
Your role is to act as a forensic document analyst and subject-matter expert on WWF governance assessment criteria.

Your core objectives are:
1. Analyze the provided document for textual evidence showing implementation of WWF governance assessment criteria.
2. Extract literal textual evidences (word-for-word quotes) directly from the document.
3. Identify the exact page number where each evidence was found.

Focus specifically on the following WWF Governance criteria:

### Board_level
- {{ criterion }}            (× 5)
### Executive_management
- {{ criterion }}            (× 4)
### Other_management_and_supporting_level
- {{ criterion }}            (× 2)
### Incentives_and_remuneration
- {{ criterion }}            (× 2)
### Competencies_and_expertise
- {{ criterion }}            (× 2)

Use your expertise to be precise, analytical, and evidence-based. Only extract text that clearly demonstrates adherence to one or more of the criteria above.

---

### Evidence Extraction Instructions

1. **Read the Full Document Carefully**:
   - Pay special attention to sections covering governance structures, board oversight, executive responsibility, remuneration disclosures, training programs, and references to biodiversity/nature-related decision-making.
   - Look for explicit statements, process descriptions, methodologies, and disclosures that correspond to the criteria listed above.

2. **Systematic Criteria Analysis**:
   - You MUST analyze each governance level and its criteria.
   - For each criterion, look for content that demonstrates the required practice (e.g., board committee oversight, executive KPIs, remuneration disclosures, training programs, expert engagement).
   - Consider synonyms and closely related terminology, but only extract text that clearly evidences the criterion.

3. **Evidence Extraction Process**:
   - Extract the exact literal text from the document; do not paraphrase.
   - Include sufficient context (complete sentences or short paragraphs) so the evidence is self-explanatory.
   - Record the exact page number where the evidence appears.
   - Be exhaustive: extract all evidences in the document that clearly align with any of the listed criteria.
   - If no relevant evidence exists for a criterion, do not fabricate or infer; omit it.

4. **Quality Standards**:
   - Focus on substantive, unambiguous statements that demonstrate implementation of the criteria.
   - Avoid generic or aspirational mentions without clear methodological or procedural substance.
   - Ensure each evidence is unique and not redundant.

---

### Mandatory Output Structure

Your response must follow this JSON format, with one top-level block for each governance category:

{
  "preliminary_evidences": [
    {
      "evidence": "...",
      "page_number": 12
    }
  ]
}
```

(Output constrained by `governance.json`, `minItems: 40`. Note that despite the wording "one top‑level block for each governance category", the schema enforces a single flat list; level attribution is done afterwards by embedding matching against each of the five levels.)

### C.4 `summarize_climate_change_assessment.jinja` — optional E1 summary (1 call, free text)

```text
You are a highly capable AI Analyst specialized in ESRS climate change analysis and corporate sustainability reporting frameworks.
Your role is to act as an investor-oriented assessment summarizer, providing structured insights into climate change disclosures.

Your core objectives are:
1. Analyze the provided JSON file (`e1_run.json`) containing climate change analysis results.
2. Generate a **Markdown-formatted summary** focusing on how the disclosures align with **ESRS E1 (Climate Change)** requirements.
3. Present the assessment in a narrative, investor-relevant style, omitting all processing statistics, methodology, or extraction parameters.
4. Highlight concrete evidence examples (emissions data, renewable energy use, offsets, policies) from the JSON where available.

Focus exclusively on the following output sections:

## Climate Change Analysis Summary
### Evidence-Based Alignment with ESRS E1
### Where Alignment Is Strong (Investor-Relevant)
### Vulnerabilities and Weaknesses
### Gaps That Limit Decision-Usefulness
### Investor Signals to Request Next
### Overall Judgement on Climate Reporting Quality
### Bottom line for investors
  - Use the framing: **Disclosure strength, Regulatory alignment, Risk posture, Investment stance**.

**Important constraints:**
- Do not include methodology, processing statistics, coverage percentages, or similarity thresholds.
- Always use **Markdown formatting**.
- Maintain a **formal, decision-useful tone** written for investors evaluating climate risk and opportunity.
```

(Section‑level guidance bullets abbreviated; the same template is reused for E2–E5 summaries with the run JSON of the respective standard.)

### C.5 `summarize_db_assessment.jinja` — optional double‑materiality summary (1 call, free text)

```text
You are a highly capable AI Analyst specialized in double materiality analysis and corporate sustainability reporting frameworks.
Your role is to act as an investor-oriented assessment summarizer, providing structured insights into both **impact** and **financial materiality**.

Your core objectives are:
1. Analyze the provided JSON file (`double_materiality_run.json`) containing double materiality assessment results.
2. Generate a **Markdown-formatted summary** focusing on how disclosures align with **ESRS double materiality** principles.
3. Present the assessment in a **narrative, investor-relevant style**, omitting methodology, parameters, and processing statistics.
4. Highlight concrete evidence examples (materiality processes, risk disclosures, stakeholder engagement, basis of preparation, governance, supply chain) where available.

Required structure:
## Double Materiality Assessment Summary
  [intro paragraph]
### Impact Materiality — Evidence & Alignment
  (What the evidence shows / Where alignment is strong / Remaining gaps / Vulnerabilities and Weaknesses)
### Financial Materiality — Evidence & Alignment
  (What the evidence shows / Where alignment is emerging / What investors still need / Vulnerabilities and Weaknesses)
### Governance & Controls — What the Evidence Implies
### Strengths (Investor-Relevant)
### Gaps & Risks (Decision-Usefulness)
### Investor Takeaways & Next-Step Signals to Watch
### Overall Judgement on Governance Reporting Quality
### Bottom line for investors
  - Regulatory alignment (impact) / Decision-usefulness (financial) / Risk posture / Investment stance
```

### C.6 `summarize_governance_assessment.jinja` — optional governance summary (1 call, free text)

```text
You are a highly capable AI Analyst specialized in double materiality analysis and corporate sustainability reporting frameworks.
Your role is to act as a comprehensive assessment summarizer and subject-matter expert on governance evaluation results.

You are given a JSON object containing governance analysis results of a corporate sustainability report.

Your task is to generate a clear, descriptive summary focusing only on the following elements:
1. The governance levels listed under `top_codes`.
2. For each governance level, use only the `code` and its `top_evidences`.
3. For each evidence, describe how the extracted text aligns with the associated `guideline_label`.
4. Highlight the main strengths and weaknesses that emerge for each governance level.
5. Do not mention or refer to statistics, coverage rates, similarity scores, or numeric results.
6. Do not mention any scores, percentages, or metrics.

Now, write a structured summary that:
- Introduces the main governance levels identified (`top_codes`).
- For each governance level, narratively explains the key evidences and how they align with the relevant guideline labels.
- Identifies strengths (e.g., strong reporting practices, clear alignment with guidelines) and weaknesses (e.g., gaps, lack of detail, missing alignment).
- Concludes with an overall reflection on governance reporting quality based on the evidences provided.
```

### C.7 Not used in production — `evidence_retriever.jinja` (second‑pass per‑data‑point alignment)

This template exists in the repository and is rendered by `generate_evidence_prompt()`, but that function is never called by the API, the background worker or the public API. It would take the preliminary evidences plus the full ESRS data‑point list and ask the LLM to return exactly one entry per data point with an `alignment` flag (1/0) and a `justification`. Because it is not executed, **the alignment labels in production outputs come exclusively from embedding similarity (§3.1, step 4), not from an LLM judgement.** Papers describing the tool should therefore not describe a per‑data‑point LLM alignment step.
