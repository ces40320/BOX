# LMM Q2 / Q1 결과 종합 (W3-2)

- 작성: 2026-12-16 · 명단 n7 (SUB2 제외) · 단위 N/kg (박스 전체 질량 기준)
- 근거 산출물: `Analysis/Asymmetric/Statistics/reports/Q1_rmANOVA_report_n7.md`, `Q2_LMM_report_n7.md`, `models/q2_n7/q2_*_explain_E1E2.csv`
- 재현: `python run_statistics.py --mode q1` / `--mode q2` (`Codes/e_statistics`)
- 표기: **[사실]** = 산출물 수치 · **[해석]** = 판단 · **[추측]** = 미검증

---

## 1. 핵심 요약

1. **Q1 [사실]**: 7명 모두에서 postRiCTO의 Resultant vector RMSE가 가장 작음. 평균 HeavyHand 2.43, preRiCTO 2.16, postRiCTO 1.59 N/kg. postRiCTO − preRiCTO = −0.57 [95% CI −0.64, −0.50], postRiCTO − HeavyHand = −0.84 [−0.99, −0.68]. 개선은 Vertical에 집중됨(−0.89 N/kg, g_av −7.8). Horizontal은 −0.05 N/kg(g_av ≈ −0.1)로 개선이 거의 없음. Bonferroni와 Holm의 결론 차이 0/9.
2. **Q2 tempo·load [사실]**: 세 DV 모두 tempo(16 − 10)와 load(heavy − light)의 90% CI가 ±Δ 안에 있음. 단순효과(section별)도 모두 ±Δ 안이라 강등되지 않음. **[해석]** tempo와 load에 대한 robustness 주장 가능.
3. **Q2 section [사실]**: Resultant와 Horizontal에서 BC − AB 대비의 90% CI 하한이 −Δ를 넘음(Resultant −0.56 [90% −0.69, −0.43], Δ 0.676). 그래서 section은 강등 규칙이 적용되어 robustness 선언 불가. Vertical은 section 대비가 모두 ±Δ 안(최대 |차이| 0.14 N/kg).
   **[해석]** 이동 방향에 따른 오차 차이는 Horizontal 성분에서 나오고, Vertical(RiCTO가 개선한 성분)은 방향에 robust함.
4. **hand × section [사실]**: Resultant F(2, 881) = 267, Horizontal F = 308. AB에서는 L > R(2.04 vs 1.76), CA에서는 L < R(1.43 vs 1.67). **[추측]** global 좌표계에서 이동 방향에 따라 앞·뒤 손의 수평 하중 패턴이 달라지는 효과일 수 있음(D9 한계). 확인하려면 task-aligned 회전이 필요함.
5. **Q2-bias [사실]**: L − R bias(Vertical, p025–p075)의 section 효과 F(2, 16.9) = 13.1. 값은 AB +0.37 [0.19, 0.56], BC −0.18 [−0.37, 0.00], CA −0.13 [−0.31, 0.05] N/kg. 방향은 §7의 측정 분담비(AB에서 L 0.522, BC·CA에서 L < 0.5)와 같음(Vertical은 음수 방향이므로 bias > 0이면 측정 하중의 절댓값이 더 큼). **[해석]** α = 0.5 고정 가정이 AB에서 체계적 좌우 오차를 만든다는 근거. section × load 상호작용이 큼(F = 67) → 무거울 때 비대칭이 달라짐.
6. **KR 확인 [사실]**: Resultant의 TOST 판정이 Satterthwaite와 23/23 일치. 소요 시간 약 31초.

## 2. 사전 점검·진단

- **정밀도 점검 (§4.3) [사실]**: 주 family 대비의 90% CI 반폭은 Resultant 0.13–0.16(Δ 0.676), Vertical 0.02–0.13(Δ 0.376), Horizontal 0.13(Δ 0.543)임. 모두 Δ보다 작아 "판단 불가"가 예견되지 않았음.
- **singular**: Resultant와 Horizontal은 전체 랜덤 구조에서 non-singular. Vertical은 §3 참고. Q2-bias 모델은 `(1|sub)` = 0으로 singular(축소 순서 미정의).
- **w(t) 평탄성 사전 점검 (§4.5, 2026-12-16 추가 실시, `check_wt_flatness.py`)** [사실]:
  - p025–p075 전 구간에서 w ≥ 0.99인 사이클 비율: 전체 94.3% (AB 96.6%, BC 90.5%, CA 95.9%). 구간 내 w ≥ 0.99 점 비율 평균 99.5%.
  - 예외 1건이 두드러짐: SUB3 7kg_16bpm 3AB는 w_min = 0, 평균 w = 0.39 (운반 중 가중치가 0으로 떨어짐). 이 사이클은 Vertical RMSE 최대값(R 3.75, L 2.69 N/kg; 전체 중앙값 0.56)과 같은 사이클.
  - 계획의 대체 정의(w ≥ 0.99 점만 평균)로 bias 모델 재적합(`models/q2bias_wflat_n7`): section EMM L − R = AB +0.380 / BC −0.181 / CA −0.130 (원래 +0.373 / −0.182 / −0.130). section F 13.3 vs 13.1. → **bias 결론은 창 정의에 둔감함**.
  - 주의 [사실]: 이 점검은 bias 결과를 본 뒤 실시됨(계획은 "결과 보기 전"). 결론이 바뀌지 않아 실질 영향은 없으나 순서 이탈로 기록.
  - bias 모델의 `(1|sub)` 분산은 0(singular)이나 축소 대상 항이 없어 유지됨. L − R 차분이 피험자 오프셋을 제거하므로 예상된 결과임 [해석].
