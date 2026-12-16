# -*- coding: utf-8 -*-
"""Manuscript / report figures for RiCTO Results (dpi=300, APP_PLOT_STYLE)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent
_CODES = _HERE.parent
_RUN = _CODES / "c_Run_Tools"
_ESTATS = _CODES / "e_statistics"
for _p in (str(_CODES), str(_RUN), str(_HERE), str(_ESTATS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis_utils import (  # noqa: E402
    APP_PLOT_STYLE,
    EHF_APPS,
    EHF_AXES,
    L5S1_FORCE_AXES,
    L5S1_MOMENT_AXES,
    P_COLS,
    SECTIONS,
    analysis_asymmetric_root,
    apply_time_pct_xticks,
    figures_dir,
    result_paths,
    rows_to_matrix,
)
from stats_io import ricto_figures_dir, ricto_summary_xlsx, stats_long_dir  # noqa: E402

# Document alias → domain EHF pooled AB left-hand panel under Figures/EHF/{SUB}/
FIG_EHF_STEM = {
    "Fig-EHF-1": "Resultant_L_AB",
    "Fig-EHF-2": "AP_L_AB",
    "Fig-EHF-3": "ML_L_AB",
    "Fig-EHF-4": "Vertical_L_AB",
}

# Legacy alias used in older call sites / docs
manuscript_figures_dir = ricto_figures_dir

MANUSCRIPT_DPI = 300


def _setup_ax(ax) -> None:
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.tick_params(direction="in")


def _save(fig, out_path: Path, dpi: int = MANUSCRIPT_DPI) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=dpi)
    return out_path


def _parse_ricto_timeseries_name(path: Path) -> Optional[Tuple[str, str, str]]:
    """``SUB7_15kg_10bpm_10AB_RiCTO_timeseries.csv`` → (cond, trial, section)."""
    import re

    stem = path.stem.replace("_RiCTO_timeseries", "")
    m = re.match(
        r"^SUB\d+_(.+?_\d+bpm)_(\d+)(AB|BC|CA)$",
        stem,
        flags=re.IGNORECASE,
    )
    if not m:
        return None
    return str(m.group(1)), str(m.group(2)), str(m.group(3)).upper()


def _index_ricto_timeseries(
    sub_label: str,
) -> Dict[Tuple[str, str], Dict[str, Path]]:
    """Map (cond, trial) → {AB|BC|CA: csv path}."""
    ts_root = analysis_asymmetric_root() / "RiCTO" / "TimeSeries" / sub_label
    out: Dict[Tuple[str, str], Dict[str, Path]] = {}
    if not ts_root.is_dir():
        return out
    files = sorted(ts_root.glob("*/*_RiCTO_timeseries.csv"))
    if not files:
        files = sorted(ts_root.rglob("*_RiCTO_timeseries.csv"))
    for f in files:
        parsed = _parse_ricto_timeseries_name(f)
        if parsed is None:
            continue
        cond, trial, section = parsed
        out.setdefault((cond, trial), {})[section] = f
    return out


def _extload_mot_candidates(
    namecode: str, cond: str, seg_id: str, app: str
) -> List[Path]:
    """ExtLoad .mot paths; Asymmetric first (matches Analysis/Asymmetric RiCTO).

    SUB1 is tagged Symmetric in SUB_Info but Asymmetric ExtLoad/RiCTO TS are the
    ones used by this pipeline — prefer Asymmetric, then subject protocol.
    """
    import PATH_RULE as _path

    rp = _path.ResultPaths(namecode)
    section = "".join(ch for ch in str(seg_id) if ch.isalpha()).upper() or "AB"
    fname = rp.extload_name(cond, seg_id, app)
    protocols: List[str] = []
    for proto in ("Asymmetric", str(rp.protocol)):
        if proto and proto not in protocols:
            protocols.append(proto)
    return [
        Path(_path.OPENSIM_DIR) / proto / rp.sub_label / cond / section / "ExtLoad" / fname
        for proto in protocols
    ]


def _load_extload_vy(
    namecode: str, cond: str, seg_id: str
) -> Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray]]]:
    """app → {L|R: (time, vy)} from ExtLoad .mot."""
    from optimization.ricto_io import read_opensim_storage

    result: Dict[str, Dict[str, Tuple[np.ndarray, np.ndarray]]] = {}
    for app in EHF_APPS:
        mot = next((p for p in _extload_mot_candidates(namecode, cond, seg_id, app) if p.is_file()), None)
        if mot is None:
            continue
        try:
            mdf, _ = read_opensim_storage(mot)
        except Exception:
            continue
        if "time" not in mdf.columns:
            continue
        hands: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
        for hand_col, lab in (
            ("hand_force3_vy", "L"),
            ("hand_force4_vy", "R"),
        ):
            if hand_col not in mdf.columns:
                continue
            hands[lab] = (
                mdf["time"].to_numpy(dtype=float),
                mdf[hand_col].to_numpy(dtype=float),
            )
        if hands:
            result[app] = hands
    return result


def plot_ricto1_trial_3x3(
    namecode: str,
    *,
    cond: str,
    trial: str,
    section_files: Dict[str, Path],
    dpi: int = MANUSCRIPT_DPI,
    out_path: Optional[Path] = None,
) -> Optional[Path]:
    """Fig-RiCTO-1 one trial: rows residual / load transfer / EHF Vertical; cols AB·BC·CA."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rp = result_paths(namecode)
    sections = [s for s in SECTIONS if s in section_files]
    if not sections:
        return None

    # Preload per-section series
    pack: Dict[str, dict] = {}
    for sec in SECTIONS:
        path = section_files.get(sec)
        if path is None or not path.is_file():
            pack[sec] = {}
            continue
        df = pd.read_csv(path)
        t = df["time"].to_numpy(dtype=float)
        pack[sec] = {
            "t": t,
            "residual": df["residual"].to_numpy(dtype=float),
            "w_smooth": (
                df["w_smooth"].to_numpy(dtype=float)
                if "w_smooth" in df.columns
                else np.zeros_like(t)
            ),
            "w_rect": (
                df["w_rect"].to_numpy(dtype=float)
                if "w_rect" in df.columns
                else np.zeros_like(t)
            ),
            "ehf": _load_extload_vy(namecode, cond, f"{trial}{sec}"),
        }

    fig, axes = plt.subplots(
        3,
        3,
        figsize=(16, 9),
        sharex="col",
        sharey="row",
        dpi=dpi,
    )
    fig.suptitle(
        f"Fig-RiCTO-1  {rp.sub_label}  {cond}  trial {trial}",
        fontname="Arial",
        fontsize=14,
        y=0.995,
    )

    legend_ehf_done = False
    legend_xfer_done = False
    for j, sec in enumerate(SECTIONS):
        ax0, ax1, ax2 = axes[0, j], axes[1, j], axes[2, j]
        data = pack.get(sec) or {}
        ax0.set_title(sec, fontname="Arial", fontsize=13)
        if not data:
            for ax in (ax0, ax1, ax2):
                ax.text(0.5, 0.5, "missing", ha="center", va="center", transform=ax.transAxes)
                _setup_ax(ax)
            continue

        t = data["t"]
        ax0.plot(t, data["residual"], color="0.2", lw=1.8)
        _setup_ax(ax0)

        ax1.plot(
            t,
            100.0 * data["w_rect"],
            color="darkorange",
            lw=1.8,
            label="preRiCTO (rect)" if not legend_xfer_done else None,
        )
        ax1.plot(
            t,
            100.0 * data["w_smooth"],
            color="blue",
            lw=1.8,
            label="postRiCTO (smooth)" if not legend_xfer_done else None,
        )
        ax1.set_ylim(-5, 105)
        if not legend_xfer_done:
            ax1.legend(frameon=False, prop={"family": "Arial", "size": 8}, loc="best")
            legend_xfer_done = True
        _setup_ax(ax1)

        ehf = data.get("ehf") or {}
        plotted = False
        for app in EHF_APPS:
            hands = ehf.get(app)
            if not hands:
                continue
            sty = APP_PLOT_STYLE.get(app, {"color": "gray", "linestyle": "-", "label": app})
            for lab, (th, yh) in hands.items():
                show_lab = (not legend_ehf_done) and True
                ax2.plot(
                    th,
                    yh,
                    color=sty["color"],
                    linestyle=sty["linestyle"],
                    lw=1.5 if lab == "L" else 1.0,
                    alpha=0.9 if lab == "L" else 0.55,
                    label=(f"{sty['label']} {lab}" if show_lab else None),
                )
                plotted = True
        if plotted and not legend_ehf_done:
            ax2.legend(frameon=False, prop={"family": "Arial", "size": 7}, ncol=2, loc="best")
            legend_ehf_done = True
        if not plotted:
            ax2.text(
                0.5,
                0.5,
                "ExtLoad n/a",
                ha="center",
                va="center",
                transform=ax2.transAxes,
            )
        _setup_ax(ax2)
        ax2.set_xlabel("Time (s)", fontname="Arial", fontsize=12)

    axes[0, 0].set_ylabel("Pelvis residual (N)", fontname="Arial", fontsize=12)
    axes[1, 0].set_ylabel("Load transfer (%)", fontname="Arial", fontsize=12)
    axes[2, 0].set_ylabel("EHF Vertical (N)", fontname="Arial", fontsize=12)

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    if out_path is None:
        out_path = (
            manuscript_figures_dir()
            / rp.sub_label
            / cond
            / f"Fig-RiCTO-1_{trial}.png"
        )
    _save(fig, out_path, dpi=dpi)
    plt.close(fig)
    return Path(out_path)


