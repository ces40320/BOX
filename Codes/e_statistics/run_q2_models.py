# -*- coding: utf-8 -*-
"""W2-B / W2-C1 driver: fit Q2 main LMM + TOST per DV and the Q2-bias model via R/lmm_q2.R.

Delta values are locked in implementation/LMM_Q2_PLAN.md §5.4 (W2-delta) — do not edit.
Outputs: Analysis/Asymmetric/Statistics/models/q2_{roster}/ and q2bias_{roster}/.
"""
from __future__ import annotations

import argparse
import time

from r_env import run_r
from stats_io import stats_long_dir, stats_models_dir

# LMM_Q2_PLAN §5.4 (locked 2026-12-16, n7 LOO RMSD median, N/kg)
DELTA_LOCKED = {
    "RMSE_Resultant_vector_Nkg": 0.6758952510626159,
    "RMSE_Vertical_Nkg": 0.37603494942335997,
    "RMSE_Horizontal_vector_Nkg": 0.5428250376803994,
}
MAIN_DV = "RMSE_Resultant_vector_Nkg"
SHORT = {"RMSE_Resultant_vector_Nkg": "resvec", "RMSE_Vertical_Nkg": "vert",
         "RMSE_Horizontal_vector_Nkg": "horvec"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default="n7")
    ap.add_argument("--no-kr", action="store_true", help="skip Kenward-Roger check on the main DV")
    ap.add_argument("--only", choices=["main", "bias", "sens"], default=None)
    ap.add_argument("--phase", default=None, choices=["onset", "offset"],
                    help="exploratory phase input (build_q2_phase.py); locked full-window Δ, no sens")
    a = ap.parse_args()
    tag = f"{a.phase}_{a.roster}" if a.phase else a.roster
    long_csv = stats_long_dir() / f"q2_long_{tag}.csv"
    if a.phase and a.only == "sens":
        raise SystemExit("--phase does not support sensitivity models")
    if a.only in (None, "main"):
        out = stats_models_dir() / f"q2_{tag}"
        for dv, delta in DELTA_LOCKED.items():
            args = ["--input", str(long_csv), "--dv", dv, "--out-dir", str(out),
                    "--delta", repr(delta), "--prefix", f"q2_{SHORT[dv]}"]
            if dv == MAIN_DV and not a.no_kr:
                args.append("--kr")
            t = time.time()
            run_r("R/lmm_q2.R", args)
            print(f"[q2] {dv}: {time.time() - t:.0f}s -> {out}")
    if a.only in (None, "bias"):
        out = stats_models_dir() / f"q2bias_{tag}"
        run_r("R/lmm_q2.R", ["--input", str(long_csv), "--dv", "bias_diff_LR_Vertical_Nkg",
                             "--out-dir", str(out), "--prefix", "q2bias", "--model", "bias"])
        print(f"[q2bias] -> {out}")
    if a.only in (None, "sens") and not a.phase:
        run_sensitivity(a.roster)



def run_sensitivity(roster: str = "n7") -> None:
    """W2-C2: sensitivity B + log model, reusing each main model's final random structure."""
    long_csv = stats_long_dir() / f"q2_long_{roster}.csv"
    main_dir = stats_models_dir() / f"q2_{roster}"
    out = stats_models_dir() / f"q2sens_{roster}"
    for dv, delta in DELTA_LOCKED.items():
        run_r("R/sens_q2.R", ["--input", str(long_csv), "--dv", dv, "--main-dir", str(main_dir),
                              "--main-prefix", f"q2_{SHORT[dv]}", "--delta", repr(delta),
                              "--out-dir", str(out), "--prefix", f"q2sens_{SHORT[dv]}"])
        print(f"[q2sens] {dv} -> {out}")


if __name__ == "__main__":
    main()