- **진단 그림 판독 (2026-12-16)** [사실]:
  - 잔차 QQ (Resultant): 중앙부는 직선, 양 꼬리가 무거움(특히 오른쪽). 최대 잔차 ≈ 0.85.
  - Residual vs fitted (세 DV 공통): fitted가 커질수록 산포 증가(이분산), loess가 fitted > 2에서 양(+)으로 휨 → 큰 오차 칸을 모델이 약간 과소예측.
  - 조건별 잔차 분산 최대/최소 비: Resultant ≈ 8배, Horizontal ≈ 11배, Vertical ≈ 40배(15kg_10bpm BC가 최소, 7kg_16bpm AB R이 최대).
  - Vertical의 극단 잔차(≈ +1.17)는 위 SUB3 7kg_16bpm 3AB 사이클.
  - 랜덤효과 QQ: sub:cond_seg 양 꼬리 이탈(같은 극단 사이클), sub:cond·sub:section 오른쪽 꼬리 약간 이탈. 수준 수가 7–21개라 판단력 제한.
  - [해석] RMSE는 양수·우편향 변수라 예상되는 패턴. 고정효과 점추정은 비교적 강건하나 SE/CI(→ TOST 판정)는 이분산에 영향을 받을 수 있음. 공식 확인 경로는 §4.6 log 모델(민감도, 현재 유보)이며, 이미 산출된 log 모델 판정이 가법 모델과 대체로 일치했음(§4 E4).

## 3. 계획 대비 이탈·발견 (결정 필요)

- **(F1) 축소 규칙 결함, Vertical [사실]**: singular 원인은 `(1|sub)` 분산 = 0인데, §4.2 규칙은 `(1|sub)`를 유지하고 `sub:hand`와 `sub:section`만 제거함. 그 결과 다음과 같이 됨.

| Vertical 모델 | AIC (REML) | hand R − L SE (df) | section CA − AB SE (df) |
|---|---|---|---|
| 전체 (singular, sub = 0) | −953.7 | 0.0178 (6) | 0.0220 (12) |
| 규칙 적용 후 (최종 사용) | −915.6 | 0.0060 (887) | 0.0140 (854) |

  hand와 section 검정이 사이클 잔차 df로 수행되어 SE가 과소추정됨. 다만 TOST 판정은 전체 모델로 다시 계산해도 같음(section CI가 Δ보다 훨씬 좁음). **제안**: 규칙을 "분산 0인 항부터 제거(설계상 `(1|sub)`이 0이면 boundary로 두고 유지)"로 바꾸고, Vertical은 전체 모델로 보고. 사전 지정 변경이므로 사용자 결정 필요.
- **(F2) 4분류 이름**: "meaningful difference"는 95% CI가 0을 제외하고 90% CI가 ±Δ를 벗어난 경우임(Lakens et al., 2018의 "different and not equivalent"). BC − AB처럼 CI가 Δ 경계에 걸친 경우도 포함되므로, 리포트에서는 "차이 있음 (동등 아님)"으로 표기함. "Δ보다 크다"는 뜻이 아님.
- **(F3) 구형성**: pingouin의 Mauchly 계산에서 0으로 나누기 경고가 남. GG ε는 정상 계산되었고 보고는 GG 기준.

## 4. E1–E4 검증 (§0, 사용자 미납득 항목)

- **E1 `(1|sub:section)`, `(1|sub:hand)` [사실, Resultant]**:

| 모델 | AIC (REML) | BC − AB SE (df) | R − L SE (df) |
|---|---|---|---|
| 전체 | **770.4** | 0.0725 (12) | 0.0475 (6) |
| − sub:hand | 883.4 | 0.0725 (12) | 0.0102 (887) |
| − sub:hand, − sub:section | 960.8 | 0.0239 (854) | 0.0102 (887) |

  분산 성분: sub:section 0.0166(8%), sub:hand 0.0076(4%) — 0이 아님. 두 항을 빼면 해당 대비의 SE가 3–5배 작아지고 df가 사이클 수로 부풀며, AIC도 크게 나빠짐. **[해석]** 두 항은 필요함. 빼면 TOST가 거짓 동등성 쪽으로 기움.
