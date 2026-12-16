# -*- coding: utf-8 -*-
"""Render Q1 / Q2 markdown reports from model CSVs (LMM_Q2_PLAN W3-1).

Writes Statistics/reports/Q1_rmANOVA_report_{roster}.md and Q2_LMM_report_{roster}.md.
Tables only (facts); interpretation belongs to the W3-2 summary.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from run_q2_models import DELTA_LOCKED, SHORT
from stats_io import stats_models_dir, stats_reports_dir

VERDICT_KO = {
    "equivalent": "동등",
    "significant-but-negligible": "유의하나 무시 가능",
    "inconclusive": "판단 불가",
    "meaningful difference": "차이 있음 (동등 아님)",
}


def md(df: pd.DataFrame, nd: int = 3) -> str:
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_float_dtype(df[c]):
            df[c] = df[c].map(lambda v: "" if pd.isna(v) else f"{v:.{nd}g}" if abs(v) < 1e-3 and v != 0 else f"{v:.{nd}f}")
    df = df.fillna("")
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    sep = "|" + "---|" * len(df.columns)
    rows = ["| " + " | ".join(str(v).replace("|", "\\|") for v in r) + " |" for r in df.to_numpy()]
    return "\n".join([head, sep, *rows])


def render_q1(roster: str) -> Path:
    d = stats_models_dir() / f"q1_{roster}"
    aov = pd.read_csv(d / "q1_rmanova.csv")
    con = pd.read_csv(d / "q1_contrasts.csv")
    desc = pd.read_csv(d / "q1_descriptives.csv").rename(columns={"index": "app"})
    out = [f"# Q1 rmANOVA report ({roster})", "",
           "- 단위: N/kg (손 EHF RMSE ÷ 박스 전체 질량). 피험자 평균 = cond×section×hand 칸 평균의 동일 가중 평균.",
           "- one-way rmANOVA (within = app, subject = sub), Greenhouse–Geisser 보정. 대비는 paired t, 보정은 Bonferroni·Holm (3개 대비 family).", "",
           "## 기술통계 (피험자 평균의 mean, SD)", md(desc[["DV", "app", "mean", "std"]]), "",
           "## rmANOVA", md(aov[["DV", "F", "ddof1", "ddof2", "p-unc", "p-GG-corr", "np2", "eps"]], 4), "",
           "## 대비 (평균 차이 [95% CI])",
           md(con[["DV", "contrast", "role", "mean_diff", "ci95_lo", "ci95_hi", "g_av", "p_unc", "p_bonferroni", "p_holm", "conclusion_differs"]], 4)]
    p = stats_reports_dir() / f"Q1_rmANOVA_report_{roster}.md"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return p


def _tost(t: pd.DataFrame) -> pd.DataFrame:
    t = t.copy()
    t["verdict"] = t["verdict"].map(VERDICT_KO).fillna(t["verdict"])
    return t[["family", "factor", "contrast", "by", "estimate", "SE", "df", "lo90", "hi90", "lo95", "hi95", "verdict", "demoted_to_simple"]]


def render_q2(roster: str) -> Path:
    m = stats_models_dir() / f"q2_{roster}"
    out = [f"# Q2 LMM report ({roster})", "",
           "- 모델 (LMM_Q2_PLAN §4.2): DV ~ tempo × load × section + hand + hand:section + height_z + bodymass_z "
           "+ (1|sub) + (1|sub:cond) + (1|sub:section) + (1|sub:hand) + (1|sub:cond_seg), REML, contr.sum, Satterthwaite df.",
           "- TOST: 90% CI가 (−Δ, +Δ) 안이면 동등. Δ는 §5.4에서 결과 열람 전 잠금. 판정 4분류 = 동등성(90% CI) × 차이(95% CI) 조합 (Lakens et al., 2018).",
           "- `demoted_to_simple` = True: 단순효과 중 하나라도 ±Δ를 벗어나 주변효과 TOST로 robustness를 선언하지 않음 (§4.3).", ""]
    for dv, delta in DELTA_LOCKED.items():
        k = SHORT[dv]
        P = lambda x: m / f"q2_{k}_{x}"  # noqa: E731
        sing = pd.read_csv(P("singular_log.csv"))
        out += [f"## {dv} (Δ = {delta:.3f} N/kg)", "",
                "### 랜덤 구조 축소 기록", md(sing[["step", "dropped", "random", "singular"]]), "",
                "### 분산 성분", md(pd.read_csv(P("variance_components.csv")), 4), "",
                "### Fixed effects (Satterthwaite)",
                md(pd.read_csv(P("anova_satterthwaite.csv"))[["term", "NumDF", "DenDF", "F value", "Pr(>F)"]], 4), "",
                "### EMM hand × section [95% CI]", md(pd.read_csv(P("emm_hand_section.csv"))), "",
                "### TOST", md(_tost(pd.read_csv(P("tost_satterthwaite.csv")))), "",
                "### IUT (family 전체가 ±Δ 안인가)", md(pd.read_csv(P("tost_iut_satterthwaite.csv"))), ""]
        kr = P("tost_kr.csv")
        if kr.exists():
            s, r = pd.read_csv(P("tost_satterthwaite.csv")), pd.read_csv(kr)
            out += [f"### Kenward–Roger 확인: 판정 불일치 {(s['verdict'] != r['verdict']).sum()} / {len(s)}", ""]
        sens = stats_models_dir() / f"q2sens_{roster}" / f"q2sens_{k}_log_ratio_tost.csv"
        if sens.exists():
            out += ["### 민감도: log 모델 비율 대비 (잠정, E4)", md(pd.read_csv(sens)), ""]
        sB = stats_models_dir() / f"q2sens_{roster}" / f"q2sens_{k}_B_anova.csv"
        if sB.exists():
            out += ["### 민감도 B: mass_norm within/between", md(pd.read_csv(sB)[["term", "NumDF", "DenDF", "F value", "Pr(>F)"]], 4), ""]
    b = stats_models_dir() / f"q2bias_{roster}"
    if b.exists():
        out += ["## Q2-bias (탐색): bias_L − bias_R, Vertical p025–p075", "",
                "- 부호: Vertical EHF는 음수(아래 방향). bias = postRiCTO − MeasuredEHF이므로 L − R > 0은 L 손의 측정 하중(절댓값)이 추정보다 상대적으로 큼을 뜻함.", "",
                md(pd.read_csv(b / "q2bias_singular_log.csv")[["step", "random", "singular"]]), "",
                md(pd.read_csv(b / "q2bias_anova_satterthwaite.csv")[["term", "NumDF", "DenDF", "F value", "Pr(>F)"]], 4), "",
                md(pd.read_csv(b / "q2bias_emm_section_LminusR.csv"), 3), ""]
    p = stats_reports_dir() / f"Q2_LMM_report_{roster}.md"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    return p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--roster", default="n7")
    ap.add_argument("--which", choices=["q1", "q2", "both"], default="both")
    a = ap.parse_args()
    if a.which in ("q1", "both"):
        print("[report]", render_q1(a.roster))
    if a.which in ("q2", "both"):
        print("[report]", render_q2(a.roster))


if __name__ == "__main__":
    main()
