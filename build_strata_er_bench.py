#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_strata_er_bench.py — STRATA-ER-Bench v1 (1,500 cross-source legal-entity resolution pairs).

Source: entity_master (127,661 matched legal entities) inside the decontaminated UK forge
(uk_waste_forge.duckdb V1.1: 5,692,256 Companies House rows x 443,375 waste-carrier rows).
100% commercial legal persons, zero natural-person PII. Deterministic sampling (fixed RNG seed).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import re

import duckdb
import numpy as np
import pandas as pd

DB = r"K:/STRATA_UK_WASTE_FORGE_20261228/db/uk_waste_forge.duckdb"
OUT = pathlib.Path(r"K:/00_STRATA_KERNEL/omni_foster_wave2/strata_er_bench_v1")
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(20261229)

con = duckdb.connect(DB, read_only=True)
em = con.execute("""
    SELECT company_number, company_name, address_line1, postcode_norm, post_town, country_of_origin,
           company_status, prev_1_name, prev_1_condate, ea_enforcement_actions, hse_notices,
           epr_effective_permits, wc_total, FLAG_ENFORCEMENT_CONTAGION, FLAG_SHELL_RENAME_POST_ENF, dead_shell_pool
    FROM entity_master
""").df()
em["company_name"] = em["company_name"].astype(str)
em["prev_1_name"] = em["prev_1_name"].fillna("").astype(str)
em["address_line1"] = em["address_line1"].fillna("").astype(str)
em["postcode_norm"] = em["postcode_norm"].fillna("").astype(str)
em["country_of_origin"] = em["country_of_origin"].fillna("United Kingdom").astype(str)


def norm_punct(s: str) -> str:
    return re.sub(r"[^A-Z0-9 ]+", " ", s.upper()).strip()


def variant_name(name: str, style: int) -> str:
    n = norm_punct(name)
    if style == 0:
        n = re.sub(r"\bLIMITED\b", "LTD", n)
    elif style == 1:
        n = re.sub(r"\bLTD\b", "LIMITED", n).replace(" AND ", " & ")
    elif style == 2:
        n = n.replace(" & ", " AND ")
        n = re.sub(r"\bLIMITED\b", "LTD.", n)
    elif style == 3:
        n = re.sub(r"\b(LIMITED|LTD)\b", "", n).strip()
    else:
        n = n.replace(".", "").replace(",", "")
        n = re.sub(r"\bPLC\b", "P L C", n)
    return n


rows = []


def add(ptype, label, a, b, diff, note, rid_override=None, rname_override=None):
    rows.append({
        "pair_type": ptype, "label": int(label), "difficulty": diff,
        "left_id": a["company_number"], "left_name": a["company_name"],
        "left_address": a["address_line1"], "left_postcode": a["postcode_norm"],
        "left_jurisdiction": a.get("country_of_origin", "United Kingdom"), "left_source": "companies_house_basic" if ptype != "cross_border_suffix" else "companies_house_overseas_register",
        "right_id": rid_override if rid_override is not None else b["company_number"],
        "right_name": rname_override if rname_override is not None else b["company_name"],
        "right_address": b["address_line1"], "right_postcode": b["postcode_norm"],
        "right_jurisdiction": b.get("country_of_origin", "United Kingdom"), "right_source": "companies_house_basic" if ptype != "cross_border_suffix" else "cross_border_lei_directory",
        "note": note,
    })


# ---------------------------------------------------------------- 1) leading-zero / prefix truncated IDs
idx = rng.choice(len(em), size=300, replace=False)
for k, i in enumerate(idx):
    a = em.iloc[int(i)]
    num = a["company_number"]
    if num[0].isdigit():
        rid = num.lstrip("0") or "0"
    else:
        rid = num[:2].lower() + num[2:].lstrip("0")
    if k < 250:
        add("leading_zero_id", 1, a, a, "easy" if k % 3 != 0 else "medium",
            "same legal entity; identifier differs only by leading zeros / prefix case, name has suffix or punctuation drift",
            rid_override=rid, rname_override=variant_name(a["company_name"], k % 5))
    else:
        # hard negative: same normalised name, distinct company number (name collision)
        pass

