# -*- coding: utf-8 -*-
"""Shared, strict input helpers for the LMM Q2 / Q1 analyses (W0-3).

All Wave-1 builders (``build_q2_long``, ``compute_delta_rmsd``,
``check_hand_share``) must read inputs only through this module so that the
file filter, box-mass parser, roster and row keys are identical everywhere.
See ``implementation/LMM_Q2_PLAN.md`` (D2, D3, D5, D14, §3, §8).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Dict, Iterable, List, NamedTuple, Optional, Sequence

import pandas as pd

_HERE = Path(__file__).resolve().parent
_CODES = _HERE.parent
_RESULTS = _CODES / "d_Results_Analysis"
for _p in (str(_CODES), str(_RESULTS), str(_HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

APPS = ("HeavyHand", "preRiCTO", "postRiCTO")
REF_APP = "MeasuredEHF"
AXES = ("ML", "Vertical", "AP", "Resultant")
SECTIONS = ("AB", "BC", "CA")
HANDS = ("L", "R")
KEY_COLS = ("sub", "cond", "seg", "hand")
PROTOCOL = "Asymmetric"

LIGHT_MASS_KG = 7.0
HEAVY_MASSES_KG = (10.0, 15.0)

# D5: n = 7 main analysis (SUB2 excluded until RiCTO re-calibration).
ROSTERS: Dict[str, tuple] = {
    "n7": ("SUB1", "SUB3", "SUB4", "SUB5", "SUB6", "SUB7", "SUB8"),
    "n8": ("SUB1", "SUB2", "SUB3", "SUB4", "SUB5", "SUB6", "SUB7", "SUB8"),
}

_COND_RE = re.compile(r"^(\d+(?:\.\d+)?)kg_(\d+)bpm$")
_SEG_RE = re.compile(r"^(\d+)(AB|BC|CA)$")
# D14: only SUB{n}_{L|R}_{AB|BC|CA}.csv; legacy SUB7_L.csv / SUB7_R.csv never match.
_SERIES_RE = re.compile(r"^(SUB\d+)_([LR])_(AB|BC|CA)\.csv$")


# ---------------------------------------------------------------- conditions
def _match_cond(cond: str) -> re.Match:
    m = _COND_RE.match(str(cond))
    if m is None:
        raise ValueError(
            f"Condition {cond!r} does not match '<mass>kg_<tempo>bpm' "
            "(strict parser, LMM_Q2_PLAN D2: no silent default mass)"
        )
    return m


def parse_box_mass_kg(cond: str) -> float:
    """Box (whole) mass in kg from e.g. ``15kg_10bpm``. Raises on failure (D2)."""
    return float(_match_cond(cond).group(1))


def parse_tempo_bpm(cond: str) -> int:
    return int(_match_cond(cond).group(2))


def load_level(box_mass_kg: float) -> str:
    """``light`` (7 kg) / ``heavy`` (10 or 15 kg) — D3. Raises on any other mass."""
    m = float(box_mass_kg)
    if m == LIGHT_MASS_KG:
        return "light"
    if m in HEAVY_MASSES_KG:
        return "heavy"
    raise ValueError(f"Box mass {m} kg is neither light (7) nor heavy (10/15)")


def section_from_seg(seg: str) -> str:
    m = _SEG_RE.match(str(seg))
    if m is None:
        raise ValueError(f"Segment {seg!r} does not match '<n>(AB|BC|CA)'")
    return m.group(2)


def cond_seg_key(sub: str, cond: str, seg: str) -> str:
    """Random-effect key ``{sub}_{cond}_{seg}`` (§3.1)."""
    return f"{sub}_{cond}_{seg}"


# ---------------------------------------------------------------- roster
def roster_subjects(roster: str) -> tuple:
    try:
        return ROSTERS[roster]
    except KeyError:
        raise ValueError(f"Unknown roster {roster!r}; known: {sorted(ROSTERS)}") from None


def filter_roster(df: pd.DataFrame, roster: str, col: str = "sub") -> pd.DataFrame:
    subs = roster_subjects(roster)
    return df[df[col].isin(subs)].copy()


def subject_info(sub: str, subjects: Optional[dict] = None) -> dict:
    """Anthropometry of an Asymmetric-protocol subject (``SUB_number`` repeats across protocols)."""
    if subjects is None:
        import SUB_Info as _sub_info

        subjects = _sub_info.subjects
    num = int(str(sub).upper().replace("SUB", ""))
    hits = [
        (nc, info)
        for nc, info in subjects.items()
        if info.get("protocol") == PROTOCOL and int(info.get("SUB_number", -1)) == num
    ]
    if len(hits) != 1:
        raise ValueError(f"{sub}: expected 1 {PROTOCOL} subject in SUB_Info, found {len(hits)}")
    nc, info = hits[0]
    conds = [str(c) for c in info.get("conditions", [])]
    heavy = sorted({parse_box_mass_kg(c) for c in conds} - {LIGHT_MASS_KG}) if conds else []
    return {
        "sub": f"SUB{num}",
        "namecode": nc,
        "body_mass_kg": float(info["body_mass"]),
        "height_mm": float(info["height"]),
        "sex": info.get("sex"),
        "heavy_mass_kg": heavy[0] if len(heavy) == 1 else None,
    }


# ---------------------------------------------------------------- files
def ehf_root(root: Optional[Path] = None) -> Path:
    if root is not None:
        return Path(root)
    from analysis_utils import analysis_asymmetric_root

    return analysis_asymmetric_root() / "EHF"


class SeriesFile(NamedTuple):
    sub: str
    hand: str
    section: str
    path: Path


def series_files(app: str, axis: str, *, root: Optional[Path] = None,
                 roster: Optional[str] = None) -> List[SeriesFile]:
    """Strict glob of ``EHF/{app}/{axis}/SUB{n}_{L|R}_{sec}.csv`` (D14)."""
    d = ehf_root(root) / app / axis
    if not d.is_dir():
        raise FileNotFoundError(f"Missing series directory: {d}")
    subs = set(roster_subjects(roster)) if roster else None
    out = []
    for p in sorted(d.iterdir()):
        m = _SERIES_RE.match(p.name)
        if m is None or (subs is not None and m.group(1) not in subs):
            continue
        out.append(SeriesFile(m.group(1), m.group(2), m.group(3), p))
    return out


def read_series(path: Path) -> pd.DataFrame:
    """One series CSV: columns ``cond, seg, p000..p100`` (101 points)."""
    df = pd.read_csv(path)
    pcols = [c for c in df.columns if re.fullmatch(r"p\d{3}", str(c))]
    if list(df.columns[:2]) != ["cond", "seg"] or len(pcols) != 101:
        raise ValueError(f"{path}: expected cond, seg, p000..p100; got {list(df.columns[:4])}… ({len(pcols)} points)")
    return df


RMSE_COLS = ("cond", "section", "seg", "hand", "axis", "app", "RMSE_full")


def read_rmse_metrics(sub: str, *, root: Optional[Path] = None) -> pd.DataFrame:
    """``EHF/MeasuredEHF/_metrics/RMSE_all_apps_{sub}.csv`` with checks (N units)."""
    p = ehf_root(root) / REF_APP / "_metrics" / f"RMSE_all_apps_{sub}.csv"
    df = pd.read_csv(p)
    missing = [c for c in RMSE_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{p}: missing columns {missing}")
    bad = df.loc[[section_from_seg(s) != sec for s, sec in zip(df["seg"], df["section"])]]
    if len(bad):
        raise ValueError(f"{p}: seg/section mismatch in {len(bad)} rows")
    df.insert(0, "sub", sub)
    return df


def assert_unique_keys(df: pd.DataFrame, keys: Sequence[str] = KEY_COLS) -> None:
    dup = df.duplicated(list(keys), keep=False)
    if dup.any():
        raise ValueError(f"Duplicate {tuple(keys)} keys: {df.loc[dup, list(keys)].head().to_dict('records')}")


def key_set(df: pd.DataFrame, keys: Sequence[str] = KEY_COLS) -> set:
    return set(map(tuple, df[list(keys)].astype(str).to_numpy()))
