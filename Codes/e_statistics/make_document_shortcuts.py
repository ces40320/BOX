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

from stats_io import (  # noqa: E402
    documents_figures_dir,
    ricto_figures_dir,
    ricto_summary_xlsx,
    stats_reports_dir,
)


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
    out_root = documents_figures_dir() / sub
    out_root.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    missing: list[str] = []

    fig_dir = ricto_figures_dir() / sub
    for fig_id in (
        "Fig-RiCTO-1",
        "Fig-RiCTO-2",
        "Fig-EHF-1",
        "Fig-EHF-2",
        "Fig-EHF-3",
        "Fig-EHF-4",
        "Fig-L5S1-1",
        "Fig-L5S1-2",
    ):
        src = fig_dir / f"{fig_id}.png"
        if src.is_file():
            lnk = _write_lnk(src, out_root / f"{fig_id}.lnk")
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
