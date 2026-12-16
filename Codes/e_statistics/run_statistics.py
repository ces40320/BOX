# -*- coding: utf-8 -*-
"""CLI for e_statistics + manuscript figures (RiCTO Results report)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_CODES = _HERE.parent
_RESULTS = _CODES / "d_Results_Analysis"
for _p in (str(_CODES), str(_RESULTS), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from stats_io import namecode_for_sub_label, suball_namecodes  # noqa: E402


def _run_subject(namecode: str, mode: str) -> dict:
    out: dict = {"namecode": namecode}
    if mode in ("fixed", "all", "report"):
        from stats_lmm import process_subject as lmm_subj

        out["lmm_fixed"] = lmm_subj(namecode)
    if mode in ("timing", "all", "report"):
        from stats_timing_error import process_subject as timing_subj

        out["timing"] = timing_subj(namecode)
    if mode in ("bland", "all", "report"):
        from stats_bland_altman import process_subject as bland_subj

        out["bland"] = bland_subj(namecode)
    if mode in ("anova", "all", "report"):
        from stats_rm_anova import process_subject as anova_subj

        out["anova"] = anova_subj(namecode)
    if mode in ("figures", "all", "report"):
        from manuscript_figures import process_subject as fig_subj

        out["figures"] = fig_subj(namecode)
    if mode in ("report", "all"):
        from render_stats_report import render_subject_report

        out["report_md"] = str(render_subject_report(namecode))
    return out


def _run_q12(mode: str, roster: str) -> None:
    """LMM_Q2_PLAN pipeline: inputs -> (Q1 rmANOVA | Q2 LMM/TOST/bias/sensitivity) -> report md."""
    import subprocess

    def py(script: str, *extra: str) -> None:
        subprocess.run([sys.executable, str(_HERE / script), "--roster", roster, *extra], check=True)

    py("build_q2_long.py")
    if mode == "q1":
        py("stats_q1_rmanova.py")
    else:
        py("compute_delta_rmsd.py")
        py("run_q2_models.py")
    py("render_q12_reports.py", "--which", mode)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--namecode", default=None)
    ap.add_argument("--sub", default=None, help="e.g. SUB7")
    ap.add_argument(
        "--mode",
        choices=(
            "fixed",
            "lmm",
            "timing",
            "bland",
            "anova",
            "figures",
            "report",
            "all",
            "q1",
            "q2",
        ),
        default="all",
    )
    ap.add_argument(
        "--suball",
        action="store_true",
        help="Run for SUBALL roster (and fit LMM when mode is lmm/all)",
    )
    ap.add_argument(
        "--subjects",
        default=None,
        help="Comma-separated namecodes (overrides --suball list)",
    )
    ap.add_argument("--roster", default="n7", help="Q1/Q2 roster (LMM_Q2_PLAN D5)")
    args = ap.parse_args()

    if args.mode in ("q1", "q2"):
        _run_q12(args.mode, args.roster)
        return

    namecodes: list[str] = []
    if args.subjects:
        namecodes = [s.strip() for s in args.subjects.split(",") if s.strip()]
    elif args.suball:
        namecodes = [r["namecode"] for r in suball_namecodes()]
        if not namecodes:
            namecodes = ["260519_SHY", "260521_KJA", "260526_PJH"]
    elif args.sub:
        nc = namecode_for_sub_label(args.sub)
        if not nc:
            raise SystemExit(f"unknown sub {args.sub}")
        namecodes = [nc]
    else:
        namecodes = [args.namecode or "260526_PJH"]

    run_lmm = args.mode in ("lmm", "all") and (
        args.suball or args.mode == "lmm"
    )
    if run_lmm:
        from render_stats_report import render_suball_report
        from stats_lmm import process_suball_lmm

        print("[LMM SUBALL]", process_suball_lmm())
        print("[report]", render_suball_report())
        if args.mode == "lmm":
            return

    if args.suball and args.mode in ("figures", "all", "report"):
        from manuscript_figures import (
            process_suball_ehf_figures,
            process_suball_l5s1_figures,
            process_suball_timing_figure,
        )

        print("[EHF SUBALL Fig-EHF]", process_suball_ehf_figures())
        print("[L5S1 SUBALL Fig-L5S1]", process_suball_l5s1_figures())
        print("[RiCTO SUBALL Fig-RiCTO-2]", process_suball_timing_figure())

    for nc in namecodes:
        print(f"=== {nc} mode={args.mode} ===")
        print(_run_subject(nc, args.mode))


if __name__ == "__main__":
    main()
