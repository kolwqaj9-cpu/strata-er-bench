# Zero-install DuckDB cookbook — query the 849,901-entity Omni Radar hash index over HTTPS

No download, no account, no API key. One `pip install duckdb` and the queries in
`duckdb_zero_install_cookbook.sql` stream directly from the live public Parquet file:

```
https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet   (40.9 MB, 849,901 rows, 12 cols)
```

## Verified run (2026-12-29, DuckDB 2.0.1, Windows)

| # | Query | Result |
|---|---|---|
| 1 | row count / jurisdictions | **849,901 rows · 22,349 distinct jurisdiction labels** (6.0 s cold) |
| 2 | top jurisdictions | `US` 386,569 (avg 2.31 hit dimensions), `MULTI` 56,682 (avg 2.07), … |
| 3 | single hash lookup | 1 row → 6 hit dimensions, `has_hard_asset_flag=true`, `primary_sku=DD-US-SEC-EX21-FDA-RECALL-01`, **`instant_unlock_url` present in the row** |
| 4 | six-dimension entities | 20 rows (ordered by hard-asset flag) |
| 5 | listed-parent edge AND hard-asset flag | `GB` 2,257 · `US` 55 · 1 more |
| 6 | print unlock link | `https://determinationdata.com/checkout/mor?sku=DD-US-SEC-EX21-FDA-RECALL-01&card_usd=149&rail=card&src=omni_batch` |
| 7 | local eval `.duckdb` (`strata_vault_eval_sample.duckdb`, 100 SKU sample tables × 25 rows, `_vault_catalog_manifest`) | top row `DD-UK-EA-HAZARD-03`, 11,675 full-production rows, DOI `10.5281/zenodo.25549992` |

Full machine-readable output: `cookbook_test_result.json`.

## Column reference (from `DESCRIBE SELECT * FROM read_parquet(...)`)

`entity_norm_sha256` (VARCHAR) · `jurisdiction` (VARCHAR) · `hit_dimension_count` (BIGINT) ·
`modality_bitmask` (BIGINT) · `modality_labels` (VARCHAR, pipe-separated) ·
`has_listed_parent_or_creditor_edge` (BOOL) · `has_hard_asset_flag` (BOOL) · `clean_backup_peer_count` (BIGINT) ·
`latest_signal_ym` (VARCHAR) · `evidence_verify_hash` (VARCHAR) · `primary_sku` (VARCHAR) ·
`instant_unlock_url` (VARCHAR)

The six modality labels seen in the sample: `CROSS_BORDER_LEI_TAX`, `ENFORCEMENT_SAFETY`, `HARD_ASSET_LICENCE`,
`INSOLVENCY_MORTGAGE`, `LISTED_PARENT_CREDITOR`, `PUBLIC_PROCUREMENT`.

## What "hit" means

A row exists for an entity's normalised-name SHA-256, with the number of independent statutory dimensions in
which a signal was found. The row already carries the **unlock link**; the underlying records are not in the
public index.

**Unlock the full evidence for one entity ($29):** https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&src=duckdb_cookbook
**All / full offline key set ($149):** https://determinationdata.com/checkout/mor?sku=DD-LINTER-149&src=duckdb_cookbook
**Whole catalogue:** https://mcprush.com

## Notes

- The Parquet is served over plain HTTPS; only `httpfs` (bundled with DuckDB) is needed.
- Queries are read-only and deterministic; nothing is uploaded. Column-pruned queries transfer only the
  footer + touched row groups, so filters on `jurisdiction` / `hit_dimension_count` are cheap (0.4–0.7 s warm).
- `strata_vault_eval_sample.duckdb` is the 32.5 MB local evaluation sample: 100 SKU tables × 25 rows plus
  `_vault_catalog_manifest` (SKU id, full-production row count, Zenodo DOI, $149 checkout URL per SKU).