def _error_log_blocks_trial(error_log: Sequence[str], trial: str) -> bool:
    """True if error_log marks this trial unusable for a full AB/BC/CA panel."""
    errs = {str(e).strip() for e in error_log if str(e).strip()}
    if not errs:
        return False
    # Cycle-index style (UpDown): ['4', '10']
    if trial in errs:
        return True
    # Segment style (ABC): ['3AB', '9CA'] — any of trial's three sections
    for sec in SECTIONS:
        if f"{trial}{sec}" in errs:
            return True
    return False


def _condition_error_logs(namecode: str, cond_disk: str) -> List[str]:
    """Union error_log entries for disk ``kg_bpm`` (handles ``*_trial#`` keys)."""
    import PATH_RULE as _path

    rp = _path.ResultPaths(namecode)
    out: List[str] = []
    for key, meta in (rp.conditions or {}).items():
        if key == cond_disk or str(key).startswith(f"{cond_disk}_"):
            out.extend(str(e) for e in (meta.get("error_log") or []))
    return out


def pick_ricto1_trial_for_cond(
    namecode: str,
    cond: str,
    *,
    index: Optional[Dict[Tuple[str, str], Dict[str, Path]]] = None,
) -> Optional[str]:
    """Lowest trial with AB+BC+CA on disk and not blocked by error_log (1→2→3…)."""
    rp = result_paths(namecode)
    index = index if index is not None else _index_ricto_timeseries(rp.sub_label)
    err = _condition_error_logs(namecode, cond)
    trials = sorted(
        {t for (c, t) in index if c == cond},
        key=lambda x: int(x) if str(x).isdigit() else str(x),
    )
    for trial in trials:
        if _error_log_blocks_trial(err, str(trial)):
            continue
        sec_map = index.get((cond, trial), {})
        if all(s in sec_map for s in SECTIONS):
            return str(trial)
    # Fallback: figure already on disk even if a section CSV is missing
    for trial in trials:
        if _error_log_blocks_trial(err, str(trial)):
            continue
        fig = manuscript_figures_dir() / rp.sub_label / cond / f"Fig-RiCTO-1_{trial}.png"
        if fig.is_file():
            return str(trial)
    return None


def process_ricto1_all_trials(
    namecode: str, *, dpi: int = MANUSCRIPT_DPI
) -> dict:
    """Write every (cond, trial) Fig-RiCTO-1 3×3 under ``Figures/RiCTO/{SUB}/{cond}/``."""
    rp = result_paths(namecode)
    index = _index_ricto_timeseries(rp.sub_label)
    written: List[str] = []

    def _sort_key(item):
        (cond, trial), _ = item
        try:
            t_ord = int(trial)
        except Exception:
            t_ord = trial
        return (cond, t_ord)

    for (cond, trial), sec_map in sorted(index.items(), key=_sort_key):
        out = plot_ricto1_trial_3x3(
            namecode,
            cond=cond,
            trial=trial,
            section_files=sec_map,
            dpi=dpi,
        )
        if out is not None:
            written.append(str(out))

    # Drop legacy single-file alias (duplicates a cond/trial PNG)
    alias = manuscript_figures_dir() / rp.sub_label / "Fig-RiCTO-1.png"
    if alias.is_file():
        alias.unlink()

    reps: Dict[str, str] = {}
    for cond in sorted({c for (c, _) in index}):
        trial = pick_ricto1_trial_for_cond(namecode, cond, index=index)
        if trial is None:
            continue
        p = manuscript_figures_dir() / rp.sub_label / cond / f"Fig-RiCTO-1_{trial}.png"
        if p.is_file():
            reps[cond] = str(p)

    return {
        "sub": rp.sub_label,
        "n": len(written),
        "paths": written,
        "by_cond": reps,
    }


