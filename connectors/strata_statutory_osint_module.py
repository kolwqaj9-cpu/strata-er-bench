#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""strata_statutory_osint_module.py — zero-key, zero-upload statutory exposure filter for OSINT stacks.

Compatible with:
  * SpiderFoot (drop-in module: class module = SpiderFootPlugin subclass with watchedEvents/handleEvent)
  * STIX 2.1 (to_stix_bundle() emits Indicator + Observed-Data-free reference objects)
  * OpenCTI / MISP-style JSON (to_opencti_observable())

How it works (no API key, no account, no upload):
  1. Normalise a legal-entity name: uppercase, non-alphanumeric -> space, collapse whitespace, trim.
  2. h20 = sha256("STRATA_TROJAN_LINTER_V1::" + NAME).hexdigest()[:20]   (same scheme as the public linter)
  3. Fetch ONLY the 2-hex prefix shard: https://determinationdata.com/linter/shards/bucket_<h20[:2]>.json
  4. If h20 is present, emit a reference link:
       https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&hit_ref=<h20>&src=osint_module
     and NEVER the underlying record (the shard entry is ciphertext; decryption keys are not distributed here).

Important: the shard returns ciphertext + a coarse risk tag only. This module reports hit/miss + risk tier; it
does not decrypt, does not store, and does not transmit the queried names anywhere except the 2-hex prefix.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import urllib.request
from typing import Any, Dict, Iterable, List, Optional

SALT = "STRATA_TROJAN_LINTER_V1::"
BASE = "https://determinationdata.com"
SHARD_URL = BASE + "/linter/shards/bucket_{bucket}.json"
UNLOCK_TMPL = BASE + "/checkout/mor?sku=DD-ICE29-VERIFY&hit_ref={hit}&src=osint_module"
BATCH_TMPL = BASE + "/checkout/mor?sku=DD-LINTER-149&hit_ref={hit}&src=osint_module"
USER_AGENT = "strata-statutory-osint/1.0 (+https://determinationdata.com)"
_CACHE: Dict[str, Optional[Dict[str, Any]]] = {}


