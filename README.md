# Research package: Simplifying Nature Away? (ERL-125720)

Data and code for "Simplifying Nature Away? Ex-Ante Evidence on the Simplified
European Sustainability Reporting Standards from Three Years of Corporate
Nature Disclosures" (Environmental Research Letters, revision 1).

Licence: CC-BY-4.0 (see LICENSE.txt). Companies are identified by name; all
scores derive from public sustainability reports, and no anonymisation is
applied.

## Files in this record

| File | Contents |
|---|---|
| `README.md`, `LICENSE.txt` | this description and the licence |
| `code_and_results.zip` | `rev1_analysis/`: the analysis scripts, `out/` (full panel) and `out_clean/` (cleaned panel, used in the article), and the regenerated figures (`images/rev1_*`) |
| `xml_exports.zip` | passage-level XML outputs of both tools, 3,770 files: `ESRS/xml_output_23`, `ESRS/xml_outputs_24`, `ESRS/xml_outputs_25` (ESRS Alignment Tool: one evidence file per standard and a double-materiality file per company-year) and `TNFD/xml_outputs_23`, `_24`, `_25` (askNature: one file per company-year) |
| `original_pipeline.zip` | `analyze_xml.py`, `generate_figures.py`, `sector_lookup.py`, `country_lookup.py` and their outputs from the submitted version |
| `source_manifest.csv` | one row per framework and company-year: export folder, number of export files, source PDF file name (ESRS) or company name read from the report (TNFD), pages processed (TNFD), and the document flag if the company-year is excluded |
| `esrs_datapoint_lists.zip` | the ESRS Alignment Tool's datapoint lists for E1-E5 (label, reporting area, name, data type), the matching targets for extracted passages |
| `ESRS_Alignment_Tool_Configuration_and_Queries.md` | model, parameters, query list, de-duplication rule and verbatim prompts of the ESRS Alignment Tool (supplementary S4) |
| `e1_datapoint_labels.csv` | classification of the 56 E1 datapoints against Delegated Regulation (EU) 2026/1563 (retained, merged, deleted, unclear), with the paragraph behind each decision (supplementary S2.8) |
| `topk_scores.csv` | askNature scores of 64 company-years re-run at k = 3, 6 and 10 (supplementary S2.5) |
| `sentiment_check.zip` | the 400 sampled passages, the labels of both models and the judge, the human-reviewed reference labels with the AI pre-labels, and the notebook that drew the sample (supplementary S2.5) |

## The two panels

- `rev1_analysis/out/` holds every company-year that was processed (801 TNFD,
  1,047 ESRS).
- `rev1_analysis/out/document_flags.csv` lists 178 company-years (82 TNFD,
  96 ESRS) scored on a document other than the constituent's own report for
  that year, with the reason and the evidence for each flag.
- `rev1_analysis/out_clean/` holds the same tables without the flagged rows
  (719 TNFD, 951 ESRS). All results in the article use this cleaned panel;
  Table S14 reports the full panel as a sensitivity. An observation is
  excluded for the framework whose document is affected.

## Data dictionary (main tables in `out/` and `out_clean/`)

`tnfd_all.csv`: one row per TNFD company-year. `company_id`, `company`,
`year` (fiscal year), `raw_sector`, `sector` (nine sectors plus Other),
`country` (headquarters), `avg` (mean of the 14 question scores, 0-1),
`pages`, `q1`-`q14` (askNature question scores, 0-1).

`esrs_all.csv`: one row per ESRS company-year. `company_id`, `year`, `country`,
`jurisdiction` (EU, EEA, UK, CH, Other), `sector`, `in_tnfd` (1 if the
company-year is also in the TNFD table), `maxpage`, `has_dm` and `dm`
(double-materiality file present; passages in it), `esrs_e1e2` (primary
composite), `esrs_e1e2_fixed` (fixed-denominator composite), `has_e1e2`, and
for each standard E1-E5 the raw passage count (`E1`), the capped score
(`E1_n` = min(count, 100)/100) and whether the standard was assessed
(`E1_assessed`).

`credibility_scores.csv`: one row per framework, company-year and replicate.
`com`, `spe`, `enf` (0-100 rubric scores), the model's justifications,
`n_chars` (length of the scored material), `model`, `prompt_hash`.
`credibility_scores_gpt-4.1-2025-04-14.csv` is the second-model run.

`sentiment_labels.csv`: one row per double-materiality passage. `company_id`,
`year`, `passage_idx`, `tree` (impact or financial materiality), `page`,
`label` (C2N-positive, C2N-negative, N2C-risk, N2C-opportunity,
neutral/procedural), `model`, `prompt_hash`.

`company_classification.csv`: `company_id`, `name_in_own_report`, `country`,
`country_code`, `jurisdiction`, `sector`, `sector_detail`, `source`,
`panel_years`.

`document_flags.csv`: `framework`, `fiscal_year`, `company_id`, `issue`,
`evidence`.

`topk_scores.csv`: `company_id`, `year`, `k`, `average_score` and `q1`-`q14`
(0-100), `pages_processed`, and for comparison the panel's `panel_pages`,
`panel_avg` (0-1) and `document_flag`.

The `*.json` files are the outputs of the analysis scripts; each table and
figure caption in the article names the script that produced it.

## Regenerating the results

Python 3.10+, with numpy, scipy, pandas and matplotlib. Unpack
`code_and_results.zip` and, for the steps that read the XML files,
`xml_exports.zip` into a folder `<BASE>` (so that `<BASE>/ESRS` and
`<BASE>/TNFD` exist).

```
# cleaned inputs (removes the flagged rows)
python3 rev1_analysis/make_clean_inputs.py

# panel statistics, projection, descriptive counts
python3 rev1_analysis/build_panel.py --from-csv rev1_analysis/out_clean rev1_analysis/out_clean
python3 rev1_analysis/extra_stats.py rev1_analysis/out_clean

# direct E1 test (reads the XML exports)
python3 rev1_analysis/e1_direct_test.py test <BASE> rev1_analysis/out_clean/e1_datapoint_labels.csv rev1_analysis/out_clean

# figures
python3 rev1_analysis/make_figures_rev1.py
```

The credibility, sentiment, country and sector scripts take the same
directory argument (see the docstring at the top of each script).
`build_panel.py <BASE>` without `--from-csv` rebuilds the panel tables from
the XML exports. `score_llm.py` re-runs the model scoring and needs an OpenAI
API key; the archived outputs make this unnecessary for reproducing the
tables.

## Tool settings

askNature (TNFD): retrieval-augmented generation; text extraction with
PyMuPDF, chunks of 1,024 tokens with an overlap of 150, OpenAI
text-embedding-ada-002, Pinecone index, k = 6 passages per question, GPT-4o,
one scoring call per question. ESRS Alignment Tool: whole PDF to Gemini 2.5
Flash at temperature 0, one extraction query per standard, exact-match
de-duplication, at least 50 passages requested per standard; see the
configuration file.