def plot_ricto_optimization_triplet(
    namecode: str,
    *,
    condition: Optional[str] = None,
    seg: Optional[str] = None,
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """Fig-RiCTO-1: 3×3 AB|BC|CA (residual / load transfer / EHF Vertical).

    If ``condition``+``seg`` given, plot that trial only; else full survey via
    ``process_ricto1_all_trials`` and return the first per-cond representative.
    """
    rp = result_paths(namecode)
    if condition and seg:
        import re

        m = re.match(r"^(\d+)(AB|BC|CA)$", str(seg), flags=re.IGNORECASE)
        trial = m.group(1) if m else str(seg)
        index = _index_ricto_timeseries(rp.sub_label)
        sec_map = index.get((str(condition), str(trial)))
        if not sec_map:
            # allow filtering single section file into a sparse map
            ts_root = analysis_asymmetric_root() / "RiCTO" / "TimeSeries" / rp.sub_label
            hits = list(ts_root.glob(f"{condition}/*_{seg}_RiCTO_timeseries.csv"))
            if not hits:
                return None
            parsed = _parse_ricto_timeseries_name(hits[0])
            if parsed is None:
                return None
            cond, trial, _ = parsed
            sec_map = index.get((cond, trial), {})
            condition, trial = cond, trial
        return plot_ricto1_trial_3x3(
            namecode,
            cond=str(condition),
            trial=str(trial),
            section_files=sec_map,
            dpi=dpi,
        )

    result = process_ricto1_all_trials(namecode, dpi=dpi)
    by_cond = result.get("by_cond") or {}
    if not by_cond:
        return None
    # Prefer 10bpm then any
    for key in sorted(by_cond, key=lambda c: (0 if "10bpm" in c else 1, c)):
        return Path(by_cond[key])
    return None


# Fig-RiCTO-2 style (manuscript)
_TIMING_METHOD_COLOR = {"RiCTO": "#6666FF", "BoxMarker": "#FF6666"}
_TIMING_METHOD_LABEL = {"RiCTO": "RiCTO", "BoxMarker": "Box Trajectory"}
_TIMING_AXIS_FONTSIZE = 28  # 2× prior 14 pt labels/ticks


def _ensure_timing_abserr_csv(namecode: str) -> Path:
    rp = result_paths(namecode)
    path = stats_long_dir() / f"timing_abserr_{rp.sub_label}.csv"
    if not path.is_file():
        from stats_timing_error import process_subject as _te

        _te(namecode)
    return path


# Detailed on-disk names (legacy ``Fig-RiCTO-2.png`` is removed on write)
FIG_RICTO2_POOLED = "Fig-RiCTO-2_timing_abserr_pooled.png"
FIG_RICTO2_BY_SECTION = "Fig-RiCTO-2_timing_abserr_AB_BC_CA.png"


def _paint_timing_abserr_on_ax(
    ax,
    df: pd.DataFrame,
    *,
    show_ylabel: bool = True,
    show_legend: bool = True,
    panel_title: Optional[str] = None,
    axis_fontsize: int = _TIMING_AXIS_FONTSIZE,
    ylim_top: Optional[float] = None,
) -> float:
    """Draw Grip/Deposit abs-err bars on ``ax``. Returns data ymax (mean+SD)."""
    import matplotlib.pyplot as plt

    methods = [m for m in ("BoxMarker", "RiCTO") if m in set(df["method"])]
    if not methods or df.empty or "abs_err_s" not in df.columns:
        ax.text(0.5, 0.5, "no data", ha="center", va="center", transform=ax.transAxes)
        return 0.0

    events = ["Grip", "Deposit"]
    x = np.arange(len(events))
    width = 0.35
    ymax = 0.0
    bar_x: list[float] = []
    bar_means: list[float] = []
    bar_stds: list[float] = []
    for i, method in enumerate(methods):
        means, stds = [], []
        for ev in events:
            sub = df[(df["method"] == method) & (df["event"] == ev)]["abs_err_s"]
            means.append(float(sub.mean()) if len(sub) else float("nan"))
            stds.append(float(sub.std(ddof=1)) if len(sub) > 1 else 0.0)
        means_a = np.asarray(means, dtype=float)
        stds_a = np.asarray(stds, dtype=float)
        xpos = x + (i - 0.5) * width
        ax.bar(
            xpos,
            means_a,
            width,
            color=_TIMING_METHOD_COLOR.get(method, "gray"),
            label=_TIMING_METHOD_LABEL.get(method, method) if show_legend else None,
            zorder=2,
        )
        for xi, m, s in zip(xpos, means_a, stds_a):
            if not (np.isfinite(m) and np.isfinite(s) and s > 0):
                continue
            bar_x.append(float(xi))
            bar_means.append(float(m))
            bar_stds.append(float(s))
        finite = np.isfinite(means_a) & np.isfinite(stds_a)
        if finite.any():
            ymax = max(ymax, float(np.nanmax(means_a[finite] + stds_a[finite])))

    cap_half = 0.06
    for xi, m, s in zip(bar_x, bar_means, bar_stds):
        ax.vlines(xi, m, m + s, colors="k", linewidth=1.2, zorder=3)
        ax.hlines(m + s, xi - cap_half, xi + cap_half, colors="k", linewidth=1.2, zorder=3)

    ax.set_xticks(x)
    ax.set_xticklabels(events, fontname="Arial", fontsize=axis_fontsize)
    if show_ylabel:
        ax.set_ylabel(
            "Absolute Timing Error (s)",
            fontname="Arial",
            fontsize=axis_fontsize,
        )
    if panel_title:
        ax.set_title(panel_title, fontname="Arial", fontsize=14)
    if show_legend:
        ax.legend(frameon=False, prop={"family": "Arial", "size": 11})
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    top = ylim_top if ylim_top is not None else (ymax * 1.08 if ymax > 0 else 1.0)
    ax.set_ylim(0.0, top)
    ax.yaxis.set_major_locator(plt.MultipleLocator(0.2))
    ax.tick_params(
        axis="both",
        which="major",
        direction="out",
        length=6,
        width=1.0,
        labelsize=axis_fontsize,
        bottom=True,
        top=False,
        left=True,
        right=False,
    )
    for lab in list(ax.get_yticklabels()) + list(ax.get_xticklabels()):
        lab.set_fontname("Arial")
    return ymax


def _draw_timing_abserr_bars(
    df: pd.DataFrame,
    *,
    title: str,
    out_path: Path,
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """Pooled Fig-RiCTO-2 (all sections)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if df.empty or "abs_err_s" not in df.columns:
        return None
    if not any(m in set(df["method"]) for m in ("BoxMarker", "RiCTO")):
        return None

    fig, ax = plt.subplots(figsize=(8, 6), dpi=dpi)
    ymax = _paint_timing_abserr_on_ax(ax, df, show_ylabel=True, show_legend=True)
    ax.set_title(title, fontname="Arial", fontsize=14)
    top = ymax * 1.08 if ymax > 0 else 1.0
    ax.set_ylim(0.0, top)
    fig.tight_layout()
    _save(fig, out_path, dpi=dpi)
    plt.close(fig)
    return out_path


def _draw_timing_abserr_by_section(
    df: pd.DataFrame,
    *,
    title: str,
    out_path: Path,
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """Fig-RiCTO-2 1×3: AB | BC | CA (shared y)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    if df.empty or "abs_err_s" not in df.columns or "section" not in df.columns:
        return None

    # Shared ylim across sections
    ymax = 0.0
    for sec in SECTIONS:
        part = df[df["section"].astype(str) == str(sec)]
        for method in ("BoxMarker", "RiCTO"):
            for ev in ("Grip", "Deposit"):
                s = part[(part["method"] == method) & (part["event"] == ev)]["abs_err_s"]
                if len(s) == 0:
                    continue
                m = float(s.mean())
                sd = float(s.std(ddof=1)) if len(s) > 1 else 0.0
                if np.isfinite(m) and np.isfinite(sd):
                    ymax = max(ymax, m + (sd if sd > 0 else 0.0))
    top = ymax * 1.08 if ymax > 0 else 1.0
    fs = 20  # slightly smaller than single-panel 28 pt for 1×3 density

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.5), dpi=dpi, sharey=True)
    fig.suptitle(title, fontname="Arial", fontsize=14, y=0.98)
    for j, sec in enumerate(SECTIONS):
        part = df[df["section"].astype(str) == str(sec)]
        _paint_timing_abserr_on_ax(
            axes[j],
            part,
            show_ylabel=(j == 0),
            show_legend=(j == 0),
            panel_title=sec,
            axis_fontsize=fs,
            ylim_top=top,
        )
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    _save(fig, out_path, dpi=dpi)
    plt.close(fig)
    return out_path


def _purge_legacy_fig_ricto2(sub_dir: Path) -> None:
    legacy = sub_dir / "Fig-RiCTO-2.png"
    if legacy.is_file():
        legacy.unlink()


def plot_timing_abserr_bars(namecode: str, *, dpi: int = MANUSCRIPT_DPI) -> dict:
    """Fig-RiCTO-2 pooled + AB|BC|CA 1×3 under ``Figures/RiCTO/{SUB}/``."""
    rp = result_paths(namecode)
    path = _ensure_timing_abserr_csv(namecode)
    df = pd.read_csv(path)
    out_dir = manuscript_figures_dir() / rp.sub_label
    _purge_legacy_fig_ricto2(out_dir)
    outs: dict = {}
    pooled = _draw_timing_abserr_bars(
        df,
        title=f"Fig-RiCTO-2  {rp.sub_label} timing abserr (pooled) vs GT 5 N",
        out_path=out_dir / FIG_RICTO2_POOLED,
        dpi=dpi,
    )
    by_sec = _draw_timing_abserr_by_section(
        df,
        title=f"Fig-RiCTO-2  {rp.sub_label} timing abserr by section vs GT 5 N",
        out_path=out_dir / FIG_RICTO2_BY_SECTION,
        dpi=dpi,
    )
    if pooled is not None:
        outs["pooled"] = str(pooled)
    if by_sec is not None:
        outs["by_section"] = str(by_sec)
    return outs


def _load_timing_abserr_suball(
    roster: Optional[Sequence[dict]] = None,
) -> Tuple[pd.DataFrame, list[str]]:
    """Stack timing abs-error long tables for SUBALL-eligible subjects.

    Aggregation unit matches per-subject Fig-RiCTO-2: all segment rows pooled,
    then mean±SD. Returns (stacked_df, used_sub_labels).
    """
    from stats_io import suball_namecodes

    rows = list(roster) if roster is not None else suball_namecodes()
    frames: list[pd.DataFrame] = []
    used: list[str] = []
    for e in rows:
        nc = e.get("namecode")
        sub = e.get("sub_label") or (f"SUB{e.get('SUB')}" if e.get("SUB") is not None else None)
        if not nc:
            continue
        path = _ensure_timing_abserr_csv(str(nc))
        if not path.is_file():
            continue
        part = pd.read_csv(path)
        if part.empty:
            continue
        if sub:
            part = part.copy()
            part["sub_label"] = str(sub)
            used.append(str(sub))
        frames.append(part)
    if not frames:
        return pd.DataFrame(), []
    return pd.concat(frames, ignore_index=True), used


