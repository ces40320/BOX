# -*- coding: utf-8 -*-
"""Build Q2 long / Q2 bias-diff / Q1 subject-mean tables (LMM_Q2_PLAN W1-A, §3.1, §3.2, §4.1, §4.5).

Outputs (``Analysis/Asymmetric/Statistics/long/``):
  q2_long_{roster}.csv, q2_biasdiff_{roster}.csv, q1_subject_means_{roster}.csv

Units: every RMSE/bias column is N / box (whole) mass kg (D1), mass parsed strictly (D2).
z-scores (``bodymass_z``, ``height_z``): computed at SUBJECT level over the roster
(one value per subject), sample SD (ddof=1).
BLINDING (§8): this script prints only row counts, paths and validation results.

Usage:  python Codes/e_statistics/build_q2_long.py --roster n7
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

import stats_inputs as si

POST = "postRiCTO"
AXIS3 = ("ML", "Vertical", "AP")
DV_COLS = ["RMSE_ML_Nkg", "RMSE_Vertical_Nkg", "RMSE_AP_Nkg", "RMSE_Resultant_vector_Nkg",
           "RMSE_Resultant_magnitude_Nkg", "RMSE_Horizontal_vector_Nkg"]
Q2_COLS = ["sub", "cond", "seg", "cond_seg", "section", "hand", "tempo_bpm", "box_mass_kg",
           "load_level", "heavy_mass_kg", "body_mass_kg", "height_mm", "bodymass_z", "height_z",
           "mass_norm_within", "mass_norm_between", *DV_COLS, "bias_Vertical_Nkg"]
# ASSUMPTION: carrying window p025..p075 inclusive (plan §3.1)
BIAS_COLS = [f"p{i:03d}" for i in range(25, 76)]
ROW_KEYS = ["sub", "cond", "section", "seg", "hand"]


def out_dir(root: Optional[Path] = None) -> Path:
    return si.ehf_root(root).parent / "Statistics" / "long"


def wide_rmse(metrics: pd.DataFrame) -> pd.DataFrame:
    """Pivot RMSE_all_apps rows (axis) to one row per sub×cond×section×seg×hand×app, N/kg."""
    m = metrics.copy()
    piv = m.pivot_table(index=ROW_KEYS + ["app"], columns="axis", values="RMSE_full", aggfunc="count")
    if (piv.fillna(0) > 1).any().any():
        raise ValueError("Duplicate axis rows for a key in RMSE_all_apps")
    w = m.pivot(index=ROW_KEYS + ["app"], columns="axis", values="RMSE_full")
    missing_axes = [a for a in (*AXIS3, "Resultant") if a not in w.columns]
    if missing_axes:
        raise ValueError(f"RMSE metrics lack axes {missing_axes}")
    bad = w[list(AXIS3)].isna().any(axis=1)
    if bad.any():
        raise ValueError(f"Missing ML/Vertical/AP RMSE for {int(bad.sum())} keys, e.g. "
                         f"{list(w.index[bad][:3])}")
    w = w.reset_index()
    mass = w["cond"].map(si.parse_box_mass_kg)  # raises on bad condition (D2)
    out = w[ROW_KEYS + ["app"]].copy()
    out["box_mass_kg"] = mass
    for a in AXIS3:
        out[f"RMSE_{a}_Nkg"] = w[a] / mass
    out["RMSE_Resultant_vector_Nkg"] = np.sqrt(w["ML"] ** 2 + w["Vertical"] ** 2 + w["AP"] ** 2) / mass
    out["RMSE_Resultant_magnitude_Nkg"] = w["Resultant"] / mass
    out["RMSE_Horizontal_vector_Nkg"] = np.sqrt(w["AP"] ** 2 + w["ML"] ** 2) / mass
    return out


def vertical_bias(roster: str, root: Optional[Path] = None) -> pd.DataFrame:
    """mean_{p025..p075}(postRiCTO − MeasuredEHF), Vertical, in N (÷ mass applied later)."""
    post = {(f.sub, f.hand, f.section): f.path for f in si.series_files(POST, "Vertical", root=root, roster=roster)}
    ref = {(f.sub, f.hand, f.section): f.path for f in si.series_files(si.REF_APP, "Vertical", root=root, roster=roster)}
    if set(post) != set(ref):
        raise ValueError(f"Vertical series file sets differ: {sorted(set(post) ^ set(ref))}")
    rows = []
    for k in sorted(post):
        p, r = si.read_series(post[k]), si.read_series(ref[k])
        for d, path in ((p, post[k]), (r, ref[k])):
            if d.duplicated(["cond", "seg"]).any():
                raise ValueError(f"{path}: duplicate (cond, seg)")
        if set(zip(p.cond, p.seg)) != set(zip(r.cond, r.seg)):
            raise ValueError(f"(cond, seg) rows differ between {post[k]} and {ref[k]}")
        m = p.merge(r, on=["cond", "seg"], suffixes=("_p", "_r"), validate="1:1")
        diff = m[[c + "_p" for c in BIAS_COLS]].to_numpy() - m[[c + "_r" for c in BIAS_COLS]].to_numpy()
        rows.append(pd.DataFrame({"sub": k[0], "hand": k[1], "section": k[2], "cond": m.cond,
                                  "seg": m.seg, "bias_Vertical_N": diff.mean(axis=1)}))
    return pd.concat(rows, ignore_index=True)


def load_metrics(roster: str, root: Optional[Path] = None) -> pd.DataFrame:
    return pd.concat([si.read_rmse_metrics(s, root=root) for s in si.roster_subjects(roster)],
                     ignore_index=True)


def build_q2(metrics: pd.DataFrame, bias: pd.DataFrame, roster: str, subjects=None) -> pd.DataFrame:
    w = wide_rmse(metrics)
    q = w[w["app"] == POST].drop(columns="app").reset_index(drop=True)
    si.assert_unique_keys(q)
    n0 = len(q)
    q = q.merge(bias, on=ROW_KEYS, how="left", validate="1:1")
    if q["bias_Vertical_N"].isna().any():
        raise ValueError(f"{int(q['bias_Vertical_N'].isna().sum())} q2 rows lack a Vertical bias series row")
    assert len(q) == n0
    q["bias_Vertical_Nkg"] = q.pop("bias_Vertical_N") / q["box_mass_kg"]
    q["cond_seg"] = [si.cond_seg_key(s, c, g) for s, c, g in zip(q["sub"], q["cond"], q["seg"])]
    q["tempo_bpm"] = q["cond"].map(si.parse_tempo_bpm)
    q["load_level"] = q["box_mass_kg"].map(si.load_level)

    info = pd.DataFrame([si.subject_info(s, subjects) for s in si.roster_subjects(roster)])
    for src, dst in (("body_mass_kg", "bodymass_z"), ("height_mm", "height_z")):
        info[dst] = (info[src] - info[src].mean()) / info[src].std(ddof=1)
    q = q.merge(info[["sub", "heavy_mass_kg", "body_mass_kg", "height_mm", "bodymass_z", "height_z"]],
                on="sub", how="left", validate="m:1")
    mn = q["box_mass_kg"] / q["body_mass_kg"]
    q["mass_norm_between"] = mn.groupby(q["sub"]).transform("mean")
    q["mass_norm_within"] = mn - q["mass_norm_between"]
    return q[Q2_COLS].sort_values(["sub", "cond", "section", "seg", "hand"]).reset_index(drop=True)


def build_biasdiff(q2: pd.DataFrame) -> pd.DataFrame:
    keep = ["sub", "cond", "seg", "cond_seg", "section", "tempo_bpm", "load_level", "box_mass_kg"]
    piv = q2.pivot(index=keep, columns="hand", values="bias_Vertical_Nkg")
    n_unpaired = int(piv.isna().any(axis=1).sum())
    piv = piv.dropna()  # cycles lacking one hand cannot form L − R
    out = piv.reset_index()[keep]
    out["bias_diff_LR_Vertical_Nkg"] = (piv["L"] - piv["R"]).to_numpy()
    out.attrs["n_unpaired"] = n_unpaired
    return out


def build_q1(metrics: pd.DataFrame) -> pd.DataFrame:
    w = wide_rmse(metrics)
    cell = ["sub", "app", "cond", "section", "hand"]
    c = w.groupby(cell)[DV_COLS].mean()
    c["n_cyc"] = w.groupby(cell).size()
    g = c.groupby(level=["sub", "app"])
    out = g[DV_COLS].mean()
    out["n_cells"] = g.size()
    out["n_cycles"] = g["n_cyc"].sum()
    return out.reset_index()


def run(roster: str, root: Optional[Path] = None) -> dict:
    metrics = load_metrics(roster, root)
    q2 = build_q2(metrics, vertical_bias(roster, root), roster)
    n_vert = int(((metrics["app"] == POST) & (metrics["axis"] == "Vertical")).sum())
    if len(q2) != n_vert:
        raise ValueError(f"q2 rows {len(q2)} != postRiCTO Vertical metric rows {n_vert}")
    bd, q1 = build_biasdiff(q2), build_q1(metrics)
    d = out_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for name, df in (("q2_long", q2), ("q2_biasdiff", bd), ("q1_subject_means", q1)):
        paths[name] = d / f"{name}_{roster}.csv"
        df.to_csv(paths[name], index=False)
    print(f"[{roster}] postRiCTO Vertical metric rows = {n_vert}; q2_long rows = {len(q2)}")
    print(f"[{roster}] q2_biasdiff rows = {len(bd)} (unpaired cycles dropped: {bd.attrs['n_unpaired']})")
    print(f"[{roster}] q1_subject_means rows = {len(q1)}")
    for p in paths.values():
        print(f"  wrote {p}")
    return {"n_vertical": n_vert, "q2": q2, "biasdiff": bd, "q1": q1, "paths": paths}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--roster", default="n7", choices=sorted(si.ROSTERS))
    run(ap.parse_args().roster)
