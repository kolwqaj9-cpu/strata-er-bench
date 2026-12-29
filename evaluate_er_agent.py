#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evaluate_er_agent.py — one-command scorer for STRATA-ER-Bench v1 (1,500 pairs).

Usage:
  python evaluate_er_agent.py                                   # run built-in deterministic baselines
  python evaluate_er_agent.py --agent-cmd "python my_agent.py"  # run your agent (reads JSONL, writes JSONL)
  python evaluate_er_agent.py --agent-url https://host/er      # POST batch JSONL to an HTTP agent

Agent contract (--agent-cmd):
  stdin : JSONL, one object per pair with pair_id, left_id, left_name, left_address, left_postcode,
          right_id, right_name, right_address, right_postcode  (NO label, NO pair_type)
  stdout: JSONL, one object per pair: {"pair_id": "...", "match": 0|1, "score": 0.0-1.0(optional)}

Outputs JSON metrics (overall accuracy / precision / recall / F1 + per-type breakdown) and optionally writes
--out results.json. Bench slice: 0.1% open evaluation slice of the Strata Data 2,006,000-entity cross-border
statutory lakehouse. Full production lake, MCP endpoint and the $29 single-entity verification pack:
https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&src=er_bench  |  https://mcprush.com
"""
from __future__ import annotations

import argparse
import difflib
import json
import pathlib
import re
import subprocess
import sys
import time

import pandas as pd

HERE = pathlib.Path(__file__).resolve().parent
PAIRS = HERE / "pairs_test.parquet"

SUFFIX = re.compile(r"\b(LIMITED|LTD|PLC|LLP|LP|CIC|COMPANY|CO|CORPORATION|INC|GMBH|AG|SA|BV|NV)\b\.?", re.I)


def norm_name(s) -> str:
    return re.sub(r"[^A-Z0-9 ]+", " ", str(s or "").upper()).strip()


def core_name(s) -> str:
    return re.sub(r"\s+", " ", SUFFIX.sub(" ", norm_name(s))).strip()


def norm_id(s) -> str:
    t = str(s or "").strip().lower()
    if not t:
        return ""
    m = re.match(r"^([a-z]{0,2})(\d+)$", t)
    if m:
        return m.group(1) + str(int(m.group(2)))
    return t


def load_pairs(path=None) -> pd.DataFrame:
    df = pd.read_parquet(path or PAIRS)
    for c in ("left_name", "right_name", "left_address", "right_address", "left_id", "right_id",
              "left_postcode", "right_postcode", "left_jurisdiction", "right_jurisdiction"):
        df[c] = df[c].fillna("").astype(str)
    return df


# --------------------------------------------------------------------------- baselines
def predict_naive_id(df: pd.DataFrame) -> pd.Series:
    """Naive exact-string identifier equality (what most screening scripts do)."""
    return (df["left_id"].str.strip() != "") & (df["left_id"].str.strip() == df["right_id"].str.strip())


def predict_heuristic(df: pd.DataFrame, name_thr: float = 0.90) -> pd.Series:
    """Normalised-ID equality OR (high name similarity AND same postcode) OR very high name similarity."""
    out = []
    for row in df.itertuples(index=False):
        li, ri = norm_id(row.left_id), norm_id(row.right_id)
        if li and ri and li == ri:
            out.append(1)
            continue
        a, b = core_name(row.left_name), core_name(row.right_name)
        sim = difflib.SequenceMatcher(None, a, b).ratio()
        same_pc = row.left_postcode.replace(" ", "") != "" and row.left_postcode.replace(" ", "") == row.right_postcode.replace(" ", "").replace(" ", "")
        if sim >= 0.985:
            out.append(1)
        elif sim >= name_thr and same_pc:
            out.append(1)
        else:
            out.append(0)
    return pd.Series(out, index=df.index, dtype=int)


# --------------------------------------------------------------------------- scoring
def score(df: pd.DataFrame, pred) -> dict:
    p = pd.Series(pred).astype(int).reset_index(drop=True)
    y = df["label"].astype(int).reset_index(drop=True)
    tp = int(((p == 1) & (y == 1)).sum())
    fp = int(((p == 1) & (y == 0)).sum())
    fn = int(((p == 0) & (y == 1)).sum())
    tn = int(((p == 0) & (y == 0)).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    per_type = {}
    for t, g in df.assign(_p=p.values).groupby("pair_type"):
        gy = g["label"].astype(int)
        gp = g["_p"].astype(int)
        per_type[t] = {"n": int(len(g)), "accuracy": round(float((gy == gp).mean()), 4),
                       "tp": int(((gp == 1) & (gy == 1)).sum()), "fp": int(((gp == 1) & (gy == 0)).sum()),
                       "fn": int(((gp == 0) & (gy == 1)).sum()), "tn": int(((gp == 0) & (gy == 0)).sum())}
    return {"n": int(len(df)), "accuracy": round(float((p.values == y.values).mean()), 4),
            "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4),
            "tp": tp, "fp": fp, "fn": fn, "tn": tn, "per_type": per_type}


def run_agent(df: pd.DataFrame, cmd: str) -> pd.Series:
    cols = ["pair_id", "left_id", "left_name", "left_address", "left_postcode",
            "right_id", "right_name", "right_address", "right_postcode"]
    payload = "\n".join(json.dumps({c: str(r[c]) for c in cols}, ensure_ascii=False) for _, r in df.iterrows())
    r = subprocess.run(cmd, shell=True, input=payload, capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        raise SystemExit("agent failed: " + (r.stderr or "")[-800:])
    pred = {}
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        o = json.loads(line)
        pred[str(o["pair_id"])] = int(o.get("match", 0))
    return df["pair_id"].map(lambda x: pred.get(str(x), 0)).astype(int)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pairs", default=str(PAIRS))
    ap.add_argument("--agent-cmd", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    df = load_pairs(a.pairs)
    res = {"bench": "STRATA-ER-Bench v1", "pairs": int(len(df)),
           "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"), "baselines": {}}
    res["baselines"]["naive_exact_id"] = score(df, predict_naive_id(df))
    res["baselines"]["heuristic_norm_id_name"] = score(df, predict_heuristic(df))
    if a.agent_cmd:
        res["agent"] = score(df, run_agent(df, a.agent_cmd))
        res["agent"]["cmd"] = a.agent_cmd
    if a.out:
        pathlib.Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if not a.quiet:
        print(json.dumps(res, ensure_ascii=False, indent=1))
        print("\nFull production lake (2.006M entities), MCP endpoint and $29 single-entity verification pack: "
              "https://determinationdata.com/checkout/mor?sku=DD-ICE29-VERIFY&src=er_bench  |  https://mcprush.com")
    return 0


if __name__ == "__main__":
    sys.exit(main())