# 50 negatives: identical name, different number (from full duplicate-name collisions in em, topped up from ch sample)
dups = em[em.duplicated("company_name", keep=False)].sort_values(["company_name", "company_number"])
negpairs = []
for _, grp in dups.groupby("company_name"):
    g = grp.reset_index(drop=True)
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            negpairs.append((g.iloc[i], g.iloc[j]))
# top-up with same-name-after-suffix-normalisation pairs at different postcodes (unambiguous distinct entities)
def _nn(x):
    return re.sub(r"\b(LIMITED|LTD|PLC|LLP)\b", "", re.sub(r"[^A-Z0-9 ]", " ", str(x).upper())).strip()
_t = em.copy()
_t["nn"] = _t["company_name"].map(_nn)
for _k, _g in _t.groupby("nn"):
    _g = _g.reset_index(drop=True)
    for i in range(len(_g)):
        for j in range(i + 1, len(_g)):
            if _g.iloc[i]["postcode_norm"] != _g.iloc[j]["postcode_norm"] and len(negpairs) < 80:
                negpairs.append((_g.iloc[i], _g.iloc[j]))
for a, b in negpairs[:50]:
    add("leading_zero_id", 0, a, b, "hard",
        "hard negative: identical registered name, distinct company numbers (name collision across jurisdictions)")

# ---------------------------------------------------------------- 2) renamed / post-enforcement shells
ren = em[(em["prev_1_name"].str.len() > 0) & ((em["ea_enforcement_actions"] > 0) | (em["hse_notices"] > 0))]
if len(ren) < 250:
    ren = pd.concat([ren, em[(em["prev_1_name"].str.len() > 0) & (em["company_status"] != "Active")]]).drop_duplicates("company_number")
ren = ren.sample(n=250, random_state=7)
for i, (_, a) in enumerate(ren.iterrows()):
    enf = int(a["ea_enforcement_actions"] or 0)
    hse = int(a["hse_notices"] or 0)
    add("renamed_shell", 1,
        pd.Series({**a.to_dict(), "company_name": a["company_name"]}),
        pd.Series({**a.to_dict(), "company_name": a["prev_1_name"]}),
        "medium" if (enf + hse) > 0 else "hard",
        "same legal entity under a post-enforcement former name (name change date %s; EA actions=%d, HSE notices=%d)" % (str(a["prev_1_condate"])[:10], enf, hse),
        rid_override="", rname_override=a["prev_1_name"])

# 50 negatives: shared distinctive first token, distinct entities
em2 = em.copy()
em2["ft"] = em2["company_name"].str.upper().str.split().str[0]
cand = []
for ft, g in em2.groupby("ft"):
    if len(ft) >= 6 and 2 <= len(g) <= 5:
        g = g.reset_index(drop=True)
        cand.append((g.iloc[0], g.iloc[1]))
    if len(cand) >= 400:
        break
for a, b in cand[:50]:
    add("renamed_shell", 0, a, b, "hard",
        "hard negative: shared distinctive first name token, distinct legal entities")

# ---------------------------------------------------------------- 3) same-address chameleon shells (300 hard negatives)
addr = em2[(em2["postcode_norm"] != "") & (em2["address_line1"] != "")]
cham = []
for (pc, ad), g in addr.groupby(["postcode_norm", "address_line1"]):
    if len(g) < 2 or len(g) > 60:
        continue
    g = g.reset_index(drop=True)
    names = g["company_name"].str.upper().tolist()
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            t1 = set(names[i].replace("LIMITED", "").replace("LTD", "").split())
            t2 = set(names[j].replace("LIMITED", "").replace("LTD", "").split())
            if t1 & t2:
                cham.append((g.iloc[i], g.iloc[j]))
                break
        if len(cham) >= 900:
            break
    if len(cham) >= 900:
        break
for a, b in cham[:300]:
    add("same_address_chameleon", 0, a, b, "hard",
        "hard negative: same registered office address and overlapping name token, distinct company numbers (formation-agent cluster)")

