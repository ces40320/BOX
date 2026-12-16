# -*- coding: utf-8 -*-
"""Hand load share L/(L+R) reproduction for LMM_Q2_PLAN §7 / D7 (task W1-D).

Vertical axis, mean over the mid-contact window p025..p075 (inclusive) per
trial (sub x cond x seg), share_L = L_mean / (L_mean + R_mean).

Outputs (Analysis/Asymmetric/Statistics/long/):
  hand_share_{roster}.csv          row level
  hand_share_summary_{roster}.csv  section x app; two SD definitions:
    mean_trial / sd_trial            pooled over trials (SD across trials, ddof=1)
    mean_subj  / sd_subj / n_subj    across per-subject means (ddof=1)

Run: python check_hand_share.py [--roster n8 n7]
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import pandas as pd

import stats_inputs as si

APPS_SHARE = ("MeasuredEHF", "postRiCTO")
AXIS = "Vertical"
WIN = [f"p{i:03d}" for i in range(25, 76)]  # p025..p075 inclusive


def window_mean(df: pd.DataFrame) -> pd.Series:
    return df[WIN].mean(axis=1)


def pair_share(sub: str, section: str, app: str, left: pd.DataFrame, right: pd.DataFrame) -> pd.DataFrame:
    """Pair L/R rows of one section file pair by (cond, seg); key sets must match."""
    for side, d in (("L", left), ("R", right)):
        if d.duplicated(["cond", "seg"]).any():
            raise ValueError(f"{sub} {app} {section} {side}: duplicate (cond, seg) rows")
    kl = set(zip(left["cond"], left["seg"]))
    kr = set(zip(right["cond"], right["seg"]))
    if kl != kr:
        raise ValueError(f"{sub} {app} {section}: L/R key mismatch, L-only={sorted(kl - kr)[:5]}, R-only={sorted(kr - kl)[:5]}")
    l = left[["cond", "seg"]].assign(L_mean_N=window_mean(left))
    r = right[["cond", "seg"]].assign(R_mean_N=window_mean(right))
    out = l.merge(r, on=["cond", "seg"], validate="one_to_one")
    bad = [s for s in out["seg"] if si.section_from_seg(s) != section]
    if bad:
        raise ValueError(f"{sub} {app} {section}: seg/section mismatch {bad[:5]}")
    out["share_L"] = out["L_mean_N"] / (out["L_mean_N"] + out["R_mean_N"])
    out.insert(0, "sub", sub)
    out["section"] = section
    out["app"] = app
    return out[["sub", "cond", "seg", "section", "app", "L_mean_N", "R_mean_N", "share_L"]]


def build_rows(roster: str, root: Optional[Path] = None) -> pd.DataFrame:
    parts = []
    for app in APPS_SHARE:
        files = {(f.sub, f.section, f.hand): f.path for f in si.series_files(app, AXIS, root=root, roster=roster)}
        pairs = sorted({(s, sec) for s, sec, _ in files})
        for sub, sec in pairs:
            if (sub, sec, "L") not in files or (sub, sec, "R") not in files:
                raise FileNotFoundError(f"{app}/{AXIS}: missing L or R file for {sub} {sec}")
            parts.append(pair_share(sub, sec, app,
                                    si.read_series(files[(sub, sec, "L")]),
                                    si.read_series(files[(sub, sec, "R")])))
    if not parts:
        raise FileNotFoundError(f"No series files for roster {roster}")
    rows = pd.concat(parts, ignore_index=True)
    # Both apps must cover the same trials.
    k = {a: set(map(tuple, g[["sub", "cond", "seg"]].to_numpy())) for a, g in rows.groupby("app")}
    if len(set(map(frozenset, k.values()))) != 1:
        raise ValueError(f"Trial key sets differ between apps: { {a: len(v) for a, v in k.items()} }")
    return rows


def summarize(rows: pd.DataFrame) -> pd.DataFrame:
    g = rows.groupby(["section", "app"])["share_L"]
    trial = g.agg(mean_trial="mean", sd_trial="std", n_trials="size")
    subj = rows.groupby(["section", "app", "sub"])["share_L"].mean().groupby(["section", "app"])
    subj = subj.agg(mean_subj="mean", sd_subj="std", n_subj="size")
    return trial.join(subj).reset_index()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--roster", nargs="+", default=["n8", "n7"])
    ap.add_argument("--root", type=Path, default=None, help="EHF root (default: analysis_utils)")
    a = ap.parse_args(argv)
    root = si.ehf_root(a.root)
    out_dir = root.parent / "Statistics" / "long"
    out_dir.mkdir(parents=True, exist_ok=True)
    for roster in a.roster:
        rows = build_rows(roster, root)
        summ = summarize(rows)
        rows.to_csv(out_dir / f"hand_share_{roster}.csv", index=False)
        summ.to_csv(out_dir / f"hand_share_summary_{roster}.csv", index=False)
        n = rows.groupby("app").size().to_dict()
        print(f"[{roster}] trials per app: {n}")
        with pd.option_context("display.width", 200, "display.precision", 4):
            print(summ.to_string(index=False))


if __name__ == "__main__":
    main()
