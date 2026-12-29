-- ============================================================================
-- STRATA OMNI RADAR — zero-install DuckDB cookbook (httpfs, one line per query)
-- Public index: https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet
-- 849,901 entity-hash rows · 12 columns · no download required (DuckDB streams over HTTPS)
-- Requires: DuckDB 1.x/2.x (pip install duckdb) — no other package, no API key, no account.
-- ============================================================================

-- 0) one-time extension load on the HTTP filesystem
INSTALL httpfs; LOAD httpfs;

-- 1) sanity: row count of the live public index (streamed, nothing stored locally)
SELECT count(*) AS rows, count(DISTINCT jurisdiction) AS jurisdictions
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet');

-- 2) where the flagged entities sit (top jurisdictions by hit density)
SELECT jurisdiction, count(*) AS entities, round(avg(hit_dimension_count), 2) AS avg_hit_dims
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet')
GROUP BY 1 ORDER BY 2 DESC LIMIT 12;

-- 3) single-entity lookup by its published normalised-name hash
--    (replace the literal with any entity_norm_sha256 value from this index)
SELECT entity_norm_sha256, jurisdiction, hit_dimension_count, modality_labels,
       has_listed_parent_or_creditor_edge, has_hard_asset_flag, clean_backup_peer_count,
       latest_signal_ym, primary_sku, instant_unlock_url
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet')
WHERE entity_norm_sha256 = '763e3a94db9ba135080e8af676a68c1fbd669afe6128402a7b5df89aed03cbaa';

-- 4) heaviest multi-dimension entities (six-dimension holders)
SELECT entity_norm_sha256, jurisdiction, hit_dimension_count, modality_labels, primary_sku, instant_unlock_url
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet')
WHERE hit_dimension_count >= 6
ORDER BY has_hard_asset_flag DESC, hit_dimension_count DESC
LIMIT 20;

-- 5) filter without downloading: entities that have a listed parent/creditor edge AND a hard-asset flag
SELECT jurisdiction, count(*) AS n
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet')
WHERE has_listed_parent_or_creditor_edge AND has_hard_asset_flag
GROUP BY 1 ORDER BY 2 DESC;

-- 6) the unlock link is already in the row — print it for the first hit
SELECT instant_unlock_url
FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet')
WHERE entity_norm_sha256 = '763e3a94db9ba135080e8af676a68c1fbd669afe6128402a7b5df89aed03cbaa';

-- 7) evaluate the local .duckdb sample (100 SKU sample tables, 25 rows each, Zenodo DOI per SKU)
--    Download: strata_vault_eval_sample.duckdb (2.4 MB) from the public sample page, then:
ATTACH 'strata_vault_eval_sample.duckdb' AS vault (READ_ONLY);
SELECT sku_id, full_production_rows, sample_rows_in_eval, zenodo_doi_url
FROM vault._vault_catalog_manifest
ORDER BY full_production_rows DESC
LIMIT 10;

-- 8) cross-read: join a local carrier register name-hash against the remote index in one query
--    (duckdb unifies local Parquet/CSV and HTTPS Parquet in the same planner)
-- SELECT v.jurisdiction, count(*) FROM read_parquet('https://determinationdata.com/samples/strata_omni_radar_hash_index.parquet') r
-- JOIN read_csv_auto('my_entity_hashes.csv') v USING (entity_norm_sha256) GROUP BY 1;
