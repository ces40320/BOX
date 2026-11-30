"""Per-subject ORIG / v1 / v2 lifting-cycle plots (AB, BC, CA x JR & Muscle) for SUB1–SUB8.

Generates 6 figures per subject (48 total):
  - ``v1_vs_v2_{SUB}_{SEC}_jr.png``     : 3x4 grid (fx, fy, fz x 4 lifting conditions)
  - ``v1_vs_v2_{SUB}_{SEC}_muscle.png`` : 4x4 grid (LTpT_T3_l/r, LD_L5_l/r x 4 lifting conditions)

Color & line-style coding by model version:
  - ORIG : gray  (solid mean, bolder individual trial lines)
  - v1   : red   (solid mean, bolder individual trial lines)
  - v2   : blue  (dashed mean to stay visible where v1/v2 overlap, bolder individual trial lines)

Output directory per subject:
  ``Analysis/Asymmetric/_diagnosis/chest_wrap/{SUB}/compare/``
"""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
import glob
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _ts_paths  # noqa: E402,F401

from PATH_RULE import TROUBLESHOOT_SO_DIRNAME, ResultPaths  # noqa: E402
from optimization.ricto_io import read_opensim_storage  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))

SUBJECTS = [
    ("SUB1", "260306_KTY"),
    ("SUB2", "260512_KCH"),
    ("SUB3", "260519_SHY"),
    ("SUB4", "260519_KMJ"),
    ("SUB5", "260521_JSY"),
    ("SUB6", "260521_KJA"),
    ("SUB7", "260526_PJH"),
    ("SUB8", "260526_PJM"),
]

SECTIONS = ("AB", "BC", "CA")

COND_SLOTS = [
    ("7kg_10bpm", ("7kg_10bpm",)),
    ("7kg_16bpm", ("7kg_16bpm",)),
    ("15kg(10kg)_10bpm", ("15kg_10bpm", "10kg_10bpm")),
    ("15kg(10kg)_16bpm", ("15kg_16bpm", "10kg_16bpm")),
]

# Model-version visual styles: ORIG (gray), v1 (red), v2 (blue dashed)
VERSION_STYLES = {
    "ORIG": {
        "mean": "#374151",
        "trial": "#6b7280",
        "fill": "#9ca3af",
        "ls": "-",
        "z_trial": 1,
        "z_mean": 4,
    },
    "v1": {
        "mean": "#dc2626",
        "trial": "#ef4444",
        "fill": "#fca5a5",
        "ls": "-",
        "z_trial": 2,
        "z_mean": 5,
    },
    "v2": {
        "mean": "#2563eb",
        "trial": "#3b82f6",
        "fill": "#93c5fd",
        "ls": "--",
        "z_trial": 3,
        "z_mean": 6,
    },
}

JR_ROWS = [
    ("fx (N)", "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fx"),
    ("fy (N)", "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fy"),
    ("fz (N)", "L5_S1_IVDjnt_on_lumbar5_in_lumbar5_fz"),
]

MUSCLE_ROWS = [
    ("LTpT_T3_l (N)", "LTpT_T3_l"),
    ("LTpT_T3_r (N)", "LTpT_T3_r"),
    ("LD_L5_l (N)", "LD_L5_l"),
    ("LD_L5_r (N)", "LD_L5_r"),
]

GRID_PCT = np.linspace(0.0, 100.0, 101)


def _resample_sto_cols(path: str, cols: list[str]) -> dict[str, np.ndarray] | None:
    if not os.path.isfile(path):
        return None
    try:
        df, _ = read_opensim_storage(path)
    except Exception:
        return None
    tcol = "time" if "time" in df.columns else ("Time" if "Time" in df.columns else None)
    if tcol is None or len(df) < 3:
        return None
    t = df[tcol].to_numpy(dtype=float)
    out: dict[str, np.ndarray] = {}
    for c in cols:
        if c not in df.columns:
            return None
        y = df[c].to_numpy(dtype=float)
        ok = np.isfinite(t) & np.isfinite(y)
        if ok.sum() < 3:
            return None
        tk, yk = t[ok], y[ok]
        span = tk[-1] - tk[0]
        if span <= 0:
            return None
        pct = 100.0 * (tk - tk[0]) / span
        out[c] = np.interp(GRID_PCT, pct, yk)
    return out


def _pick_cond_dir(subj_dir: str, candidates: tuple[str, ...]) -> tuple[str | None, str | None]:
    for c in candidates:
        p = os.path.join(subj_dir, c)
        if os.path.isdir(p):
            return c, p
    return None, None


