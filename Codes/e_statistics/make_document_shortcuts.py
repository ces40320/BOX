# -*- coding: utf-8 -*-
"""Create Windows .lnk shortcuts under Figures/for_documents (optional packaging).

Does not copy or regenerate QC figures. Default batch (run_statistics) never
writes here — run this helper when packaging for a paper/poster.
"""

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

from analysis_utils import figures_dir  # noqa: E402
from stats_io import (  # noqa: E402
    documents_figures_dir,
    namecode_for_sub_label,
    ricto_figures_dir,
    ricto_summary_xlsx,
    stats_reports_dir,
)

# Fig-EHF-* aliases resolve to pooled AB left-hand panels under Figures/EHF/{SUB}/
_FIG_EHF_STEM = {
    "Fig-EHF-1": "Resultant_L_AB",
    "Fig-EHF-2": "AP_L_AB",
    "Fig-EHF-3": "ML_L_AB",
    "Fig-EHF-4": "Vertical_L_AB",
}
# Fig-L5S1-1 → domain Force_Resultant AB; Fig-L5S1-2 → Resultant peaks panel
_FIG_L5S1_REL = {
    "Fig-L5S1-1": ("L5S1", "{sub}_Force_Resultant_AB.png"),
    "Fig-L5S1-2": ("L5S1", "{sub}_Force_Resultant_peaks.png"),
}


def _write_lnk(target: Path, link_path: Path) -> Path | None:
    """Create a Windows shortcut via PowerShell WScript.Shell."""
    if not target.is_file() and not target.is_dir():
        return None
    link_path.parent.mkdir(parents=True, exist_ok=True)
    if link_path.exists():
        link_path.unlink()
    # Escape single quotes for PowerShell single-quoted strings
    tgt = str(target.resolve()).replace("'", "''")
    lnk = str(link_path.resolve()).replace("'", "''")
    ps = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{lnk}'); "
        f"$s.TargetPath = '{tgt}'; "
        f"$s.WorkingDirectory = '{str(target.parent.resolve()).replace(chr(39), chr(39)*2)}'; "
        "$s.Save()"
    )
    import subprocess

    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
    )
    if r.returncode != 0 or not link_path.is_file():
        raise RuntimeError(
            f"lnk failed for {target}: {r.stderr.strip() or r.stdout.strip()}"
        )
    return link_path


