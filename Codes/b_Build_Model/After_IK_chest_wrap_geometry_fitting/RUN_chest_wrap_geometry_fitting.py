"""Official ``chest_wrap_geometry_fitting`` CLI for one subject.

Fits subject-level ``Chest_l`` / ``Chest_r`` wrap ellipsoid parameters across
all valid IK trials (excluding ``error_log``) and writes
``Model_osim/SUB{n}_ChestFix.osim``.

Examples::

    # Full subject sample (recommended default: all conditions/segments, error_log excluded)
    python RUN_chest_wrap_geometry_fitting.py --namecode 260526_PJM

    # Optional subset / limit for debugging
    python RUN_chest_wrap_geometry_fitting.py --namecode 260526_PJM --limit 8 --tag _test
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _fitting_paths  # noqa: E402,F401

from chest_diag_lib import (  # noqa: E402
    add_case_source_args,
    collect_cases,
    resolve_baseline_paths,
    spread_cases,
)
from chest_ellipsoid_opt_lib import (  # noqa: E402
    fit_chest_wrap_for_subject,
    optimize_ellipsoid,
)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--namecode", required=True)
    p.add_argument("--apps", default="MeasuredEHF")
    p.add_argument("--condition", default=None)
    p.add_argument("--seg", default=None)
    add_case_source_args(p)
    p.add_argument("--limit", type=int, default=0,
                   help="Max IK trials in objective (0 = all subject IK trials, default)")
    p.add_argument("--maxiter", type=int, default=40)
    p.add_argument("--maxfev", type=int, default=30,
                   help="Nelder-Mead objective evaluations")
    p.add_argument("--no-refine", action="store_true",
                   help="Keep the best grid point; skip Nelder-Mead")
    p.add_argument("--tag", default="",
                   help="Suffix for output files (e.g. _test) so runs don't overwrite")
    p.add_argument("--workers", type=int, default=16,
                   help="Parallel worker processes (default 16; 1=sequential)")
    args = p.parse_args()

    # Standard full-subject official mode when no subset filters are passed.
    if (
        args.limit == 0
        and not args.condition
        and not args.seg
        and not args.from_wrap_fbp
        and not args.from_trouble
    ):
        payload = fit_chest_wrap_for_subject(
            args.namecode,
            workers=args.workers,
            maxiter=args.maxiter,
            maxfev=args.maxfev,
            refine=not args.no_refine,
            tag=args.tag,
        )
        print(f"[chest_wrap_geometry_fitting] wrote {payload['out_osim']}", flush=True)
        print(f"[chest_wrap_geometry_fitting] params -> {payload.get('best_params')}", flush=True)
        return 0

    apps = {a.strip() for a in args.apps.split(",") if a.strip()}
    segs = {s.strip() for s in (args.seg or "").split(",") if s.strip()} or None
    use_all_ik = args.all_ik or (not args.from_wrap_fbp and not args.from_trouble)
    cases = collect_cases(
        args.namecode,
        from_wrap_fbp=args.from_wrap_fbp,
        from_trouble=args.from_trouble,
        all_ik=use_all_ik,
        condition=args.condition,
        segments=segs,
        apps=apps,
    )
    if args.limit > 0:
        cases = spread_cases(cases, args.limit)
    if not cases:
        print("[chest_wrap_geometry_fitting] no IK cases")
        return 1

    ik_jobs = []
    baseline = None
    for c in cases:
        model, ik = resolve_baseline_paths(c)
        if not os.path.isfile(model) or not os.path.isfile(ik):
            print(f"[chest_wrap_geometry_fitting] skip missing {c}")
            continue
        if baseline is None:
            baseline = model
        ik_jobs.append({**c, "model_path": model, "ik_path": ik})
    if not ik_jobs or baseline is None:
        print("[chest_wrap_geometry_fitting] no usable IK/model")
        return 1

    print(f"[chest_wrap_geometry_fitting] baseline={baseline} n_jobs={len(ik_jobs)}", flush=True)
    payload = optimize_ellipsoid(
        namecode=args.namecode,
        baseline_model_path=baseline,
        ik_jobs=ik_jobs,
        maxiter=args.maxiter,
        maxfev=args.maxfev,
        refine=not args.no_refine,
        tag=args.tag,
        workers=args.workers,
    )
    print(f"[chest_wrap_geometry_fitting] wrote {payload['out_osim']}", flush=True)
    print(f"[chest_wrap_geometry_fitting] params -> {payload.get('best_params')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
