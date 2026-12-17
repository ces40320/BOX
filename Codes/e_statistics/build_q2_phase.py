# -*- coding: utf-8 -*-
"""Phase-wise (exploratory) Q1/Q2 inputs: onset p000–p024, offset p075–p100.

Post-hoc extension requested 2026-12-17 (not in the pre-registered plan): the
mid window p025–p075 is where postRiCTO w(t) ≈ 1, so errors there are nearly
app-agnostic; the RiCTO ramps act at contact onset/offset. Phase bounds follow
analysis_utils.RMSE_QUARTILES q1 = [0, 25), q4 = [75, 101) (point indices).

For each phase it recomputes, from the 101-point EHF series:
  RMSE per axis (all apps vs MeasuredEHF) → same schema as RMSE_all_apps,
  then reuses build_q2_long.build_q2 / build_q1 / build_biasdiff;
  Vertical bias mean(post − ref) over the phase;
  phase Δ = pooled median LOO RMSD of MeasuredEHF over the phase points
  (same definition as compute_delta_rmsd, §5.1, restricted window).
Validation: phase "full" (all 101 points) must reproduce RMSE_all_apps RMSE_full.

Out: Statistics/long/q2_long_{phase}_{roster}.csv, q2_biasdiff_{phase}_{roster}.csv,
     q1_subject_means_{phase}_{roster}.csv, Statistics/margin/delta_overall_{phase}_{roster}.csv
Run: python build_q2_phase.py [--roster n7] [--phases onset offset]
"""
from __future__ import annotations

import argparse
from typing import Dict, Sequence

import numpy as np
import pandas as pd

import build_q2_long as bq
import compute_delta_rmsd as cd
import stats_inputs as si

PHASES: Dict[str, Sequence[int]] = {"full": range(0, 101), "onset": range(0, 25),
                                    "offset": range(75, 101)}
AXES4 = ("ML", "Vertical", "AP", "Resultant")


def _pc(phase: str) -> list:
    return [f"p{i:03d}" for i in PHASES[phase]]


def _series(app: str, axis: str, roster: str) -> Dict[tuple, pd.DataFrame]:
    out = {}
    for f in si.series_files(app, axis, roster=roster):
        d = si.read_series(f.path)
        if d.duplicated(["cond", "seg"]).any():
            raise ValueError(f"{f.path}: duplicate (cond, seg)")
        out[(f.sub, f.hand, f.section)] = d.set_index(["cond", "seg"])
    return out


def phase_metrics(roster: str, phase: str) -> pd.DataFrame:
    """RMSE_all_apps-like rows (N) over the phase window, from the series."""
    pc = _pc(phase)
    rows = []
    for axis in AXES4:
        ref = _series(si.REF_APP, axis, roster)
        for app in si.APPS:
            est = _series(app, axis, roster)
            if set(est) != set(ref):
                raise ValueError(f"{app} {axis}: file set differs from {si.REF_APP}")
            for k, e in est.items():
                r = ref[k]
                if set(e.index) != set(r.index):
                    raise ValueError(f"{app} {axis} {k}: (cond, seg) rows differ")
                r = r.loc[e.index]
                rm = np.sqrt(np.mean((e[pc].to_numpy(float) - r[pc].to_numpy(float)) ** 2, axis=1))
                rows.append(pd.DataFrame({"sub": k[0], "cond": e.index.get_level_values(0),
                                          "section": k[2], "seg": e.index.get_level_values(1),
                                          "hand": k[1], "axis": axis, "app": app, "RMSE_full": rm}))
    return pd.concat(rows, ignore_index=True)


def phase_bias(roster: str, phase: str) -> pd.DataFrame:
    pc = _pc(phase)
    post, ref = _series(bq.POST, "Vertical", roster), _series(si.REF_APP, "Vertical", roster)
    rows = []
    for k, p in post.items():
        r = ref[k].loc[p.index]
        rows.append(pd.DataFrame({"sub": k[0], "hand": k[1], "section": k[2],
                                  "cond": p.index.get_level_values(0), "seg": p.index.get_level_values(1),
                                  "bias_Vertical_N": (p[pc].to_numpy(float) - r[pc].to_numpy(float)).mean(axis=1)}))
    return pd.concat(rows, ignore_index=True)


def phase_delta(roster: str, phase: str) -> pd.DataFrame:
    pc = _pc(phase)
    files = cd._load_axis_tables(None, roster)
    rows = []
    for (sub, hand, section), d in sorted(files.items()):
        idx = {a: d[a].set_index(["cond", "seg"]) for a in cd.AXES3}
        for cond in pd.unique(d["ML"]["cond"]):
            segs = d["ML"].loc[d["ML"]["cond"] == cond, "seg"].tolist()
            if len(segs) < cd.MIN_CYCLES:
                continue
            mass = si.parse_box_mass_kg(cond)
            arrs = {a: idx[a].loc[[(cond, s) for s in segs], pc].to_numpy(float) / mass for a in cd.AXES3}
            r = cd.cell_rows(arrs)
            for i, s in enumerate(segs):
                rows.append({"sub": sub, **{f"RMSD_{v}_Nkg": r[v][i] for v in cd.DVS}})
    return cd.overall(pd.DataFrame(rows))


def validate_full(roster: str) -> float:
    m = phase_metrics(roster, "full")
    ref = bq.load_metrics(roster)
    j = m.merge(ref[["sub", "cond", "seg", "hand", "axis", "app", "RMSE_full"]],
                on=["sub", "cond", "seg", "hand", "axis", "app"], suffixes=("", "_ref"), validate="1:1")
    if len(j) != len(m):
        raise ValueError(f"full-phase rows {len(m)} vs matched {len(j)}")
    err = float(np.nanmax(np.abs(j["RMSE_full"] - j["RMSE_full_ref"])))
    if err > 1e-6:
        raise ValueError(f"series RMSE does not reproduce RMSE_all_apps (max |diff| {err})")
    return err


def run(roster: str, phase: str) -> None:
    metrics = phase_metrics(roster, phase)
    q2 = bq.build_q2(metrics, phase_bias(roster, phase), roster)
    bd, q1 = bq.build_biasdiff(q2), bq.build_q1(metrics)
    d = bq.out_dir()
    for name, df in (("q2_long", q2), ("q2_biasdiff", bd), ("q1_subject_means", q1)):
        df.to_csv(d / f"{name}_{phase}_{roster}.csv", index=False)
    dl = phase_delta(roster, phase)
    md = d.parent / "margin"
    dl.to_csv(md / f"delta_overall_{phase}_{roster}.csv", index=False)
    print(f"[{phase}] q2 rows {len(q2)}, biasdiff {len(bd)}, q1 {len(q1)}")
    print(dl[["DV", "median"]].to_string(index=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default="n7")
    ap.add_argument("--phases", nargs="+", default=["onset", "offset"], choices=["onset", "offset"])
    a = ap.parse_args()
    print(f"[validate] full-window series RMSE vs RMSE_all_apps max |diff| = {validate_full(a.roster):.2e}")
    for ph in a.phases:
        run(a.roster, ph)


if __name__ == "__main__":
    main()
