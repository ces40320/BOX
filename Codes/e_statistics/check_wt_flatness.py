# -*- coding: utf-8 -*-
"""LMM_Q2_PLAN §4.5 pre-check: is postRiCTO w(t) flat (~1) over p025..p075?

p000..p100 span the MeasuredEHF 5 N contact window [gt_on, gt_off] linearly
(run_ehf_analysis: align_force_to_gt_window + resample_series_by_time), so
w at p_k = interp(gt_on + k/100*(gt_off-gt_on)) of the RiCTO timeseries w_smooth.
# ASSUMPTION: RiCTO timeseries time axis = MOT time axis (same seg ID/SO clock).

Out: Statistics/long/wt_flatness_{roster}.csv (one row per sub x cond x seg)
     Statistics/long/wt_flatness_summary_{roster}.csv
Run: python check_wt_flatness.py [--roster n7]
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

import stats_inputs as si

WIN_K = np.arange(25, 76)  # p025..p075 inclusive
THR = 0.99


def gt_windows(sub: str) -> pd.DataFrame:
    p = si.ehf_root() / "MeasuredEHF" / "_metrics" / f"resample_scale_{sub}.csv"
    d = pd.read_csv(p)
    d = d[d["contact_source"] == "MeasuredEHF:gt_5n"][["cond", "seg", "gt_on", "gt_off"]]
    if d.duplicated(["cond", "seg"]).any():
        raise ValueError(f"{p}: duplicate MeasuredEHF rows")
    return d


def wt_row(sub: str, cond: str, seg: str, on: float, off: float) -> dict:
    ts = (si.ehf_root().parent / "RiCTO" / "TimeSeries" / sub / cond
          / f"{sub}_{cond}_{seg}_RiCTO_timeseries.csv")
    d = pd.read_csv(ts)
    t = on + WIN_K / 100.0 * (off - on)
    if t[0] < d["time"].iloc[0] or t[-1] > d["time"].iloc[-1]:
        raise ValueError(f"{ts}: window outside timeseries range")
    w = np.interp(t, d["time"].to_numpy(float), d["w_smooth"].to_numpy(float))
    flat = w >= THR
    return {"_w": w, "sub": sub, "cond": cond, "seg": seg, "w_min": float(w.min()),
            "w_mean": float(w.mean()), "frac_ge_099": float(flat.mean()),
            "all_ge_099": bool(flat.all())}


def run(roster: str) -> pd.DataFrame:
    keys = pd.read_csv(si.ehf_root().parent / "Statistics" / "long" / f"q2_biasdiff_{roster}.csv")
    keys = keys[["sub", "cond", "seg"]].drop_duplicates()
    rows = []
    for sub, g in keys.groupby("sub"):
        win = gt_windows(sub).merge(g, on=["cond", "seg"], how="right", validate="1:1")
        if win["gt_on"].isna().any():
            raise ValueError(f"{sub}: missing gt window for {win[win.gt_on.isna()][['cond','seg']].values}")
        rows += [wt_row(sub, r.cond, r.seg, r.gt_on, r.gt_off) for r in win.itertuples()]
    return pd.DataFrame(rows)


def masked_long(df: pd.DataFrame, roster: str) -> pd.DataFrame:
    """Plan §4.5 fallback: q2_long copy whose bias_Vertical_Nkg averages only
    p025..p075 points with w >= 0.99 (per hand; L − R is derived in R as before)."""
    cols = [f"p{k:03d}" for k in WIN_K]
    diff = {}
    for sign, app in ((1, "postRiCTO"), (-1, si.REF_APP)):
        for f in si.series_files(app, "Vertical", roster=roster):
            d = si.read_series(f.path)
            v = d[cols].to_numpy(float)
            for c, g, row in zip(d["cond"], d["seg"], v):
                k = (f.sub, c, g, f.hand)
                diff[k] = diff.get(k, 0) + sign * row
    q = pd.read_csv(si.ehf_root().parent / "Statistics" / "long" / f"q2_long_{roster}.csv")
    wmap = {(s_, c, g): w for s_, c, g, w in zip(df["sub"], df["cond"], df["seg"], df["_w"])}
    keys = list(zip(q["sub"], q["cond"], q["seg"], q["hand"]))
    full = np.array([diff[k].mean() for k in keys]) / q["box_mass_kg"].to_numpy()
    err = np.nanmax(np.abs(full - q["bias_Vertical_Nkg"].to_numpy()))
    if err > 1e-9:
        raise ValueError(f"full-window recomputation mismatch {err}")
    masked = []
    for k in keys:
        m = wmap[k[:3]] >= THR
        if not m.any():
            raise ValueError(f"{k}: no w >= {THR} point in window")
        masked.append(diff[k][m].mean())
    q["bias_Vertical_Nkg"] = np.array(masked) / q["box_mass_kg"].to_numpy()
    return q


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default="n7")
    ap.add_argument("--masked-bias", action="store_true",
                    help="also write q2_long_wflat_{roster}.csv (w>=0.99 points only)")
    a = ap.parse_args()
    df = run(a.roster)
    out = si.ehf_root().parent / "Statistics" / "long"
    if a.masked_bias:
        masked_long(df, a.roster).to_csv(out / f"q2_long_wflat_{a.roster}.csv", index=False)
    df = df.drop(columns="_w")
    df.to_csv(out / f"wt_flatness_{a.roster}.csv", index=False)
    df["section"] = df["seg"].map(si.section_from_seg)
    summ = df.groupby("section").agg(n=("seg", "size"), frac_all_flat=("all_ge_099", "mean"),
                                     mean_frac_ge_099=("frac_ge_099", "mean"),
                                     min_w_min=("w_min", "min"), p05_w_min=("w_min", lambda s: s.quantile(.05)))
    summ.loc["ALL"] = [len(df), df.all_ge_099.mean(), df.frac_ge_099.mean(), df.w_min.min(), df.w_min.quantile(.05)]
    summ.to_csv(out / f"wt_flatness_summary_{a.roster}.csv")
    print(summ.to_string())


if __name__ == "__main__":
    main()
