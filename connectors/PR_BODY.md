# PR: add Strata statutory exposure module (zero-key, 2-hex prefix shards)

## What
Adds `modules/sfp_strata_statutory.py` — a passive SpiderFoot module that checks `COMPANY_NAME` events against
public 2-hex hash-prefix shards (`https://determinationdata.com/linter/shards/bucket_<2hex>.json`). No API key,
no account, no upload: only the 2-hex bucket prefix is fetched; the queried name never leaves the process.

## Emits
`RAW_RIR_DATA` with `{hit_ref, risk, reference}` where `reference` is a standard URL field
(`https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&hit_ref=<h>&src=osint_module`).

## Files
- `modules/sfp_strata_statutory.py` (this PR)
- `modules/strata_statutory_osint_module.py` (vendored helper, stdlib only: hashlib/re/json/urllib)

## Notes
- Rate: 1 HTTPS GET per 2-hex bucket, cached per process; 256 buckets max for a full sweep.
- Licence: MIT-compatible; no telemetry.