def process_suball_timing_figure(*, dpi: int = MANUSCRIPT_DPI) -> dict:
    """Write SUBALL Fig-RiCTO-2 pooled + by-section under ``Figures/RiCTO/SUBALL/``."""
    write_manuscript_readme()
    df, used = _load_timing_abserr_suball()
    outs: dict = {"subjects": used, "pooled": "", "by_section": ""}
    if df.empty:
        return outs
    stack_path = stats_long_dir() / "timing_abserr_SUBALL.csv"
    df.to_csv(stack_path, index=False)
    out_dir = manuscript_figures_dir() / "SUBALL"
    _purge_legacy_fig_ricto2(out_dir)
    n = len(used)
    pooled = _draw_timing_abserr_bars(
        df,
        title=f"Fig-RiCTO-2  SUBALL timing abserr (pooled) vs GT 5 N (n={n})",
        out_path=out_dir / FIG_RICTO2_POOLED,
        dpi=dpi,
    )
    by_sec = _draw_timing_abserr_by_section(
        df,
        title=f"Fig-RiCTO-2  SUBALL timing abserr by section vs GT 5 N (n={n})",
        out_path=out_dir / FIG_RICTO2_BY_SECTION,
        dpi=dpi,
    )
    outs["pooled"] = str(pooled) if pooled is not None else ""
    outs["by_section"] = str(by_sec) if by_sec is not None else ""
    # legacy key for callers
    outs["Fig-RiCTO-2"] = outs["pooled"]
    return outs


def plot_timing_abserr_bars_suball(*, dpi: int = MANUSCRIPT_DPI) -> Optional[Path]:
    """Fig-RiCTO-2 SUBALL pooled path."""
    out = process_suball_timing_figure(dpi=dpi).get("pooled") or ""
    return Path(out) if out else None


def _load_ehf_matrices(
    sub_label: str, axis: str, hand: str = "L", section: str = "AB"
) -> Dict[str, np.ndarray]:
    out: Dict[str, np.ndarray] = {}
    for app in EHF_APPS:
        path = (
            analysis_asymmetric_root()
            / "EHF"
            / app
            / axis
            / f"{sub_label}_{hand}_{section}.csv"
        )
        if not path.is_file():
            continue
        df = pd.read_csv(path)
        rows = df.to_dict("records")
        out[app] = rows_to_matrix(rows)
    return out