def _collect_all_versions(
    cond_dir: str,
    section: str,
    kind: str,  # "jr" or "so"
    cols: list[str],
) -> dict[str, list[dict[str, np.ndarray]]]:
    if kind == "jr":
        canon = os.path.join(cond_dir, section, "JR_MeasuredEHF")
        pat = "*_JointReaction_ReactionLoads.sto"
    else:
        canon = os.path.join(cond_dir, section, "SO_MeasuredEHF")
        pat = "*_StaticOptimization_force.sto"

    dirs = {
        "ORIG": canon,
        "v1": os.path.join(canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting"),
        "v2": os.path.join(canon, TROUBLESHOOT_SO_DIRNAME, "chest_wrap_geometry_fitting_v2"),
    }
    out: dict[str, list[dict[str, np.ndarray]]] = {}
    for ver, d in dirs.items():
        files = sorted(glob.glob(os.path.join(d, pat)))
        curves = [c for f in files if (c := _resample_sto_cols(f, cols)) is not None]
        if curves:
            out[ver] = curves
    return out


def _plot_grid(
    sub: str,
    subj_dir: str,
    section: str,
    kind: str,
    rows: list[tuple[str, str]],
    out_path: str,
) -> None:
    cols_only = [c for _, c in rows]
    nrows, ncols = len(rows), len(COND_SLOTS)
    fig, axes = plt.subplots(
        nrows, ncols,
        figsize=(16, 3.1 * nrows),
        sharex=True,
        squeeze=False,
    )

    for j, (default_title, candidates) in enumerate(COND_SLOTS):
        cond_name, cond_dir = _pick_cond_dir(subj_dir, candidates)
        col_title = cond_name if cond_name else default_title
        if cond_dir is None:
            for i in range(nrows):
                axes[i, j].text(0.5, 0.5, "N/A", ha="center", va="center", transform=axes[i, j].transAxes)
                if i == 0:
                    axes[i, j].set_title(col_title, fontsize=11, fontweight="bold")
            continue

        ver_curves = _collect_all_versions(cond_dir, section, kind, cols_only)

        for i, (ylabel, col_key) in enumerate(rows):
            ax = axes[i, j]
            ax.grid(True, alpha=0.25, lw=0.6)

            for ver in ("ORIG", "v1", "v2"):
                curves = ver_curves.get(ver)
                if not curves:
                    continue
                st = VERSION_STYLES[ver]
                n = len(curves)
                arr = np.vstack([c[col_key] for c in curves])
                # Bolder individual trial curves with version color
                for k in range(n):
                    ax.plot(
                        GRID_PCT, arr[k],
                        color=st["trial"], lw=0.95, alpha=0.40,
                        ls=st["ls"], zorder=st["z_trial"],
                    )
                m = np.mean(arr, axis=0)
                s = np.std(arr, axis=0, ddof=1) if n > 1 else np.zeros_like(m)
                ax.fill_between(
                    GRID_PCT, m - s, m + s,
                    color=st["fill"], alpha=0.16, zorder=st["z_trial"],
                )
                ax.plot(
                    GRID_PCT, m,
                    color=st["mean"], lw=2.3, ls=st["ls"],
                    label=f"{ver} (n={n})", zorder=st["z_mean"],
                )

            if i == 0:
                ax.set_title(col_title, fontsize=11, fontweight="bold")
                if ver_curves:
                    ax.legend(fontsize=8, loc="upper right", framealpha=0.88)
            if j == 0:
                ax.set_ylabel(ylabel, fontsize=10)
            if i == nrows - 1:
                ax.set_xlabel("Lifting Cycle (%)", fontsize=9)

    kind_title = (
        "L5/S1 Joint Reaction Forces (N)" if kind == "jr"
        else "LTpT_T3 & LD_L5 Muscle Forces (N)"
    )
    fig.suptitle(
        f"{sub} MeasuredEHF [{section}] — ORIG (gray) vs v1 (red) vs v2 (blue dashed) · {kind_title}",
        fontsize=13,
        fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def _run_one_subject(args: tuple[str, str]) -> str:
    sub, nc = args
    rp = ResultPaths(nc)
    subj_dir = os.path.dirname(rp.model_dir)
    out_dir = os.path.join(
        REPO_ROOT, "Analysis", "Asymmetric", "_diagnosis", "chest_wrap", sub, "compare",
    )
    for sec in SECTIONS:
        jr_out = os.path.join(out_dir, f"v1_vs_v2_{sub}_{sec}_jr.png")
        mus_out = os.path.join(out_dir, f"v1_vs_v2_{sub}_{sec}_muscle.png")
        _plot_grid(sub, subj_dir, sec, "jr", JR_ROWS, jr_out)
        _plot_grid(sub, subj_dir, sec, "so", MUSCLE_ROWS, mus_out)
    return f"[DONE] {sub}: 6 figures -> {out_dir}"


def main() -> int:
    with ProcessPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(_run_one_subject, item) for item in SUBJECTS]
        for fut in as_completed(futs):
            print(fut.result(), flush=True)
    print("[ALL DONE] total 48 figures generated.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
