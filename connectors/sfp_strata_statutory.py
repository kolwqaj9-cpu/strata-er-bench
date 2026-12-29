# -*- coding: utf-8 -*-
"""sfp_strata_statutory.py — SpiderFoot module: Strata Statutory Exposure Filter (zero-key, 2-hex shards).

Upstream target: spiderfoot/spiderfoot  modules/sfp_strata_statutory.py
Standalone dependency: strata_statutory_osint_module.py (vendored next to this file).
"""
from __future__ import annotations
import json
from spiderfoot import SpiderFootEvent, SpiderFootPlugin
import strata_statutory_osint_module as SSO


class module(SpiderFootPlugin):
    meta = {
        "name": "Strata Statutory Exposure Filter",
        "summary": "Checks legal-entity names against public 2-hex ciphertext shards; emits a reference link on hit.",
        "useCases": ["Passive"],
        "categories": ["Company"],
        "dataSource": {"website": SSO.BASE, "model": "FREE-A", "description": "Public prefix shards, no key"},
        "flags": ["apikey_not_required"],
    }
    opts = {"timeout": 20}
    watchedEvents = ["COMPANY_NAME"]
    producedEvents = ["RAW_RIR_DATA"]

    def handleEvent(self, event):
        r = SSO.lookup_name(getattr(event, "data", "") or "", timeout=int(self.opts.get("timeout", 20)))
        if r.get("hit"):
            self.notifyListeners(SpiderFootEvent("RAW_RIR_DATA", json.dumps({
                "hit_ref": r["hit_ref"], "risk": r["risk"], "reference": r["unlock_url"],
            }), self.__name__, event))