def normalize(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", str(name or "").upper())).strip()


def hash20(name: str) -> str:
    return hashlib.sha256((SALT + normalize(name)).encode("utf-8")).hexdigest()[:20]


def fetch_shard(bucket: str, timeout: int = 20) -> Optional[Dict[str, Any]]:
    if bucket in _CACHE:
        return _CACHE[bucket]
    if not re.fullmatch(r"[0-9a-f]{2}", bucket or ""):
        raise ValueError("bucket must be 2 lowercase hex chars")
    url = SHARD_URL.format(bucket=bucket)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if r.status != 200:
                _CACHE[bucket] = None
                return None
            data = json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        _CACHE[bucket] = None
        return None
    _CACHE[bucket] = data
    return data


def lookup_name(name: str, timeout: int = 20) -> Dict[str, Any]:
    """Return a hit/miss dict for one legal-entity name. Never returns decrypted content."""
    h = hash20(name)
    shard = fetch_shard(h[:2], timeout=timeout)
    ent = ((shard or {}).get("entries") or {}).get(h)
    if not ent:
        return {"query_name_norm": normalize(name), "hit": False, "hit_ref": h, "risk": None,
                "unlock_url": None, "batch_url": None, "checked_bucket": h[:2]}
    return {
        "query_name_norm": normalize(name), "hit": True, "hit_ref": h,
        "risk": ent.get("r"), "weight": ent.get("w"),
        "unlock_url": UNLOCK_TMPL.format(hit=h),
        "batch_url": BATCH_TMPL.format(hit=h),
        "checked_bucket": h[:2],
        "note": "ciphertext record; key not distributed; visit unlock_url for the $29 single-entity verification pack",
    }


def lookup_many(names: Iterable[str], timeout: int = 20) -> List[Dict[str, Any]]:
    return [lookup_name(n, timeout=timeout) for n in names]


# --------------------------------------------------------------------------- STIX 2.1
def to_stix_bundle(results: List[Dict[str, Any]], identity_name: str = "Strata Data LLC") -> Dict[str, Any]:
    """Build a STIX 2.1 bundle. Each hit becomes an Indicator with external_references[0].url = reference."""
    import datetime as _dt
    import uuid
    now = _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    identity_id = "identity--" + str(uuid.uuid5(uuid.NAMESPACE_URL, "https://determinationdata.com/identity/" + identity_name))
    objs: List[Dict[str, Any]] = [{
        "type": "identity", "spec_version": "2.1", "id": identity_id, "created": now, "modified": now,
        "name": identity_name, "identity_class": "organization",
    }]
    for r in results:
        if not r.get("hit"):
            continue
        h = r["hit_ref"]
        ind_id = "indicator--" + str(uuid.uuid5(uuid.NAMESPACE_URL, "strata:statutory-hit:" + h))
        objs.append({
            "type": "indicator", "spec_version": "2.1", "id": ind_id, "created": now, "modified": now,
            "name": "Statutory exposure hit " + h,
            "description": "Zero-upload statutory shard hit (risk tier %s). Reference only; record content is encrypted." % (r.get("risk") or "UNKNOWN"),
            "indicator_types": ["anomalous-activity"],
            "pattern": "[x-strata-statutory-hash:value = '%s']" % h,
            "pattern_type": "stix",
            "valid_from": now,
            "created_by_ref": identity_id,
            "external_references": [{
                "source_name": "determinationdata.com",
                "url": r["unlock_url"],
                "description": "Single-entity verification pack ($29); reference hit_ref=%s src=osint_module" % h,
                "hashes": {"SHA-256": h},
            }],
            "x_strata_risk": r.get("risk"),
        })
    return {"type": "bundle", "id": "bundle--" + str(uuid.uuid4()), "objects": objs}


def to_opencti_observable(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for r in results:
        if r.get("hit"):
            out.append({
                "observable_type": "X-Strata-Statutory-Hash", "value": r["hit_ref"],
                "description": "statutory shard hit; risk=" + str(r.get("risk")),
                "external_reference": r["unlock_url"], "x_opencti_score": r.get("weight"),
            })
    return out


# --------------------------------------------------------------------------- SpiderFoot drop-in
try:  # pragma: no cover - only importable inside a SpiderFoot checkout
    from spiderfoot import SpiderFootEvent, SpiderFootPlugin  # type: ignore
except Exception:  # standalone mode
    SpiderFootEvent = None
    SpiderFootPlugin = object


class module(SpiderFootPlugin):  # noqa: N801 - SpiderFoot expects lowercase class name 'module'
    """Strata statutory exposure filter (zero-key, 2-hex prefix shards)."""

    meta = {
        "name": "Strata Statutory Exposure Filter",
        "summary": "Checks legal-entity names against public 2-hex ciphertext shards; emits reference links on hit.",
        "useCases": ["Passive"],
        "categories": ["Company"],
        "dataSource": {"website": BASE, "model": "FREE-A", "description": "Public prefix shards, no key"},
        "flags": ["apikey_not_required"],
    }
    opts = {"timeout": 20, "emit_reference": True}
    watchedEvents = ["COMPANY_NAME", "DOMAIN_NAME"]
    producedEvents = ["RAW_RIR_DATA"]

    def setup(self, sfc, userOpts=None):
        self.results: List[Dict[str, Any]] = []

    def handleEvent(self, event):
        name = getattr(event, "data", "") or ""
        if not name:
            return
        r = lookup_name(name, timeout=int(self.opts.get("timeout", 20)))
        self.results.append(r)
        if r.get("hit") and SpiderFootEvent is not None:
            ev = SpiderFootEvent("RAW_RIR_DATA", json.dumps({
                "hit_ref": r["hit_ref"], "risk": r["risk"], "reference": r["unlock_url"],
            }), self.__name__, event)
            self.notifyListeners(ev)


# --------------------------------------------------------------------------- CLI
def _main(argv: Optional[List[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Strata statutory OSINT filter (zero-key; 2-hex shard only)")
    ap.add_argument("--name", action="append", default=[], help="legal-entity name to check (repeatable)")
    ap.add_argument("--stix", action="store_true", help="emit STIX 2.1 bundle JSON")
    ap.add_argument("--opencti", action="store_true", help="emit OpenCTI-style observable JSON")
    a = ap.parse_args(argv)
    names = a.name or ["ACME INDUSTRIAL HOLDINGS LLC"]
    res = lookup_many(names)
    if a.stix:
        print(json.dumps(to_stix_bundle(res), ensure_ascii=False, indent=2))
    elif a.opencti:
        print(json.dumps(to_opencti_observable(res), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        for r in res:
            if r.get("hit"):
                print("UNLOCK -> " + r["unlock_url"])
    return 0


if __name__ == "__main__":
    sys.exit(_main())
