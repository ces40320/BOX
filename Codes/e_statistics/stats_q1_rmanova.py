# -*- coding: utf-8 -*-
"""Q1 (W2-A): app comparison on subject means — one-way rmANOVA + paired contrasts.

LMM_Q2_PLAN §4.1, D16. Input: Statistics/long/q1_subject_means_{roster}.csv (subject = sub,
so no cycle-level pseudoreplication). Output: Statistics/models/q1_{roster}/.
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd
import pingouin as pg
from scipy import stats

from stats_io import stats_long_dir, stats_models_dir

DVS = ("RMSE_Resultant_vector_Nkg", "RMSE_Vertical_Nkg", "RMSE_Horizontal_vector_Nkg")
APPS = ("HeavyHand", "preRiCTO", "postRiCTO")
# (a, b, role): difference = a − b
CONTRASTS = (
    ("postRiCTO", "preRiCTO", "planned"),
    ("postRiCTO", "HeavyHand", "planned"),
    ("preRiCTO", "HeavyHand", "reference"),
)


def holm(p: np.ndarray) -> np.ndarray:
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adj[i] = running
    return adj


def paired_contrasts(wide: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for a, b, role in CONTRASTS:
        x, y = wide[a].to_numpy(float), wide[b].to_numpy(float)
        d = x - y
        n = len(d)
        md, sd = d.mean(), d.std(ddof=1)
        se = sd / np.sqrt(n)
        tcrit = stats.t.ppf(0.975, n - 1)
        t = md / se
        d_av = md / ((x.std(ddof=1) + y.std(ddof=1)) / 2)  # Lakens 2013 d_av
        g_av = d_av * (1 - 3 / (4 * (n - 1) - 1))  # Hedges small-sample correction
        rows.append(dict(contrast=f"{a} - {b}", role=role, n=n, mean_diff=md,
                         ci95_lo=md - tcrit * se, ci95_hi=md + tcrit * se, t=t, df=n - 1,
                         p_unc=2 * stats.t.sf(abs(t), n - 1), d_av=d_av, g_av=g_av))
    out = pd.DataFrame(rows)
    # ASSUMPTION: correction family = all 3 contrasts (2 planned + 1 reference), the conservative choice.
    p = out["p_unc"].to_numpy()
    out["p_bonferroni"] = np.minimum(1.0, p * len(p))
    out["p_holm"] = holm(p)
    out["conclusion_differs"] = (out["p_bonferroni"] < 0.05) != (out["p_holm"] < 0.05)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default="n7")
    ap.add_argument("--phase", default=None, choices=["onset", "offset"],
                    help="exploratory phase input from build_q2_phase.py")
    a = ap.parse_args()
    tag = f"{a.phase}_{a.roster}" if a.phase else a.roster
    df = pd.read_csv(stats_long_dir() / f"q1_subject_means_{tag}.csv")
    out = stats_models_dir() / f"q1_{tag}"
    out.mkdir(parents=True, exist_ok=True)
    aovs, cons, desc = [], [], []
    for dv in DVS:
        wide = df.pivot(index="sub", columns="app", values=dv)[list(APPS)]
        if wide.isna().any().any():
            raise ValueError(f"{dv}: missing subject × app cells\n{wide[wide.isna().any(axis=1)]}")
        aov = pg.rm_anova(data=df, dv=dv, within="app", subject="sub", correction=True, effsize="np2")
        aovs.append(aov.assign(DV=dv))
        cons.append(paired_contrasts(wide).assign(DV=dv))
        desc.append(wide.agg(["mean", "std"]).T.reset_index().assign(DV=dv))
    pd.concat(aovs).to_csv(out / "q1_rmanova.csv", index=False)
    pd.concat(cons).to_csv(out / "q1_contrasts.csv", index=False)
    pd.concat(desc).to_csv(out / "q1_descriptives.csv", index=False)
    print(f"[q1] {tag}: wrote {out}")


if __name__ == "__main__":
    main()
