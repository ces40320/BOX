# -*- coding: utf-8 -*-
"""Unit tests for stats_inputs (LMM_Q2_PLAN W0-3). Run: python -m pytest tests -q"""

import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import stats_inputs as si  # noqa: E402


def test_parse_condition_ok():
    assert si.parse_box_mass_kg("15kg_10bpm") == 15.0
    assert si.parse_box_mass_kg("7kg_16bpm") == 7.0
    assert si.parse_tempo_bpm("10kg_16bpm") == 16


@pytest.mark.parametrize("bad", ["", "kg_10bpm", "7kg_10bpm_trial1", "15KG_10bpm", "7 kg_10bpm"])
def test_parse_condition_strict_raises(bad):
    with pytest.raises(ValueError):
        si.parse_box_mass_kg(bad)


def test_load_level():
    assert si.load_level(7) == "light"
    assert si.load_level(10) == si.load_level(15) == "heavy"
    with pytest.raises(ValueError):
        si.load_level(12)


def test_section_from_seg():
    assert si.section_from_seg("10AB") == "AB"
    assert si.section_from_seg("1CA") == "CA"
    for bad in ("AB", "1AC", "1ab"):
        with pytest.raises(ValueError):
            si.section_from_seg(bad)


def test_roster():
    assert "SUB2" not in si.roster_subjects("n7") and len(si.roster_subjects("n7")) == 7
    df = pd.DataFrame({"sub": ["SUB1", "SUB2", "SUB9"]})
    assert si.filter_roster(df, "n7")["sub"].tolist() == ["SUB1"]
    with pytest.raises(ValueError):
        si.roster_subjects("n3")


def test_subject_info_protocol_disambiguation():
    subjects = {
        "A": {"SUB_number": 1, "height": 1700, "body_mass": 70, "protocol": "Symmetric"},
        "B": {"SUB_number": 1, "height": 1600, "body_mass": 60, "protocol": "Asymmetric",
              "conditions": ["7kg_10bpm", "10kg_16bpm"]},
    }
    info = si.subject_info("SUB1", subjects)
    assert info["namecode"] == "B" and info["heavy_mass_kg"] == 10.0
    with pytest.raises(ValueError):
        si.subject_info("SUB2", subjects)


def _write_series(path, rows=1):
    cols = {"cond": ["7kg_10bpm"] * rows, "seg": ["1AB"] * rows}
    cols.update({f"p{i:03d}": [0.0] * rows for i in range(101)})
    pd.DataFrame(cols).to_csv(path, index=False)


def test_series_files_strict_glob(tmp_path):
    d = tmp_path / "MeasuredEHF" / "AP"
    d.mkdir(parents=True)
    for name in ("SUB7_L.csv", "SUB7_R.csv", "SUB7_L_AB.csv", "SUB2_R_CA.csv", "SUB1_L_AB_old.csv", "notes.txt"):
        _write_series(d / name)
    got = si.series_files("MeasuredEHF", "AP", root=tmp_path)
    assert [(f.sub, f.hand, f.section) for f in got] == [("SUB2", "R", "CA"), ("SUB7", "L", "AB")]
    got7 = si.series_files("MeasuredEHF", "AP", root=tmp_path, roster="n7")
    assert [f.sub for f in got7] == ["SUB7"]
    assert len(si.read_series(got7[0].path)) == 1


def test_read_series_rejects_wrong_points(tmp_path):
    p = tmp_path / "x.csv"
    pd.DataFrame({"cond": ["a"], "seg": ["1AB"], "p000": [0.0]}).to_csv(p, index=False)
    with pytest.raises(ValueError):
        si.read_series(p)


def test_read_rmse_metrics_checks(tmp_path):
    d = tmp_path / "MeasuredEHF" / "_metrics"
    d.mkdir(parents=True)
    row = dict(cond="7kg_10bpm", section="AB", seg="1AB", hand="L", axis="AP", app="postRiCTO", RMSE_full=1.0)
    pd.DataFrame([row]).to_csv(d / "RMSE_all_apps_SUB1.csv", index=False)
    assert si.read_rmse_metrics("SUB1", root=tmp_path)["sub"].tolist() == ["SUB1"]
    pd.DataFrame([{**row, "section": "BC"}]).to_csv(d / "RMSE_all_apps_SUB1.csv", index=False)
    with pytest.raises(ValueError):
        si.read_rmse_metrics("SUB1", root=tmp_path)


def test_keys():
    df = pd.DataFrame({"sub": ["SUB1"] * 2, "cond": ["c"] * 2, "seg": ["1AB"] * 2, "hand": ["L", "R"]})
    si.assert_unique_keys(df)
    assert si.key_set(df) == {("SUB1", "c", "1AB", "L"), ("SUB1", "c", "1AB", "R")}
    with pytest.raises(ValueError):
        si.assert_unique_keys(pd.concat([df, df]))
    assert si.cond_seg_key("SUB1", "7kg_10bpm", "1AB") == "SUB1_7kg_10bpm_1AB"