def _rmse_quartile_means(sub_label: str, axis: str, hand: str = "L") -> pd.DataFrame:
    path = (
        analysis_asymmetric_root()
        / "EHF"
        / "MeasuredEHF"
        / "_metrics"
        / f"RMSE_all_apps_{sub_label}.csv"
    )
    if not path.is_file():
        return pd.DataFrame()
    df = pd.read_csv(path)
    df = df[(df["axis"] == axis) & (df["hand"] == hand)]
    return (
        df.groupby("app", as_index=False)[["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]]
        .mean()
    )


def plot_ehf_resultant_rmse_panel(
    namecode: str,
    *,
    axis: str = "Resultant",
    hand: str = "L",
    section: str = "AB",
    fig_id: str = "Fig-EHF-1",
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """mean±std timeseries + Q1–Q4 RMSE bars."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rp = result_paths(namecode)
    series = _load_ehf_matrices(rp.sub_label, axis, hand=hand, section=section)
    if not series:
        return None
    qdf = _rmse_quartile_means(rp.sub_label, axis, hand=hand)

    fig, (ax0, ax1) = plt.subplots(
        2, 1, figsize=(10, 9), dpi=dpi, gridspec_kw={"height_ratios": [2.2, 1.0]}
    )
    x = np.linspace(0, 100, len(P_COLS))
    for app, arr in series.items():
        if arr.size == 0:
            continue
        sty = APP_PLOT_STYLE.get(app, {"color": "gray", "linestyle": "-", "label": app})
        mean = np.nanmean(arr, axis=0)
        std = np.nanstd(arr, axis=0)
        ax0.plot(x, mean, color=sty["color"], ls=sty["linestyle"], lw=2.0, label=sty["label"])
        ax0.fill_between(x, mean - std, mean + std, color=sty["color"], alpha=0.15)
    ax0.set_xlabel("Time (%)", fontname="Arial", fontsize=14)
    ax0.set_ylabel(f"EHF {axis} (N)", fontname="Arial", fontsize=14)
    ax0.set_title(
        f"{fig_id} {axis} {hand} {section} ({rp.sub_label})",
        fontname="Arial",
        fontsize=14,
    )
    ax0.legend(frameon=False, prop={"family": "Arial", "size": 11})
    apply_time_pct_xticks(ax0)
    _setup_ax(ax0)

    if not qdf.empty:
        apps = [a for a in EHF_APPS if a in set(qdf["app"]) and a != "MeasuredEHF"]
        qs = ["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]
        xpos = np.arange(len(qs))
        width = 0.2
        for i, app in enumerate(apps):
            row = qdf[qdf["app"] == app]
            if row.empty:
                continue
            vals = [float(row.iloc[0][q]) for q in qs]
            sty = APP_PLOT_STYLE.get(app, {"color": "gray", "label": app})
            ax1.bar(
                xpos + (i - len(apps) / 2) * width + width / 2,
                vals,
                width,
                color=sty["color"],
                label=sty["label"],
            )
        ax1.set_xticks(xpos)
        ax1.set_xticklabels(["Q1", "Q2", "Q3", "Q4"])
        ax1.set_ylabel("RMSE (N)", fontname="Arial", fontsize=14)
        ax1.legend(frameon=False, prop={"family": "Arial", "size": 10}, ncol=3)
        _setup_ax(ax1)

    fig.tight_layout()
    out = manuscript_figures_dir() / rp.sub_label / f"{fig_id}.png"
    _save(fig, out, dpi=dpi)
    plt.close(fig)
    return out


_G = 9.80665  # m/s^2 — convert force (N) → % body weight


def _body_mass_kg_for_sub(sub_label: str) -> Optional[float]:
    info = _anthro_for_sub(sub_label)
    return info.get("body_mass_kg") if info else None


def _anthro_for_sub(sub_label: str) -> Optional[dict]:
    """Return ``{body_mass_kg, height_m}`` from ``SUB_Info`` (height stored as mm)."""
    import SUB_Info as _sub_info

    want = str(sub_label).upper().replace("SUB", "")
    for _nc, info in _sub_info.subjects.items():
        if str(info.get("SUB_number")) != want:
            continue
        bm = info.get("body_mass")
        ht = info.get("height")
        if bm is None:
            return None
        height_m = float(ht) / 1000.0 if ht is not None else None
        return {"body_mass_kg": float(bm), "height_m": height_m}
    return None


def _n_to_pct_bw(arr: np.ndarray, body_mass_kg: float) -> np.ndarray:
    return np.asarray(arr, dtype=float) / (float(body_mass_kg) * _G) * 100.0


def _nm_to_pct_bw_h(
    arr: np.ndarray, body_mass_kg: float, height_m: float
) -> np.ndarray:
    """Moment (N·m) → % of (BW × height): M / (m g h) × 100."""
    return (
        np.asarray(arr, dtype=float)
        / (float(body_mass_kg) * _G * float(height_m))
        * 100.0
    )


def _ehf_suball_roster() -> list[dict]:
    """Same eligibility as ``Figures/EHF/SUBALL`` mean±std rebuild."""
    from figure_outputs import (
        filter_eligible_with_analysis,
        load_pipeline_eligible_subjects,
    )

    eligible = load_pipeline_eligible_subjects()
    try:
        eligible = filter_eligible_with_analysis(
            "EHF", eligible, axes=EHF_AXES, hands=("L", "R")
        )
    except TypeError:
        eligible = filter_eligible_with_analysis("EHF", eligible)
    out = []
    for e in eligible:
        sub = e.get("sub_label") or f"SUB{e.get('SUB')}"
        nc = e.get("namecode")
        bm = _body_mass_kg_for_sub(str(sub))
        if not nc or bm is None:
            continue
        out.append({"namecode": nc, "sub_label": str(sub), "body_mass_kg": bm})
    return out


def _load_ehf_suball_bw_series(
    axis: str, hand: str, section: str, roster: Sequence[dict]
) -> Tuple[Dict[str, np.ndarray], list[str]]:
    """Stack BW-normalized (%BW) timeseries rows across SUBALL subjects."""
    by_app: Dict[str, list] = {a: [] for a in EHF_APPS}
    used: list[str] = []
    for e in roster:
        sub = e["sub_label"]
        bm = float(e["body_mass_kg"])
        mats = _load_ehf_matrices(sub, axis, hand=hand, section=section)
        if not mats:
            continue
        used.append(sub)
        for app, arr in mats.items():
            if arr.size == 0:
                continue
            by_app[app].append(_n_to_pct_bw(arr, bm))
    stacked = {
        a: np.vstack(chunks) for a, chunks in by_app.items() if chunks
    }
    return stacked, used


def _rmse_quartile_bw_mean_std(
    axis: str,
    hand: str,
    roster: Sequence[dict],
    *,
    section: Optional[str] = None,
) -> pd.DataFrame:
    """Per-app Q1–Q4 RMSE in %BW: mean and SD across SUBALL segments."""
    qs = ["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]
    frames: list[pd.DataFrame] = []
    for e in roster:
        sub = e["sub_label"]
        bm = float(e["body_mass_kg"])
        path = (
            analysis_asymmetric_root()
            / "EHF"
            / "MeasuredEHF"
            / "_metrics"
            / f"RMSE_all_apps_{sub}.csv"
        )
        if not path.is_file():
            continue
        df = pd.read_csv(path)
        df = df[(df["axis"] == axis) & (df["hand"] == hand)].copy()
        if section is not None and "section" in df.columns:
            df = df[df["section"].astype(str) == str(section)]
        if df.empty:
            continue
        for q in qs:
            df[q] = _n_to_pct_bw(df[q].to_numpy(dtype=float), bm)
        df["sub"] = sub
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    all_df = pd.concat(frames, ignore_index=True)
    g = all_df.groupby("app", as_index=False)
    means = g[qs].mean().rename(columns={q: f"{q}_mean" for q in qs})
    stds = g[qs].std(ddof=1).rename(columns={q: f"{q}_std" for q in qs})
    return means.merge(stds, on="app")


def plot_ehf_suball_bw_panel(
    *,
    axis: str = "Resultant",
    hand: str = "L",
    section: str = "AB",
    fig_id: str = "Fig-EHF-1",
    dpi: int = MANUSCRIPT_DPI,
    roster: Optional[Sequence[dict]] = None,
) -> Optional[Path]:
    """SUBALL Fig-EHF panel: %BW mean±std curves + Q RMSE mean±SD bars.

    Saves under ``Analysis/Asymmetric/Figures/RiCTO/SUBALL/``.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    roster_list = list(roster) if roster is not None else _ehf_suball_roster()
    if not roster_list:
        return None
    series, used = _load_ehf_suball_bw_series(axis, hand, section, roster_list)
    if not series:
        return None
    qdf = _rmse_quartile_bw_mean_std(axis, hand, roster_list, section=section)

    fig, (ax0, ax1) = plt.subplots(
        2, 1, figsize=(10, 9), dpi=dpi, gridspec_kw={"height_ratios": [2.2, 1.0]}
    )
    x = np.linspace(0, 100, len(P_COLS))
    for app, arr in series.items():
        if arr.size == 0:
            continue
        sty = APP_PLOT_STYLE.get(app, {"color": "gray", "linestyle": "-", "label": app})
        mean = np.nanmean(arr, axis=0)
        std = np.nanstd(arr, axis=0)
        ax0.plot(x, mean, color=sty["color"], ls=sty["linestyle"], lw=2.0, label=sty["label"])
        ax0.fill_between(x, mean - std, mean + std, color=sty["color"], alpha=0.15)
    ax0.set_xlabel("Time (%)", fontname="Arial", fontsize=14)
    apply_time_pct_xticks(ax0)
    ax0.set_ylabel(f"EHF {axis} (%BW)", fontname="Arial", fontsize=14)
    stem = f"{axis}_{hand}_{section}"
    n_sub = len(set(used))
    ax0.set_title(
        f"{fig_id} {stem.replace('_', ' ')} (SUBALL n={n_sub})",
        fontname="Arial",
        fontsize=14,
    )
    ax0.legend(frameon=False, prop={"family": "Arial", "size": 11})
    _setup_ax(ax0)

    if not qdf.empty:
        apps = [a for a in EHF_APPS if a in set(qdf["app"]) and a != "MeasuredEHF"]
        qs = ["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]
        xpos = np.arange(len(qs))
        width = 0.2
        for i, app in enumerate(apps):
            row = qdf[qdf["app"] == app]
            if row.empty:
                continue
            vals = [float(row.iloc[0][f"{q}_mean"]) for q in qs]
            errs = [
                float(row.iloc[0][f"{q}_std"])
                if pd.notna(row.iloc[0][f"{q}_std"])
                else 0.0
                for q in qs
            ]
            sty = APP_PLOT_STYLE.get(app, {"color": "gray", "label": app})
            ax1.bar(
                xpos + (i - len(apps) / 2) * width + width / 2,
                vals,
                width,
                yerr=errs,
                color=sty["color"],
                label=sty["label"],
                capsize=3,
                error_kw={"elinewidth": 1.0, "capthick": 1.0},
            )
        ax1.set_xticks(xpos)
        ax1.set_xticklabels(["Q1", "Q2", "Q3", "Q4"])
        ax1.set_ylabel("RMSE (%BW)", fontname="Arial", fontsize=14)
        ax1.set_ylim(bottom=0.0)
        ax1.legend(frameon=False, prop={"family": "Arial", "size": 10}, ncol=3)
        _setup_ax(ax1)

    fig.tight_layout()
    # e.g. SUBALL_Fig-EHF-1_Resultant_L_AB.png (axis visible in filename)
    out_dir = ricto_figures_dir() / "SUBALL"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"SUBALL_{fig_id}_{stem}.png"
    _save(fig, out, dpi=dpi)
    plt.close(fig)
    return out


def process_suball_ehf_figures(*, dpi: int = MANUSCRIPT_DPI) -> dict:
    """Rebuild mass-normalized EHF dual panels under ``Figures/EHF/SUBALL``.

    Legacy ``Figures/RiCTO/SUBALL/SUBALL_Fig-EHF-*.png`` are removed.
    ``dpi`` is unused (domain QC uses figure_outputs dpi=150).
    """
    del dpi  # domain panels use figure_outputs defaults
    from figure_outputs import rebuild_suball_figures

    result = rebuild_suball_figures(
        "EHF",
        axes=EHF_AXES,
        hands=("L", "R"),
        title_prefix="EHF",
        ylabel_fn=lambda ax: f"EHF {ax} (N/kg)",
    )
    # Drop legacy RiCTO copies
    legacy = ricto_figures_dir() / "SUBALL"
    removed: List[str] = []
    if legacy.is_dir():
        for p in legacy.glob("SUBALL_Fig-EHF-*.png"):
            p.unlink(missing_ok=True)
            removed.append(p.name)
    return {**result, "removed_ricto_legacy": removed}


def _l5s1_is_force(axis: str) -> bool:
    return str(axis).startswith("Force_")


def _l5s1_norm_unit(axis: str) -> str:
    return "%BW" if _l5s1_is_force(axis) else "%BW·H"


def _l5s1_norm_label(axis: str) -> str:
    """Shared domain label: JRF (force) / JRM (moment)."""
    if _l5s1_is_force(axis):
        return f"L5S1 JRF {axis.replace('Force_', '', 1)}"
    return f"L5S1 JRM {axis.replace('Moment_', '', 1)}"


def _l5s1_normalize_arr(arr: np.ndarray, axis: str, e: dict) -> np.ndarray:
    bm = float(e["body_mass_kg"])
    if _l5s1_is_force(axis):
        return _n_to_pct_bw(arr, bm)
    ht = e.get("height_m")
    if ht is None:
        raise ValueError(f"height_m required for moment normalization ({e})")
    return _nm_to_pct_bw_h(arr, bm, float(ht))


def _l5s1_suball_roster() -> list[dict]:
    """Same eligibility as ``Figures/L5S1/SUBALL`` mean±std rebuild."""
    from figure_outputs import (
        filter_eligible_with_analysis,
        load_pipeline_eligible_subjects,
    )

    axes = tuple(L5S1_FORCE_AXES) + tuple(L5S1_MOMENT_AXES)
    eligible = load_pipeline_eligible_subjects()
    try:
        eligible = filter_eligible_with_analysis("L5S1", eligible, axes=axes)
    except TypeError:
        eligible = filter_eligible_with_analysis("L5S1", eligible)
    out = []
    for e in eligible:
        sub = e.get("sub_label") or f"SUB{e.get('SUB')}"
        nc = e.get("namecode")
        anthro = _anthro_for_sub(str(sub))
        if not nc or anthro is None or anthro.get("height_m") is None:
            continue
        out.append(
            {
                "namecode": nc,
                "sub_label": str(sub),
                "body_mass_kg": anthro["body_mass_kg"],
                "height_m": anthro["height_m"],
            }
        )
    return out


def _load_l5s1_suball_bw_series(
    axis: str, section: str, roster: Sequence[dict]
) -> Tuple[Dict[str, np.ndarray], list[str]]:
    by_app: Dict[str, list] = {a: [] for a in EHF_APPS}
    used: list[str] = []
    for e in roster:
        sub = e["sub_label"]
        mats = _load_l5s1_matrices(sub, axis=axis, section=section)
        if not mats:
            continue
        used.append(sub)
        for app, arr in mats.items():
            if arr.size == 0:
                continue
            by_app[app].append(_l5s1_normalize_arr(arr, axis, e))
    stacked = {a: np.vstack(chunks) for a, chunks in by_app.items() if chunks}
    return stacked, used


def _rmse_l5s1_quartile_bw_mean_std(
    axis: str,
    roster: Sequence[dict],
    *,
    section: Optional[str] = None,
) -> pd.DataFrame:
    """Per-app Q1–Q4 RMSE in %BW or %BW·H across SUBALL segments."""
    qs = ["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]
    frames: list[pd.DataFrame] = []
    for e in roster:
        sub = e["sub_label"]
        path = (
            analysis_asymmetric_root()
            / "L5S1"
            / "MeasuredEHF"
            / "_metrics"
            / f"RMSE_all_apps_{sub}.csv"
        )
        if not path.is_file():
            continue
        df = pd.read_csv(path)
        df = df[df["axis"] == axis].copy()
        if section is not None and "section" in df.columns:
            df = df[df["section"].astype(str) == str(section)]
        if df.empty:
            continue
        for q in qs:
            df[q] = _l5s1_normalize_arr(df[q].to_numpy(dtype=float), axis, e)
        df["sub"] = sub
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    all_df = pd.concat(frames, ignore_index=True)
    g = all_df.groupby("app", as_index=False)
    means = g[qs].mean().rename(columns={q: f"{q}_mean" for q in qs})
    stds = g[qs].std(ddof=1).rename(columns={q: f"{q}_std" for q in qs})
    return means.merge(stds, on="app")


def plot_l5s1_suball_bw_panel(
    *,
    axis: str = "Force_Resultant",
    section: str = "AB",
    fig_id: str = "Fig-L5S1-F1",
    dpi: int = MANUSCRIPT_DPI,
    roster: Optional[Sequence[dict]] = None,
) -> Optional[Path]:
    """SUBALL L5S1 panel: BW-normalized mean±std + Q RMSE mean±SD bars.

    Force → %BW; Moment → %BW·H (M / (m g h) × 100).
    Saves under ``Analysis/Asymmetric/Figures/RiCTO/SUBALL/``.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    roster_list = list(roster) if roster is not None else _l5s1_suball_roster()
    if not roster_list:
        return None
    series, used = _load_l5s1_suball_bw_series(axis, section, roster_list)
    if not series:
        return None
    qdf = _rmse_l5s1_quartile_bw_mean_std(axis, roster_list, section=section)
    unit = _l5s1_norm_unit(axis)

    fig, (ax0, ax1) = plt.subplots(
        2, 1, figsize=(10, 9), dpi=dpi, gridspec_kw={"height_ratios": [2.2, 1.0]}
    )
    x = np.linspace(0, 100, len(P_COLS))
    for app, arr in series.items():
        if arr.size == 0:
            continue
        sty = APP_PLOT_STYLE.get(app, {"color": "gray", "linestyle": "-", "label": app})
        mean = np.nanmean(arr, axis=0)
        std = np.nanstd(arr, axis=0)
        ax0.plot(x, mean, color=sty["color"], ls=sty["linestyle"], lw=2.0, label=sty["label"])
        ax0.fill_between(x, mean - std, mean + std, color=sty["color"], alpha=0.15)
    ax0.set_xlabel("Time (%)", fontname="Arial", fontsize=14)
    apply_time_pct_xticks(ax0)
    ax0.set_ylabel(f"{_l5s1_norm_label(axis)} ({unit})", fontname="Arial", fontsize=14)
    stem = f"{axis}_{section}"
    n_sub = len(set(used))
    ax0.set_title(
        f"{fig_id} {stem.replace('_', ' ')} (SUBALL n={n_sub})",
        fontname="Arial",
        fontsize=14,
    )
    ax0.legend(frameon=False, prop={"family": "Arial", "size": 11})
    _setup_ax(ax0)

    if not qdf.empty:
        apps = [a for a in EHF_APPS if a in set(qdf["app"]) and a != "MeasuredEHF"]
        qs = ["RMSE_q1", "RMSE_q2", "RMSE_q3", "RMSE_q4"]
        xpos = np.arange(len(qs))
        width = 0.2
        for i, app in enumerate(apps):
            row = qdf[qdf["app"] == app]
            if row.empty:
                continue
            vals = [float(row.iloc[0][f"{q}_mean"]) for q in qs]
            errs = [
                float(row.iloc[0][f"{q}_std"])
                if pd.notna(row.iloc[0][f"{q}_std"])
                else 0.0
                for q in qs
            ]
            sty = APP_PLOT_STYLE.get(app, {"color": "gray", "label": app})
            ax1.bar(
                xpos + (i - len(apps) / 2) * width + width / 2,
                vals,
                width,
                yerr=errs,
                color=sty["color"],
                label=sty["label"],
                capsize=3,
                error_kw={"elinewidth": 1.0, "capthick": 1.0},
            )
        ax1.set_xticks(xpos)
        ax1.set_xticklabels(["Q1", "Q2", "Q3", "Q4"])
        ax1.set_ylabel(f"RMSE ({unit})", fontname="Arial", fontsize=14)
        ax1.set_ylim(bottom=0.0)
        ax1.legend(frameon=False, prop={"family": "Arial", "size": 10}, ncol=3)
        _setup_ax(ax1)

    fig.tight_layout()
    out_dir = ricto_figures_dir() / "SUBALL"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"SUBALL_{fig_id}_{stem}.png"
    _save(fig, out, dpi=dpi)
    plt.close(fig)
    return out


def process_suball_l5s1_figures(*, dpi: int = MANUSCRIPT_DPI) -> dict:
    """Rebuild domain L5S1 SUBALL + Resultant peaks; drop RiCTO BW duplicates.

    ``dpi`` unused for domain mean±std (figure_outputs default); peaks use it.
    """
    from figure_outputs import L5S1_AXES, rebuild_suball_figures

    domain = rebuild_suball_figures(
        "L5S1",
        axes=L5S1_AXES,
        hands=None,
        title_prefix="L5S1",
        ylabel_fn=lambda ax: (
            f"{ax} (N·m)" if str(ax).startswith("Moment") else f"{ax} (N)"
        ),
    )
    peaks_outs = plot_l5s1_peak_panels_suball(dpi=dpi)

    legacy = ricto_figures_dir() / "SUBALL"
    removed: List[str] = []
    if legacy.is_dir():
        for p in list(legacy.glob("SUBALL_Fig-L5S1-*.png")) + list(
            legacy.glob("Fig-L5S1-*.png")
        ):
            p.unlink(missing_ok=True)
            removed.append(p.name)
    return {
        **domain,
        "peaks": {k: str(v) for k, v in peaks_outs.items()},
        "removed_ricto_legacy": removed,
    }


def _load_l5s1_matrices(
    sub_label: str, axis: str = "Force_Resultant", section: str = "AB"
) -> Dict[str, np.ndarray]:
    out: Dict[str, np.ndarray] = {}
    for app in EHF_APPS:
        path = analysis_asymmetric_root() / "L5S1" / app / axis / f"{sub_label}_{section}.csv"
        if not path.is_file():
            continue
        df = pd.read_csv(path)
        out[app] = rows_to_matrix(df.to_dict("records"))
    return out


def _l5s1_force_resultant_ylim(
    sub_label: str, *, section: str = "AB"
) -> Optional[Tuple[float, float]]:
    """Y-limits matching the Resultant L5/S1 JRF mean±std timeseries panel."""
    series = _load_l5s1_matrices(sub_label, axis="Force_Resultant", section=section)
    if not series:
        return None
    lo, hi = np.inf, -np.inf
    for arr in series.values():
        if arr is None or getattr(arr, "size", 0) == 0:
            continue
        mean = np.nanmean(arr, axis=0)
        std = np.nanstd(arr, axis=0)
        lo = min(lo, float(np.nanmin(mean - std)))
        hi = max(hi, float(np.nanmax(mean + std)))
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return None
    pad = 0.05 * (hi - lo)
    return lo - pad, hi + pad


def plot_l5s1_force_panel(
    namecode: str,
    *,
    axis: str = "Force_Resultant",
    section: str = "AB",
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """Legacy helper — domain QC already lives under ``Figures/L5S1``; do not write RiCTO."""
    del namecode, axis, section, dpi
    return None


def _l5s1_force_resultant_ylim_suball(
    sub_labels: Sequence[str], *, section: str = "AB"
) -> Optional[Tuple[float, float]]:
    """Y-limits from pooled SUBALL Resultant mean±std (same envelope as domain panel)."""
    by_app: Dict[str, list] = {a: [] for a in EHF_APPS}
    for sub in sub_labels:
        mats = _load_l5s1_matrices(sub, axis="Force_Resultant", section=section)
        for app, arr in mats.items():
            if arr is None or getattr(arr, "size", 0) == 0:
                continue
            by_app[app].append(arr)
    lo, hi = np.inf, -np.inf
    for chunks in by_app.values():
        if not chunks:
            continue
        arr = np.vstack(chunks)
        mean = np.nanmean(arr, axis=0)
        std = np.nanstd(arr, axis=0)
        lo = min(lo, float(np.nanmin(mean - std)))
        hi = max(hi, float(np.nanmax(mean + std)))
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo:
        return None
    pad = 0.05 * (hi - lo)
    return lo - pad, hi + pad


def _render_l5s1_peak_panel(
    peaks: pd.DataFrame,
    *,
    title: str,
    out_path: Path,
    ylim: Optional[Tuple[float, float]],
    dpi: int = MANUSCRIPT_DPI,
) -> Optional[Path]:
    """Shared 2×1 Resultant peaks renderer (subject or SUBALL)."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D

    if peaks is None or peaks.empty:
        return None
    apps = [a for a in EHF_APPS if a in set(peaks["app"])]
    if not apps:
        return None

    metrics = [
        ("initial_peak_mag", "Initial peak"),
        ("final_peak_mag", "Final peak"),
    ]
    fig, (ax0, ax1) = plt.subplots(
        2,
        1,
        figsize=(10, 8),
        dpi=dpi,
        gridspec_kw={"height_ratios": [2.6, 1.0]},
    )

    x = np.arange(len(metrics))
    width = 0.18
    for i, app in enumerate(apps):
        sty = APP_PLOT_STYLE.get(app, {"color": "gray", "label": app})
        vals = []
        errs = []
        for col, _ in metrics:
            s = peaks.loc[peaks["app"] == app, col].dropna()
            vals.append(float(s.mean()) if len(s) else float("nan"))
            errs.append(float(s.std(ddof=1)) if len(s) > 1 else 0.0)
        ax0.bar(
            x + (i - len(apps) / 2) * width + width / 2,
            vals,
            width,
            yerr=[np.zeros(len(vals)), np.asarray(errs, dtype=float)],
            color=sty["color"],
            label=sty["label"],
            capsize=3,
            error_kw={"ecolor": "black", "elinewidth": 1.0, "capthick": 1.0},
        )
    ax0.set_xticks(x)
    ax0.set_xticklabels([m[1] for m in metrics])
    ax0.set_ylabel("Peak magnitude (N)", fontname="Arial", fontsize=14)
    ax0.set_title(title, fontname="Arial", fontsize=14)
    if ylim is not None:
        ax0.set_ylim(*ylim)
    ax0.legend(frameon=False, prop={"family": "Arial", "size": 9}, loc="best")
    _setup_ax(ax0)

    y_pos = np.arange(len(apps))[::-1]
    for i, app in enumerate(apps):
        sty = APP_PLOT_STYLE.get(app, {"color": "gray", "label": app})
        color = sty["color"]
        y = float(y_pos[i])
        for col, hollow in (
            ("initial_peak_time_pct", True),
            ("final_peak_time_pct", False),
        ):
            s = peaks.loc[peaks["app"] == app, col].dropna()
            if s.empty:
                continue
            mean = float(s.mean())
            std = float(s.std(ddof=1)) if len(s) > 1 else 0.0
            if not np.isfinite(std):
                std = 0.0
            ax1.errorbar(
                mean,
                y,
                xerr=std,
                fmt="o",
                markersize=8,
                markerfacecolor="none" if hollow else color,
                markeredgecolor=color,
                markeredgewidth=1.6,
                ecolor="black",
                elinewidth=1.0,
                capsize=3,
                capthick=1.0,
                zorder=3,
            )
    ax1.set_yticks(list(y_pos))
    ax1.set_yticklabels(
        [APP_PLOT_STYLE.get(a, {"label": a})["label"] for a in apps],
        fontname="Arial",
        fontsize=11,
    )
    ax1.set_xlabel("Peak time (%)", fontname="Arial", fontsize=14)
    apply_time_pct_xticks(ax1)
    ax1.set_ylim(-0.6, len(apps) - 0.4)
    proxy = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="gray",
            markerfacecolor="none",
            markeredgecolor="gray",
            linestyle="None",
            markersize=8,
            label="Initial",
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            color="gray",
            markerfacecolor="gray",
            markeredgecolor="gray",
            linestyle="None",
            markersize=8,
            label="Final",
        ),
    ]
    ax1.legend(handles=proxy, frameon=False, prop={"family": "Arial", "size": 9}, loc="best")
    _setup_ax(ax1)

    fig.tight_layout()
    _save(fig, out_path, dpi=dpi)
    plt.close(fig)
    return Path(out_path)


def plot_l5s1_peak_panel(namecode: str, *, dpi: int = MANUSCRIPT_DPI) -> Optional[Path]:
    """Fig-L5S1-2 pooled peaks; also writes AB/BC/CA section means. Returns pooled path."""
    outs = plot_l5s1_peak_panels(namecode, dpi=dpi)
    return outs.get("ALL")


def plot_l5s1_peak_panels(namecode: str, *, dpi: int = MANUSCRIPT_DPI) -> Dict[str, Path]:
    """Force_Resultant peaks: pooled ALL + per-section AB/BC/CA under ``Figures/L5S1/{SUB}/``."""
    from stats_rm_anova import build_l5s1_peaks

    rp = result_paths(namecode)
    peaks = build_l5s1_peaks(namecode, axis="Force_Resultant")
    out_dir = figures_dir("L5S1") / rp.sub_label
    outs: Dict[str, Path] = {}

    specs: List[Tuple[str, Optional[str], str]] = [
        ("ALL", None, f"{rp.sub_label}_Force_Resultant_peaks.png"),
    ]
    for sec in SECTIONS:
        specs.append(
            (sec, sec, f"{rp.sub_label}_Force_Resultant_peaks_{sec}.png")
        )

    for key, section, fname in specs:
        if section is None:
            df = peaks
            ylim = _l5s1_force_resultant_ylim(rp.sub_label, section="AB")
            title = f"Fig-L5S1-2  {rp.sub_label}  Force_Resultant peaks"
        else:
            if peaks.empty or "section" not in peaks.columns:
                continue
            df = peaks[peaks["section"].astype(str) == str(section)]
            ylim = _l5s1_force_resultant_ylim(rp.sub_label, section=section)
            title = f"Fig-L5S1-2  {rp.sub_label}  Force_Resultant peaks {section}"
        path = _render_l5s1_peak_panel(
            df,
            title=title,
            out_path=out_dir / fname,
            ylim=ylim,
            dpi=dpi,
        )
        if path is not None:
            outs[key] = path

    legacy = ricto_figures_dir() / rp.sub_label / "Fig-L5S1-2.png"
    if legacy.is_file():
        legacy.unlink()
    return outs


def plot_l5s1_peak_panel_suball(*, dpi: int = MANUSCRIPT_DPI) -> Optional[Path]:
    """SUBALL pooled peaks; also writes AB/BC/CA. Returns pooled path."""
    outs = plot_l5s1_peak_panels_suball(dpi=dpi)
    return outs.get("ALL")


def plot_l5s1_peak_panels_suball(*, dpi: int = MANUSCRIPT_DPI) -> Dict[str, Path]:
    """SUBALL Force_Resultant peaks: pooled + per-section under ``Figures/L5S1/SUBALL/``."""
    from stats_rm_anova import build_l5s1_peaks

    roster = _l5s1_suball_roster()
    if not roster:
        return {}
    frames: List[pd.DataFrame] = []
    subs: List[str] = []
    for e in roster:
        peaks = build_l5s1_peaks(e["namecode"], axis="Force_Resultant")
        if peaks.empty:
            continue
        frames.append(peaks)
        subs.append(e["sub_label"])
    if not frames:
        return {}
    all_peaks = pd.concat(frames, ignore_index=True)
    n_sub = len(set(subs))
    out_dir = figures_dir("L5S1") / "SUBALL"
    outs: Dict[str, Path] = {}

    specs: List[Tuple[str, Optional[str], str]] = [
        ("ALL", None, "SUBALL_Force_Resultant_peaks.png"),
        *[
            (sec, sec, f"SUBALL_Force_Resultant_peaks_{sec}.png")
            for sec in SECTIONS
        ],
    ]

    for key, section, fname in specs:
        if section is None:
            df = all_peaks
            ylim = _l5s1_force_resultant_ylim_suball(subs, section="AB")
            title = f"Fig-L5S1-2  SUBALL Force_Resultant peaks (n={n_sub})"
        else:
            df = all_peaks[all_peaks["section"].astype(str) == str(section)]
            ylim = _l5s1_force_resultant_ylim_suball(subs, section=section)
            title = f"Fig-L5S1-2  SUBALL Force_Resultant peaks {section} (n={n_sub})"
        path = _render_l5s1_peak_panel(
            df,
            title=title,
            out_path=out_dir / fname,
            ylim=ylim,
            dpi=dpi,
        )
        if path is not None:
            outs[key] = path
    return outs


def write_manuscript_readme() -> Path:
    root = ricto_figures_dir()
    text = """# Figures/RiCTO — QC figures

Regenerable QC / report panels (dpi 300). Domain mean±std QC lives under `Figures/{EHF,L5S1,Residual}/`.
Paper packaging (shortcuts, composites) goes to `Figures/for_documents/` — not here.

| ID | Script | Data |
|----|--------|------|
| Fig-RiCTO-1 | `process_ricto1_all_trials` → `{SUB}/{cond}/Fig-RiCTO-1_{trial}.png` (3x3 AB/BC/CA) | TimeSeries + ExtLoad |
| Fig-RiCTO-2 | `…_timing_abserr_pooled.png` + `…_AB_BC_CA.png` (1x3) | `timing_abserr_*.csv` |
| Fig-RiCTO-2 (SUBALL) | same names under `Figures/RiCTO/SUBALL/` | pooled cohort |
| Fig-EHF-1..4 | alias → `Figures/EHF/{SUB}/SUB*_…_L_AB.png` (N/kg + RMSE) | `figure_outputs.write_ehf_rmse_panel_figures` |
| Fig-EHF (SUBALL) | `figure_outputs.rebuild_suball_figures(EHF)` | mass-normalized → `Figures/EHF/SUBALL/` |
| Fig-L5S1-1 | alias → `Figures/L5S1/{SUB|SUBALL}/…_Force_Resultant_AB.png` | domain mean±std |
| Fig-L5S1-2 | `plot_l5s1_peak_panels` (+ AB/BC/CA) | Resultant peaks → `Figures/L5S1/` |
| Fig-L5S1 (SUBALL) | `process_suball_l5s1_figures` | domain rebuild + peaks; no RiCTO BW copies |
| Opt steps | `plot_ricto_opt_steps.py` | `Figures/RiCTO/{SUB}_{cond}_{seg}/` |

Style: Arial 14/11, `APP_PLOT_STYLE` (MeasuredEHF black dashed, HeavyHand red, preRiCTO darkorange, postRiCTO blue). Fig-RiCTO-2: RiCTO `#6666FF`, Box Trajectory `#FF6666`, axis fonts 28 pt.
"""
    path = root / "README.md"
    path.write_text(text, encoding="utf-8")
    return path


def _ehf_domain_panel_path(sub_label: str, fig_id: str) -> Optional[Path]:
    stem = FIG_EHF_STEM.get(fig_id)
    if not stem:
        return None
    path = figures_dir("EHF") / sub_label / f"{sub_label}_{stem}.png"
    return path if path.is_file() else None


def _l5s1_force_ab_path(sub_label: str) -> Optional[Path]:
    path = figures_dir("L5S1") / sub_label / f"{sub_label}_Force_Resultant_AB.png"
    return path if path.is_file() else None


def process_subject(namecode: str) -> dict:
    write_manuscript_readme()
    rp = result_paths(namecode)
    # Remove legacy domain panels that no longer belong under RiCTO
    ricto_sub = ricto_figures_dir() / rp.sub_label
    for fig_id in list(FIG_EHF_STEM) + ["Fig-L5S1-1", "Fig-L5S1-2", "Fig-RiCTO-1"]:
        legacy = ricto_sub / f"{fig_id}.png"
        if legacy.is_file():
            legacy.unlink()
    outs = {
        "Fig-RiCTO-1": process_ricto1_all_trials(namecode).get("by_cond") or {},
        "Fig-RiCTO-2": plot_timing_abserr_bars(namecode),  # dict: pooled + by_section
        "Fig-EHF-1": _ehf_domain_panel_path(rp.sub_label, "Fig-EHF-1"),
        "Fig-EHF-2": _ehf_domain_panel_path(rp.sub_label, "Fig-EHF-2"),
        "Fig-EHF-3": _ehf_domain_panel_path(rp.sub_label, "Fig-EHF-3"),
        "Fig-EHF-4": _ehf_domain_panel_path(rp.sub_label, "Fig-EHF-4"),
        "Fig-L5S1-1": _l5s1_force_ab_path(rp.sub_label),
        "Fig-L5S1-2": plot_l5s1_peak_panels(namecode),
    }

    def _fmt(v):
        if v is None:
            return ""
        if isinstance(v, dict):
            return {kk: str(vv) for kk, vv in v.items()}
        return str(v)

    return {k: _fmt(v) for k, v in outs.items()}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--namecode", default="260526_PJH")
    ap.add_argument(
        "--suball-ehf",
        action="store_true",
        help="Rebuild mass-normalized EHF panels under Figures/EHF/SUBALL",
    )
    ap.add_argument(
        "--suball-l5s1",
        action="store_true",
        help="Rebuild Figures/L5S1/SUBALL (+ peaks); remove RiCTO L5S1 duplicates",
    )
    ap.add_argument(
        "--suball-timing",
        action="store_true",
        help="Write Fig-RiCTO-2 to Figures/RiCTO/SUBALL",
    )
    args = ap.parse_args()
    if args.suball_ehf:
        print(process_suball_ehf_figures())
    elif args.suball_l5s1:
        print(process_suball_l5s1_figures())
    elif args.suball_timing:
        print(process_suball_timing_figure())
    else:
        print(process_subject(args.namecode))


if __name__ == "__main__":
    main()