def package_subject(sub_label: str) -> dict:
    """Shortcut key Fig-* + stats report + RiCTO xlsx into for_documents/{sub}/."""
    sub = str(sub_label).upper()
    if not sub.startswith("SUB"):
        sub = f"SUB{sub}"
    is_suball = sub == "SUBALL"
    out_root = documents_figures_dir() / sub
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    missing: list[str] = []

    fig_dir = ricto_figures_dir() / sub
    ehf_dir = figures_dir("EHF") / sub

    # Drop legacy single Fig-RiCTO-1 alias (duplicate of a cond/trial PNG)
    legacy_ricto1 = fig_dir / "Fig-RiCTO-1.png"
    if legacy_ricto1.is_file():
        legacy_ricto1.unlink()
    legacy_lnk = out_root / "Fig-RiCTO-1.lnk"
    if legacy_lnk.is_file():
        legacy_lnk.unlink()

    # Fig-RiCTO-1: one shortcut per kg_bpm → first clean trial (1AB/BC/CA, else 2…)
    if not is_suball:
        nc = namecode_for_sub_label(sub)
        if nc:
            from manuscript_figures import (
                _index_ricto_timeseries,
                pick_ricto1_trial_for_cond,
            )

            index = _index_ricto_timeseries(sub)
            for cond in sorted({c for (c, _) in index}):
                trial = pick_ricto1_trial_for_cond(nc, cond, index=index)
                if trial is None:
                    missing.append(f"{sub}/{cond}/Fig-RiCTO-1_(no clean trial)")
                    continue
                src = fig_dir / cond / f"Fig-RiCTO-1_{trial}.png"
                if src.is_file():
                    lnk = _write_lnk(
                        src, out_root / f"Fig-RiCTO-1_{cond}.lnk"
                    )
                    if lnk:
                        written.append(str(lnk))
                else:
                    missing.append(str(src))

    # Fig-RiCTO-2 detailed names (drop legacy Fig-RiCTO-2.png / .lnk)
    legacy_r2 = fig_dir / "Fig-RiCTO-2.png"
    if legacy_r2.is_file():
        legacy_r2.unlink()
    legacy_r2_lnk = out_root / "Fig-RiCTO-2.lnk"
    if legacy_r2_lnk.is_file():
        legacy_r2_lnk.unlink()
    _ricto2_files = {
        "Fig-RiCTO-2_timing_abserr_pooled": "Fig-RiCTO-2_timing_abserr_pooled.png",
        "Fig-RiCTO-2_timing_abserr_AB_BC_CA": "Fig-RiCTO-2_timing_abserr_AB_BC_CA.png",
    }
    for lnk_stem, fname in _ricto2_files.items():
        src = fig_dir / fname
        if src.is_file():
            lnk = _write_lnk(src, out_root / f"{lnk_stem}.lnk")
            if lnk:
                written.append(str(lnk))
        else:
            missing.append(str(src))

    fig_ids = [
        "Fig-EHF-1",
        "Fig-EHF-2",
        "Fig-EHF-3",
        "Fig-EHF-4",
        "Fig-L5S1-1",
        "Fig-L5S1-2",
    ]
    for fig_id in fig_ids:
        if fig_id in _FIG_EHF_STEM:
            src = ehf_dir / f"{sub}_{_FIG_EHF_STEM[fig_id]}.png"
        elif fig_id in _FIG_L5S1_REL:
            domain, name_tmpl = _FIG_L5S1_REL[fig_id]
            src = figures_dir(domain) / sub / name_tmpl.format(sub=sub)
        else:
            src = fig_dir / f"{fig_id}.png"
        if src.is_file():
            lnk = _write_lnk(src, out_root / f"{fig_id}.lnk")
            if lnk:
                written.append(str(lnk))
        else:
            missing.append(str(src))

    # Fig-L5S1-2 section means (AB/BC/CA)
    l5s1_dir = figures_dir("L5S1") / sub
    for sec in ("AB", "BC", "CA"):
        src = l5s1_dir / f"{sub}_Force_Resultant_peaks_{sec}.png"
        if src.is_file():
            lnk = _write_lnk(src, out_root / f"Fig-L5S1-2_{sec}.lnk")
            if lnk:
                written.append(str(lnk))
        else:
            missing.append(str(src))

    report = stats_reports_dir() / f"{sub}_stats_report.md"
    if report.is_file():
        lnk = _write_lnk(report, out_root / f"{sub}_stats_report.lnk")
        if lnk:
            written.append(str(lnk))
    else:
        missing.append(str(report))

    if not is_suball:
        xlsx = ricto_summary_xlsx(sub)
        if xlsx.is_file():
            lnk = _write_lnk(xlsx, out_root / f"{sub}_RiCTO_report.lnk")
            if lnk:
                written.append(str(lnk))
        else:
            missing.append(str(xlsx))

    return {"sub": sub, "written": written, "missing": missing, "out": str(out_root)}


def ensure_readme() -> Path:
    root = documents_figures_dir()
    path = root / "README.md"
    text = """# Figures/for_documents

Paper / presentation packaging only.

- Put **Windows shortcuts (`.lnk`)** to key QC outputs here (see `make_document_shortcuts.py`).
- Put **composites** you synthesize for a slide/manuscript (e.g. a curated
  `Strip_all_steps` copy, annotated GIF) here — do **not** make the analysis
  pipeline write its default QC into this folder.

Regenerable QC lives under:

- `Figures/{EHF,L5S1,Residual}/` — domain mean±std
- `Figures/RiCTO/` — Fig-*, Bland–Altman, opt-step trials
"""
    path.write_text(text, encoding="utf-8")
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sub", default="SUB7", help="e.g. SUB7")
    ap.add_argument(
        "--readme-only",
        action="store_true",
        help="Only write for_documents/README.md",
    )
    args = ap.parse_args()
    print(ensure_readme())
    if args.readme_only:
        return
    print(package_subject(args.sub))


if __name__ == "__main__":
    main()
