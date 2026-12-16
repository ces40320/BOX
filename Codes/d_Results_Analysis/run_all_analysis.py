# -*- coding: utf-8 -*-
"""Run full Asymmetric analysis stack for one subject (default: 260526_PJH).

Full-cohort refresh (SUB1–8)::

    # per subject — domain CSV + Figures/{EHF,L5S1,Residual} + RiCTO xlsx
    python run_all_analysis.py --namecode <NC> --plot --skip-stats

    # after all subjects — Statistics + Figures/RiCTO Fig-* / Bland–Altman
    python ../e_statistics/run_statistics.py --suball --mode all

Use ``--skip-stats`` so the partial ``stats_lmm`` call here does not race the
full ``e_statistics`` pass. See STRUCTURE.md.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_CODES = _HERE.parent
_STATS = _CODES / "e_statistics"
for _p in (str(_CODES), str(_HERE), str(_STATS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis_utils import analysis_asymmetric_root, result_paths  # noqa: E402
from run_ehf_analysis import process_subject as run_ehf  # noqa: E402
from run_l5s1_analysis import process_subject as run_l5s1  # noqa: E402
from run_residual_analysis import process_subject as run_residual  # noqa: E402
from run_ricto_report_sheets import build_subject_report  # noqa: E402
from figure_outputs import (  # noqa: E402
    rebuild_all_suball_figures,
    rebuild_subject_figures_from_csv,
)


def _domain_metrics_exist(sub_label: str) -> bool:
    """True when EHF / L5S1 / Residual subject metrics CSVs are already on disk."""
    root = analysis_asymmetric_root()
    needed = (
        root / "EHF" / "MeasuredEHF" / "_metrics" / f"RMSE_all_apps_{sub_label}.csv",
        root / "L5S1" / "MeasuredEHF" / "_metrics" / f"RMSE_all_apps_{sub_label}.csv",
        root / "Residual" / "MeasuredEHF" / "_metrics" / f"Hicks_{sub_label}.csv",
    )
    return all(p.is_file() for p in needed)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--namecode", default="260526_PJH")
    ap.add_argument("--conditions", default=None)
    ap.add_argument("--plot", action="store_true", help="Also write mean±std PNGs")
    ap.add_argument("--no-plot", action="store_true")
    ap.add_argument("--skip-stats", action="store_true")
    ap.add_argument("--skip-ricto-report", action="store_true")
    ap.add_argument(
        "--skip-existing",
        action="store_true",
        help=(
            "Skip EHF/L5S1/Residual re-analysis when metrics CSVs already exist; "
            "still refresh RiCTO Summary and optional figures"
        ),
    )
    ap.add_argument(
        "--suball-only",
        action="store_true",
        help="Only rebuild SUBALL figures from existing CSVs (no subject re-analysis)",
    )
    ap.add_argument(
        "--figures-from-csv",
        action="store_true",
        help="Rebuild subject + SUBALL figures from existing CSVs (no re-analysis)",
    )
    args = ap.parse_args()
    conds = (
        [c.strip() for c in args.conditions.split(",") if c.strip()]
        if args.conditions
        else None
    )
    do_plot = bool(args.plot) and not bool(args.no_plot)

    if args.suball_only:
        print("=== SUBALL figures ===")
        for r in rebuild_all_suball_figures():
            print(r)
        return

    if args.figures_from_csv:
        sub = result_paths(args.namecode).sub_label
        print(f"=== Subject figures from CSV ({sub}) ===")
        print(rebuild_subject_figures_from_csv(sub))
        print("=== SUBALL figures ===")
        for r in rebuild_all_suball_figures():
            print(r)
        return

    rp = result_paths(args.namecode)
    skip_domains = bool(args.skip_existing) and _domain_metrics_exist(rp.sub_label)
    if args.skip_existing and not skip_domains:
        print(
            f"[skip-existing] metrics incomplete for {rp.sub_label} — "
            "running full domain analysis"
        )

    if skip_domains:
        print(f"=== Domains skipped (existing metrics for {rp.sub_label}) ===")
        if do_plot:
            print(f"=== Subject figures from CSV ({rp.sub_label}) ===")
            print(rebuild_subject_figures_from_csv(rp.sub_label))
            print("=== SUBALL figures (refresh) ===")
            for r in rebuild_all_suball_figures():
                print(r)
    else:
        print("=== EHF ===")
        print(run_ehf(args.namecode, conditions=conds, plot=do_plot))
        print("=== L5S1 ===")
        print(run_l5s1(args.namecode, conditions=conds, plot=do_plot))
        print("=== Residual ===")
        print(run_residual(args.namecode, conditions=conds, plot=do_plot))
        if do_plot:
            # Final SUBALL pass after all domains have fresh CSVs
            print("=== SUBALL figures (refresh) ===")
            for r in rebuild_all_suball_figures():
                print(r)
    if not args.skip_ricto_report:
        print("=== RiCTO report ===")
        try:
            print(build_subject_report(args.namecode))
        except Exception as e:
            print(f"[ricto report fail] {e}")
    if not args.skip_stats:
        print("=== Stats (e_statistics) ===")
        try:
            from stats_lmm import process_subject as run_stats

            print(run_stats(args.namecode))
        except Exception as e:
            print(f"[stats deferred/fail] {e}")


if __name__ == "__main__":
    main()
