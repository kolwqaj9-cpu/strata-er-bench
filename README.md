<!-- STRATA-LIVE-DEMO -->
## 🚀 Live Browser Blind-Screener (Zero-Upload Demo)

[![Open Live Screener](https://img.shields.io/badge/%F0%9F%9A%80_Live_Screener-Open_in_Browser-2563eb?style=for-the-badge)](https://huggingface.co/spaces/shjkv/gleif-lei-parent-liability-tracer)

**Try it in 5 seconds — no signup, no install, no upload.** The page runs a 635,413-key public-record index (FNV-1a Bloom filter, m=8,388,608 bits, k=7) entirely in your browser and shows a real `POSSIBLE_MATCH`.

➡️ **Primary demo for this repo: [GLEIF LEI Parent-Liability Screener](https://huggingface.co/spaces/shjkv/gleif-lei-parent-liability-tracer)**

<sub>More live demos: [Risk Desk Screener](https://huggingface.co/spaces/shjkv/statutory-risk-blind-screener) &middot; [ERISA 5500 Audit-Cliff](https://huggingface.co/spaces/shjkv/erisa-5500-audit-cliff-screener) &middot; [OSHA/EPA Enforcement](https://huggingface.co/spaces/shjkv/osha-epa-enforcement-screener) &middot; [UK EPR / Waste Insolvency](https://huggingface.co/spaces/shjkv/uk-epr-waste-insolvency-screener) &middot; [B2B Procurement Debarment](https://huggingface.co/spaces/shjkv/b2b-procurement-debarment-cohort-screener)</sub>

---

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/kolwqaj9-cpu/strata-er-bench/blob/main/colab.ipynb)
[![Dataset Page](https://img.shields.io/badge/dataset-page-1f4e79)](https://kolwqaj9-cpu.github.io/strata-er-bench/)
[![Schema.org Dataset](https://img.shields.io/badge/schema.org-Dataset-0f7a3d)](https://raw.githubusercontent.com/kolwqaj9-cpu/strata-er-bench/main/dataset.jsonld)

# STRATA-ER-Bench v1 — 1,500 hard cross-registry legal-entity resolution pairs

<!-- WHOP_INSTANT_CARD_START -->
> **⚡ Instant Card Checkout (Stripe / Apple Pay via Whop)** — self-serve, no sales call:
> - **$29 DD-SINGLE-EVIDENCE-29 — Statutory Risk Single Evidence Record:** https://whop.com/determinationdata-com/dd-single-evidence-29-statutory-risk-single-evidence-record
> - **$149 DD-PROP-TAX-COHORT-COMPS-149 — Commercial Property Tax Cohort Comps:** https://whop.com/determinationdata-com/dd-prop-tax-cohort-comps-149-commercial-property-tax-cohort-comps
>
> Non-FCRA public-registry data product; objective factual reconciliation only, not legal, tax, or licensed appraisal advice. Determination Data is a data product of Strata Data LLC.
<!-- WHOP_INSTANT_CARD_END -->


**A 0.1% open evaluation slice of the Strata Data 2.006M-entity cross-border statutory lakehouse.**
Pure commercial legal persons, zero natural-person PII, built from public registries (UK Companies House
5,692,256-row snapshot + Environment Agency waste-carrier / permitting / enforcement extracts).

> **Production access:** full 2.006M-entity lake → **https://determinationdata.com/?src=er_bench** &nbsp;|&nbsp;
> `$29` single-entity verification pack → **https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&src=er_bench** &nbsp;|&nbsp;
> MCP endpoint → **https://mcprush.com**

## Why this benchmark exists

Most entity-resolution benchmarks use clean names and intact identifiers. Real cross-registry work fails on
four mundane defects that this set reproduces:

| `pair_type` | n | label 1 | label 0 | What it tests |
|---|---:|---:|---:|---|
| `leading_zero_id` | 300 | 250 | 50 | registry IDs that differ only by leading zeros / prefix case (`01442848` vs `1442848`, `SC012345` vs `sc12345`), plus identical-name collisions as hard negatives |
| `renamed_shell` | 300 | 250 | 50 | the same legal person under a pre-rename name (post-enforcement shells), plus shared-first-token negatives |
| `same_address_chameleon` | 300 | 0 | 300 | different companies at the same registered office with overlapping name tokens (formation-agent clusters) — must **not** be merged |
| `cross_border_suffix` | 300 | 300 | 0 | overseas legal entities whose name differs by suffix convention (`LIMITED` / `LTD` / `INC.` / `GMBH` / spacing) |
| `hard_negative` | 300 | 0 | 300 | same distinctive name token at a different address, distinct legal entity |

Total: **1,500 pairs · 800 positives · 700 negatives**.

## Files

| File | Description |
|---|---|
| `pairs_test.parquet` | the 1,500 pairs (schema below) |
| `evaluate_er_agent.py` | one-command scorer (built-in baselines + `--agent-cmd` / HTTP-style JSONL contract) |
| `baseline_scores.json` | scores of the two shipped baselines |
| `build_strata_er_bench.py` | deterministic generator (documented SQL/pandas steps) |
| `BENCH_STATS.json` | counts, hashes, provenance |
| `CITATION.bib` | BibTeX entry |

### Schema (`pairs_test.parquet`)

`pair_id, pair_type, label, difficulty, left_id, left_name, left_address, left_postcode, left_jurisdiction, left_source, right_id, right_name, right_address, right_postcode, right_jurisdiction, right_source, note`

`label = 1` means both sides denote the same legal person. Identifiers are real Companies House company
numbers (public record); `note` explains the provenance of each pair; `note` is **not** given to agents.

## Quick start

```bash
pip install pandas pyarrow
python evaluate_er_agent.py                       # runs the two built-in baselines
python evaluate_er_agent.py --agent-cmd "python my_agent.py" --out my_results.json
```

Your agent reads JSONL on stdin (`pair_id, left_*, right_*` only — no label, no pair_type) and writes JSONL
`{"pair_id": "...", "match": 0|1}` on stdout.

## Baseline scores (reproducible)

| Baseline | Accuracy | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| `naive_exact_id` (exact string identifier equality) | 0.5440 | 1.0000 | 0.1450 | 0.2533 |
| `heuristic_norm_id_name` (zero-strip ID + suffix-normalised name similarity + postcode) | 0.8047 | 0.9122 | 0.7013 | 0.7929 |

Per-type accuracy of the naive baseline collapses on `renamed_shell` (0.1667, 0/250 positives found) and on
`cross_border_suffix` (0.0); on `leading_zero_id` it only recovers 116/250 because the exact identifier join
returns **zero** for the zero-stripped variants; the heuristic closes ID drift but still
misses renamed shells (recall 11/250) — that gap is the point of the benchmark. See `baseline_scores.json`
for the full matrix.

## Intended use and limits

- Evaluation only. Do not train on `pairs_test.parquet` and then report it as held-out.
- All records are commercial legal persons (companies). No director, shareholder or sole-trader data.
- A negative pair means "distinct company numbers", not "unrelated businesses".
- Constructed surface variants (`variant_name`) are deterministic transformations of registered names, not
  third-party records; the `note` field says so per row.

## Citation

See `CITATION.bib`. Public mirrors: GitHub `https://github.com/kolwqaj9-cpu/strata-er-bench` and Hugging Face
`https://huggingface.co/datasets/shjkv/statutory-desk-public-reference/tree/main/strata-er-bench`
(the standalone `shjkv/strata-er-bench` dataset repo is queued behind the Hugging Face 300-repo/day creation
quota; the identical files are live in the `strata-er-bench/` folder above). Zenodo DOI to be appended on deposit.

## Licence

CC0 1.0 for the derived statistics; source registries retain their own terms (Companies House OGL v3.0,
Environment Agency Open Government Licence v3.0).