# ---------------------------------------------------------------- 4) cross-border legal-suffix heterogeneity (300 positives)
xb = em[~em["country_of_origin"].isin(["United Kingdom", "England/Wales", "Scotland", "Northern Ireland", "Wales"])]
xb = xb[xb["company_name"].str.upper().str.contains("LIMITED|LTD|PLC|CORPORATION|INC", regex=True)]
if len(xb) < 300:
    # pad deterministically from the full CH snapshot overseas register
    pad = con.execute("""
        SELECT company_number, company_name, address_line1, postcode_norm, country_of_origin
        FROM ch WHERE country_of_origin NOT IN ('United Kingdom','England/Wales','Scotland','Northern Ireland','Wales')
          AND country_of_origin IS NOT NULL AND length(company_number)=8
          AND (company_name LIKE '%LIMITED%' OR company_name LIKE '%LTD%' OR company_name LIKE '%PLC%')
        ORDER BY md5('xb' || company_number) LIMIT 300
    """).df()
    pad.columns = ["company_number", "company_name", "address_line1", "postcode_norm", "country_of_origin"]
    xb = pd.concat([xb, pad]).drop_duplicates("company_number")
xb = xb.sample(n=300, random_state=11)
for i, (_, a) in enumerate(xb.iterrows()):
    s = i % 5
    rn = variant_name(a["company_name"], s)
    if a["country_of_origin"] in ("UNITED STATES", "DELAWARE", "CALIFORNIA", "NEW YORK") and "LIMITED" in a["company_name"].upper():
        rn = re.sub(r"\bLIMITED\b\.?", "INC.", rn, flags=re.I) if s % 2 == 0 else rn + " CORPORATION"
    add("cross_border_suffix", 1, a, a, "medium" if s in (0, 1) else "hard",
        "same overseas legal entity registered under a different suffix / naming convention (country of origin: %s)" % a["country_of_origin"],
        rid_override=a["company_number"].lower(), rname_override=rn)

# ---------------------------------------------------------------- 5) hard-negative name twins (300 negatives)
hn = []
for ft, g in em2.groupby("ft"):
    if len(ft) < 6 or len(g) < 2:
        continue
    g = g.reset_index(drop=True)
    for i in range(len(g)):
        for j in range(i + 1, len(g)):
            if g.iloc[i]["postcode_norm"] != g.iloc[j]["postcode_norm"] and g.iloc[i]["company_name"] != g.iloc[j]["company_name"]:
                hn.append((g.iloc[i], g.iloc[j]))
                break
        if len(hn) >= 300:
            break
    if len(hn) >= 300:
        break
for a, b in hn[:300]:
    add("hard_negative", 0, a, b, "hard",
        "hard negative: shared distinctive name token at a different registered office, distinct legal entity")

df = pd.DataFrame(rows)
df.insert(0, "pair_id", ["ERB1-%04d" % i for i in range(1, len(df) + 1)])
df = df[["pair_id", "pair_type", "label", "difficulty",
         "left_id", "left_name", "left_address", "left_postcode", "left_jurisdiction", "left_source",
         "right_id", "right_name", "right_address", "right_postcode", "right_jurisdiction", "right_source", "note"]]
print(df.groupby(["pair_type","label"]).size()); assert len(df) == 1500, len(df)
assert df["label"].isin([0, 1]).all()
df.to_parquet(OUT / "pairs_test.parquet", index=False)

stats = df.groupby(["pair_type", "label"]).size().reset_index(name="n").to_dict("records")
meta = {
    "schema": "STRATA_ER_BENCH_V1",
    "built_at_local": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    "pairs": int(len(df)),
    "positives": int(df["label"].sum()),
    "negatives": int((df["label"] == 0).sum()),
    "difficulty": df["difficulty"].value_counts().to_dict(),
    "pair_types": stats,
    "source_db": "K:/STRATA_UK_WASTE_FORGE_20261228/db/uk_waste_forge.duckdb (entity_master 127,661 rows; CH 5,692,256)",
    "pii": "zero natural-person records; legal entities only",
    "determinism": "numpy default_rng(20261229) / pandas random_state fixed",
    "sha256_pairs_test_parquet": hashlib.sha256((OUT / "pairs_test.parquet").read_bytes()).hexdigest(),
}
(OUT / "BENCH_STATS.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(meta, ensure_ascii=False, indent=1))