- **E2 random slope 폐기 [사실]**: v0.1 구조 `(1 + load_c + tempo_c | sub)`는 Resultant와 Vertical 모두 singular임(상관 −0.97, ±1). AIC도 더 나쁨(Resultant 777.9 vs 770.4). 다만 load 대비 SE는 0.093(df 18)에서 0.113(df 6)으로 커짐. **[해석]** slope는 추정 불가(singular)라 폐기가 타당함. 단 `(1|sub:cond)`만으로는 피험자별 load 효과 변동을 일부만 반영해 SE가 약 18% 작을 수 있음. 판정은 바뀌지 않음(load 90% CI는 slope 모델에서도 ±Δ 안).
- **E3 교호작용 강등 [사실]**: section이 Resultant와 Horizontal에서 강등됨. 주변효과 CA − AB, CA − BC는 단독으로는 "유의하나 무시 가능"이지만, 단순효과 BC − AB(16 bpm·light: −0.71 [90% −0.85, −0.56])가 −Δ를 넘음. **[해석]** 규칙이 의도대로 작동함. 주변효과만 봤다면 CA 관련 대비만 근거로 부분적 robustness를 말할 위험이 있었음.
- **E4 log 모델 비율 margin [사실]**: 비율 margin = 1 ± Δ/평균 RMSE는 Resultant 0.57–1.43, Vertical 0.40–1.60, Horizontal 0.62–1.38임. 판정은 가법 모델과 대체로 일치(Horizontal BC/AB만 margin 밖). **[해석]** Vertical의 평균 RMSE가 작아(0.63) 비율 margin이 ±60%로 지나치게 관대함 → 비율 margin은 해석이 직관적이지 않음. **제안**: log 모델은 진단용(가법 결론의 강건성 확인)으로만 두고 비율 TOST는 삭제.

## 5. 현행 SUBALL LMM과 대조

| 항목 | 현행 (`stats_lmm.py`, 2026-12-03 산출) | 새 Q2 모델 |
|---|---|---|
| DV | Resultant **크기** RMSE, N | 3D 벡터 오차 노름, N/kg |
| 데이터 | 3 app 합침, n = 8, 6072 행 | postRiCTO만, n = 7, 1780 행 |
| 하중 | `mass_norm_z` (체중과 혼재) | `load_level` 범주 (+ 민감도 B) |
| 랜덤 | `(1|sub)` → 분산 0, singular | 5개 항, non-singular (Resultant) |
| 검정 | Wald z (statsmodels) | Satterthwaite (+ KR 확인), emmeans, TOST |
| 결론 형태 | 효과 유의성 (모두 *** ) | 효과 크기 vs Δ (robustness) |

- **[해석]** 현행 모델은 사이클을 독립 관측으로 다뤄 모든 효과가 극단적으로 유의했음(pseudoreplication). 새 모델은 피험자 수준의 df(6–18)로 검정함.

## 6. 민감도 B (상대 부하 within/between) [사실]

- Resultant와 Horizontal: `mass_norm_within` 효과 F ≈ 10.4–10.6(p < .005), `mass_norm_between` 효과 없음(p > .4). 주모델의 load 효과 방향(heavy에서 N/kg 오차가 작음)과 일치함.
- **[해석]** 하중 효과는 피험자 간 체격 차이가 아니라 피험자 안의 상대 하중 변화에서 나옴. 현행 `mass_norm_z`가 피험자 분산을 흡수했다는 D4 추정과 부합함(인과 확인은 아님).

## 7. 구간별 탐색 분석: onset p000–p024 / offset p075–p100 (2026-12-17, 사후 추가)
- 배경: p025–p075는 postRiCTO w(t) ≈ 1이라 앱 차이가 작음. RiCTO 램프가 작동하는 접촉 시작·종료 구간을 따로 봄. 사전 계획에 없는 **탐색 분석**이며 공식 결론(§1)을 대체하지 않음.
- 구현: `build_q2_phase.py` (시계열에서 구간 RMSE·bias·Δ 재계산; 전체 구간 재계산이 RMSE_all_apps와 max |diff| 2e-14로 일치), `stats_q1_rmanova.py --phase`, `run_q2_models.py --phase` (KR 생략, 민감도 없음). 구간 경계는 기존 `RMSE_QUARTILES` q1·q4와 동일.
- Δ: TOST는 잠금 Δ(전체 구간) 사용. 같은 정의의 구간별 Δ는 Resultant onset 0.677 / offset 0.628, Vertical 0.386 / 0.385, Horizontal 0.508 / 0.453 (잠금값 0.676 / 0.376 / 0.543과 근접).

