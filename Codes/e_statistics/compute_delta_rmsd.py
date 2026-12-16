# -*- coding: utf-8 -*-
"""W1-B: cycle-to-cycle LOO RMSD of MeasuredEHF for the equivalence margin Δ.

LMM_Q2_PLAN §5 / D12 / D14 / §3.3 / §9-1 R1. Inputs only through ``stats_inputs``.

    python compute_delta_rmsd.py --roster n7

Outputs (``Analysis/Asymmetric/Statistics/margin/``):
    delta_rmsd_{roster}.csv     one row per sub×cond×section×hand×seg (left-out cycle)
    delta_summary_{roster}.csv  one row per cell (+ sigma_hat_pointwise_*, comparison only)
    delta_overall_{roster}.csv  one row per DV (overall median = candidate Δ)
Δ itself is NOT written to the plan here (W2-Δ, main session).
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd

import stats_inputs as si

AXES3 = ("ML", "Vertical", "AP")
MIN_CYCLES = 4
DVS = ("ML", "Vertical", "AP", "Resultant_vector", "Horizontal_vector")
CELL_COLS = ["sub", "cond", "section", "hand"]


def loo_rmsd(F: np.ndarray) -> np.ndarray:
    """F: (n_cycles, T). RMSD of each cycle vs mean of the other n−1 cycles."""
    n = F.shape[0]
    loo_mean = (F.sum(axis=0, keepdims=True) - F) / (n - 1)
    return np.sqrt(np.mean((F - loo_mean) ** 2, axis=1))


def sigma_hat_pointwise(F: np.ndarray) -> float:
    """sqrt(mean_t s²(t)), s² across-cycle sample variance (ddof=1). Comparison only (R1)."""
    return float(np.sqrt(np.mean(np.var(F, axis=0, ddof=1))))


def cell_rows(arrs: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    """arrs: axis -> (n, T) in N/kg. Returns DV -> per-cycle RMSD."""
    r = {a: loo_rmsd(arrs[a]) for a in AXES3}
    r["Resultant_vector"] = np.sqrt(r["ML"] ** 2 + r["Vertical"] ** 2 + r["AP"] ** 2)
    r["Horizontal_vector"] = np.sqrt(r["AP"] ** 2 + r["ML"] ** 2)
    return r


def _load_axis_tables(root: Optional[Path], roster: Optional[str]) -> Dict[Tuple[str, str, str], Dict[str, pd.DataFrame]]:
    files: Dict[Tuple[str, str, str], Dict[str, pd.DataFrame]] = {}
    for axis in AXES3:
        for sf in si.series_files(si.REF_APP, axis, root=root, roster=roster):
            df = si.read_series(sf.path)
            bad = [s for s in df["seg"] if si.section_from_seg(s) != sf.section]
            if bad:
                raise ValueError(f"{sf.path}: seg(s) {bad[:3]} not in section {sf.section}")
            files.setdefault((sf.sub, sf.hand, sf.section), {})[axis] = df
    for k, d in files.items():
        if set(d) != set(AXES3):
            raise ValueError(f"{k}: missing axis file(s) {sorted(set(AXES3) - set(d))}")
    return files


def compute(root: Optional[Path] = None, roster: Optional[str] = "n7"):
    """Returns (rows_df, summary_df, skipped_df)."""
    files = _load_axis_tables(root, roster)
    rows, summ, skipped = [], [], []
    for (sub, hand, section), d in sorted(files.items()):
        keys = {a: list(zip(d[a]["cond"].astype(str), d[a]["seg"].astype(str))) for a in AXES3}
        for a in AXES3:
            if len(set(keys[a])) != len(keys[a]):
                raise ValueError(f"{sub} {hand} {section} {a}: duplicate (cond, seg) rows")
        if not (keys["ML"] == keys["Vertical"] == keys["AP"]):
            # Order may differ legitimately only if sets match; require sets equal then align.
            if not (set(keys["ML"]) == set(keys["Vertical"]) == set(keys["AP"])):
                raise ValueError(f"{sub} {hand} {section}: (cond, seg) keys differ across ML/Vertical/AP")
        pc = [c for c in d["ML"].columns if c.startswith("p")]
        idx = {a: d[a].set_index(["cond", "seg"]) for a in AXES3}
        for cond in pd.unique(d["ML"]["cond"]):
            segs = d["ML"].loc[d["ML"]["cond"] == cond, "seg"].tolist()
            n = len(segs)
            cell = dict(sub=sub, cond=cond, section=section, hand=hand)
            if n < MIN_CYCLES:
                skipped.append({**cell, "n_cycles": n})
                continue
            mass = si.parse_box_mass_kg(cond)  # whole box mass (D2)
            arrs = {a: idx[a].loc[[(cond, s) for s in segs], pc].to_numpy(float) / mass for a in AXES3}
            for a in AXES3:
                if not np.isfinite(arrs[a]).all():
                    raise ValueError(f"{cell} {a}: non-finite values")
            r = cell_rows(arrs)
            for i, s in enumerate(segs):
                rows.append({**cell, "seg": s, "n_cycles": n,
                             **{f"RMSD_{v}_Nkg": r[v][i] for v in DVS}})
            summ.append({**cell, "n_cycles": n,
                         **{f"median_RMSD_{v}_Nkg": float(np.median(r[v])) for v in DVS},
                         **{f"sigma_hat_pointwise_{a}_Nkg": sigma_hat_pointwise(arrs[a]) for a in AXES3}})
    cols = CELL_COLS + ["seg", "n_cycles"] + [f"RMSD_{v}_Nkg" for v in DVS]
    return (pd.DataFrame(rows, columns=cols), pd.DataFrame(summ),
            pd.DataFrame(skipped, columns=CELL_COLS + ["n_cycles"]))


def overall(rows: pd.DataFrame) -> pd.DataFrame:
    # ASSUMPTION (§5.2): pooled median over all left-out-cycle rows (not median of cell medians).
    out = []
    for v in DVS:
        c = f"RMSD_{v}_Nkg"
        x = rows[c].to_numpy(float)
        sm = rows.groupby("sub")[c].median()
        out.append({"DV": c, "median": np.median(x), "mean": x.mean(),
                    "p25": np.percentile(x, 25), "p75": np.percentile(x, 75), "n_rows": len(x),
                    "n_subjects": len(sm), "subject_median_min": sm.min(),
                    "subject_median_median": sm.median(), "subject_median_max": sm.max()})
    return pd.DataFrame(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--roster", default="n7", choices=sorted(si.ROSTERS))
    ap.add_argument("--root", type=Path, default=None, help="EHF root (default: Analysis/Asymmetric/EHF)")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    rows, summ, skipped = compute(a.root, a.roster)
    out = a.out or si.ehf_root(a.root).parent / "Statistics" / "margin"
    out.mkdir(parents=True, exist_ok=True)
    rows.to_csv(out / f"delta_rmsd_{a.roster}.csv", index=False)
    summ.to_csv(out / f"delta_summary_{a.roster}.csv", index=False)
    ov = overall(rows)
    ov.to_csv(out / f"delta_overall_{a.roster}.csv", index=False)
    print(f"[{a.roster}] rows={len(rows)} cells={len(summ)} skipped_cells(n<{MIN_CYCLES})={len(skipped)} -> {out}")
    if len(skipped):
        print(skipped.to_string(index=False))
    print(ov.to_string(index=False))


if __name__ == "__main__":
    main()