### 7.1 Q1 (postRiCTO − preRiCTO, N/kg [95% CI]) [사실]
| DV | 전체 | onset | offset |
|---|---|---|---|
| Resultant | −0.57 [−0.64, −0.50] | −0.74 [−0.87, −0.62] | −1.18 [−1.30, −1.07] |
| Vertical | −0.89 [−1.00, −0.77] | −1.14 [−1.33, −0.95] | −1.47 [−1.61, −1.33] |
| Horizontal | −0.05 [−0.07, −0.04] | −0.08 [−0.13, −0.02] | −0.13 [−0.15, −0.11] |
- [해석] RiCTO의 개선은 램프 구간, 특히 offset(내려놓기)에서 가장 큼. 전체 RMSE는 평탄 구간이 섞이며 희석됨.

### 7.2 Q2 TOST (주 family, 90% CI vs 잠금 Δ) [사실]
- Resultant: 전체에서 문제였던 BC − AB(−0.56, Δ 초과)가 onset에서는 +0.07로 동등, offset −0.43. onset은 CA가 AB·BC보다 큼(+0.41/+0.34). tempo·load는 세 구간 모두 ±Δ 안.
- Vertical: 전체에서는 단순효과 0/18이 Δ 밖이었으나 onset 5/18, offset 2/18이 Δ 밖. onset의 tempo·load는 판단 불가(CI 폭 증가). → 전체 구간의 Vertical 강건성은 평탄 구간이 섞여 생긴 면이 있음 [해석].
- Horizontal: 의미 있는 차이가 구간마다 다른 대비에서 나타남(onset CA − AB/BC, offset BC/CA − AB).
- hand × section F: Resultant 267(전체) → 82(onset) → 4(offset); Horizontal 308 → 101 → 4. → 손 × 방향 교호작용은 주로 평탄·onset 구간의 현상 [사실].

### 7.3 bias L − R (Vertical, section EMM [95% CI]) [사실]
| 구간 | AB | BC | CA |
|---|---|---|---|
| p025–p075 | +0.37 [+0.19, +0.56] | −0.18 [−0.37, 0.00] | −0.13 [−0.31, +0.05] |
| onset | −0.30 [−0.49, −0.12] | +0.16 [−0.02, +0.35] | −0.03 [−0.22, +0.16] |
| offset | −0.11 [−0.39, +0.17] | +0.16 [−0.12, +0.44] | +0.02 [−0.26, +0.30] |
- [해석] onset에서 AB·BC 부호가 평탄 구간과 반대. w(t)는 좌우 공통이지만 실제 측정 하중은 좌우 손이 박스를 잡는 시점이 다를 수 있어, 램프 구간의 L − R bias에는 α 가정 외에 좌우 접촉 타이밍 차이가 섞임(추측). 따라서 α 분담 가정의 검정에는 평탄 구간(p025–p075) bias를 쓰는 기존 설계가 맞고, onset·offset bias는 보조 기술로만 해석.

### 7.4 F1 관련 [사실]
- Vertical 모델은 onset에서도 singular → sub:hand·sub:section 제거(전체와 동일). offset에서는 비singular로 전체 랜덤 구조 유지.

## 8. 한계 (Limitations)
- **F1 결정 (2026-12-17, 사용자)**: 사전 축소 규칙(§4.2)을 **유지**함. 사후에 규칙을 바꾸면 사전 고정 원칙을 깨기 때문.
  - 한계로 기록: Vertical 모델은 `(1|sub)` 분산이 0이라 singular였으나, 규칙상 `sub:hand`·`sub:section`이 제거됨. 이로 인해 hand·section 대비의 SE가 작고 df가 커서(예: hand SE 0.006, df 887 vs 전체 모델 0.018, df 6) **Vertical의 hand·section 검정은 anti-conservative**함. 같은 문제가 onset 구간 Vertical에도 있음.
  - TOST 판정은 전체 랜덤 구조로 적합해도 바뀌지 않음(§3 F1 표). 따라서 Vertical robustness 결론은 유지하되, hand·section의 p값·CI는 과소추정 가능성을 함께 보고.
  - 향후 연구에서는 축소 규칙을 "분산이 0인 항부터 제거"로 사전 지정하는 것을 권장.
- **사후 탐색 분석**: w(t) 점검은 bias 결과 열람 후 실시, onset/offset 구간 분석은 계획 외 추가 (§2, §7).
- **이분산·꼬리**: 진단 그림상 잔차 이분산이 있으며, 확인용 log 모델(민감도)은 유보 상태 (§2).
