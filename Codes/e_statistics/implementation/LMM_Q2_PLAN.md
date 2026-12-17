# LMM Q2 (RiCTO robustness) + Q1 (app comparison) — 실행 계획

- 작성: 2026-12-16 (Claude Code 세션)
- 상태: **v1.0 APPROVED (2026-12-16)** — agy 리뷰 일부 반영(§9-0), R1–R5 기각·Obsidian 보류 기록(§9-1), codex 리뷰 생략(사용자 결정)
- 구현 세션 안내: **§0을 먼저 읽고** Wave 0부터 순서대로 진행.
- 위치: `Codes/e_statistics/implementation/LMM_Q2_PLAN.md` (RiCTO 브랜치, W0-2에서 worktree 초안을 옮김).
- 대체 대상: `stats_lmm.py::fit_lmm_ehf_rmse` (현행 SUBALL LMM). 현행 산출물은 비교용으로 남김.
- 관련 문서 (RiCTO 브랜치): `LMM_ANALYSIS_PLAN.md`, `LMM_DESIGN.md`, `../research/LMM_LITERATURE_NOTES.md`

---

## 0. 구현 세션용 요약 (새 채팅에서 이 문서만 보고 시작할 수 있게)

- 작업 위치: 메인 checkout `C:\Users\ok\Documents\GitHub\BOX` (브랜치 `RiCTO`). 이 문서는 W0-2에서 그 checkout의 `Codes/e_statistics/implementation/LMM_Q2_PLAN.md`로 복사.
- 순서: W0-1 → W0-2 → W0-3 → (W1 병렬) → W1 게이트 → W2 → W3. 병렬/순차 규칙은 §8.
- 커밋: wave 단위, 기능별, prefix `add:`/`update:`/`fix:`/`chore:`. 서브에이전트는 커밋 금지. **W0-1 커밋 범위(특히 분석 산출물 xlsx)는 사용자에게 먼저 확인.**
- 핵심 결정 한 줄 요약: N/kg(박스 전체 질량) · n = 7 · postRiCTO만 Q2 · 주 DV = 3D 벡터 오차 노름 · fixed = tempo × load × section + hand + hand:section + 체중·신장 z · random = sub, sub:cond, sub:section, sub:hand, sub:cond:seg · Satterthwaite(주)/KR(확인) · Δ = MeasuredEHF LOO RMSD 중앙값 × 1 · TOST 90% CI · Q1 = 피험자 평균 rmANOVA + Bonferroni·Holm 병기.
- 사용자가 **아직 완전히 납득하지 않은 항목** (구현은 하되, 결과와 함께 설명·검증 예정 → W3-2에 포함):
  - (E1) 랜덤 효과 `(1|sub:section)`, `(1|sub:hand)` 추가 이유
  - (E2) random slope 폐기 이유
  - (E3) TOST 교호작용 강등 규칙
  - (E4) log 모델의 비율 margin (구현 후 유지/삭제 결정)
- 사용 금지 표기: 약어 `H` (항상 `Horizontal`), 앱 이름 규칙은 프로젝트 `CLAUDE.md` 따름.

---

## 1. 연구 질문

| 질문 | 내용 | 방법 |
|---|---|---|
| **Q2 (주 질문)** | postRiCTO의 EHF 추정 오차가 tempo, load, 동작 방향(section), hand에 따라 **어떻게, 얼마나** 변하는가. 조건 간 변화가 실용적으로 무시 가능한가(robustness) | LMM + emmeans + TOST |
| Q2-bias (탐색) | α = 0.5 고정 질량 분담 가정이 section별 실제 좌우 분담 비대칭을 놓쳐 생기는 손별 체계적 오차가 있는가 | Vertical signed bias LMM |
| Q1 (보조) | postRiCTO가 HeavyHand, preRiCTO보다 오차가 작은가 | 피험자 평균 → one-way rmANOVA + 사후 대비 |

---

## 2. 결정 기록 (Decision log)

| # | 결정 | 근거 / 비고 |
|---|---|---|
| D1 | 종속변수 단위는 **N/kg (손 EHF ÷ 박스 전체 질량)**. 박스 절반 질량이 아님 | SUBALL 그림과 동일 기준 (`figure_outputs.py:246-260`). 현행 통계 `RMSE_full`은 N이라 그림과 불일치했음 |
| D2 | 박스 질량 파싱 실패 시 **에러** | `box_mass_from_condition`(`run_ricto.py:375-378`)은 실패 시 조용히 7.0 kg 반환. 통계 경로에서는 사용하지 않고 엄격 파서 사용 |
| D3 | load는 **`load_level` (light / heavy) 범주형**이 공식 분석 (방안 A) | heavy = 15 kg(SUB1,2,7,8) 또는 10 kg(SUB3–6, 실험 윤리상 하향). heavy 절대 질량은 성별·체중과 confounded → 분리 불가, limitation으로 명시 |
| D4 | 민감도 분석 B: 상대 부하 `mass_norm = 박스/체중`을 **within (피험자 평균 편차) / between (피험자 평균)**으로 분해 | 현행 `mass_norm_z`는 피험자 특성(체중)과 섞여 random intercept 분산을 흡수 → singular 원인으로 추정 |
| D5 | 분석 명단: **n = 7 (SUB2 제외)** 주분석. 명단은 인자로 받음 | SUB2 RiCTO 재보정 전 |
| D6 | 동작 방향 `section` (AB/BC/CA)은 **fixed effect** | 연구자가 설계한 특정 수준, 수준별 효과가 관심사, 3수준으로는 분산 추정 불가 |
| D7 | `hand` 주효과 + **hand × section** 포함. 목적은 좌우 평균 차이가 아니라 **α = 0.5 고정 가정의 방향별 실패 검정** | RiCTO 손별 식 `EHF_hand = w(t)·0.5·m_box·(g − a_hand)` (`ricto_ehf.py:82-88`, `ricto_config.py:8`). 측정 분담비 L/(L+R)은 AB 0.522, BC 0.488, CA 0.485 (8명 일관). §7 참고 |
| D8 | 체중·신장 z-score covariate 포함. **trial 순서는 제외** (모델·민감도 모두) | 순서 counterbalance, 학습효과 없음 가정. Methods에 counterbalance 사실만 기술 |
| D9 | 축 구성: 추론(LMM·TOST)은 **Resultant 수준 주분석 + Vertical, Horizontal 보조**. AP/ML은 기술통계·그림만 (보충자료), global 좌표계 한계 명시 | EHF는 lab(global) 좌표계 (`ricto_ehf.py:78-80`). AP/ML의 section 효과에는 알고리즘 효과와 이동 방향 투영 효과가 섞임 |
| D10 | Resultant 수준 주 종속변수 = **3D 벡터 오차 노름** `RMSE_Resultant_vector = sqrt(RMSE_ML² + RMSE_Vertical² + RMSE_AP²)`. 현행 크기(magnitude) 곡선 RMSE는 `RMSE_Resultant_magnitude`로 기술통계 보고 | 크기 RMSE는 방향 오차를 숨김. 벡터 노름은 좌표계 회전 불변. 사용자 확인 완료 (2026-12-16). 결과는 **스칼라 1개/사이클** (방향 벡터가 따로 출력되는 것 아님; 축별 RMSE 3개는 기존처럼 별도 열) |
| D11 | 수평 성분 = `RMSE_Horizontal_vector = sqrt(RMSE_AP² + RMSE_ML²)` (수평 벡터 오차 노름). **약어 H 금지, 코드·리포트 모두 `Horizontal` 풀네임** | 수직축 회전 불변 + 방향 오차 포함. task-aligned 회전(along-path/perpendicular)은 보류(향후 보충) |
| D12 | Equivalence margin Δ = MeasuredEHF의 **within-condition cycle-to-cycle variability**, **leave-one-out 평균 곡선 기준 RMSD**로 정량화 (§5) | 사이클 쌍 RMSD는 √2σ를 추정 → Δ가 약 41% 넓어짐(관대). 자기 포함 평균은 σ√(1−1/n)로 과소추정 |
| D13 | Δ는 **Q2 결과를 보기 전에 확정**하고 이 문서에 값 기록 | 결과 보고 margin 조정 방지 |
| D14 | `MeasuredEHF/AP/SUB7_L.csv`, `SUB7_R.csv` (2026-09-12, section 미분리 legacy 132행)는 **모든 glob에서 명시적 제외** | 파일명 패턴 `SUB{n}_{L|R}_{AB|BC|CA}.csv`만 허용하는 strict glob 사용 |
| D15 | LMM은 **R (jamovi 번들 R 4.4.1: lme4, lmerTest, emmeans, pbkrtest)**. Q1 rmANOVA는 **Python pingouin** | Satterthwaite(주) / Kenward–Roger(확인) df 필요. Rscript 경로·libPaths는 환경변수로 (하드코딩 금지) |
| D16 | 다중비교: Q1 사후 대비는 **Bonferroni와 Holm 둘 다 산출**. 결론이 갈리면 채택 방식 논의 | 효과 크기가 커서 결론 차이 없을 것으로 추측 (미검증) |
| D17 | Q2 TOST: "모든 대비가 ±Δ 안" 주장은 **intersection–union test → 보정 없음** (Berger, 1982, *Technometrics*, doi:10.1080/00401706.1982.10487790). 차이 검정(어떤 조건에서 차이가 **있다**)에는 Holm | |
| D18 | 수평 성분 방어 문헌: Karatsidis et al. 2017 (doi:10.3390/s17010075), Diaz et al. 2024 (doi:10.1242/jeb.246649), Faber et al. 2018 (doi:10.1016/j.jbiomech.2017.10.006, 비교 기준). **Churchill (ISBS 2012/2016)은 제외** — 회전 방법을 학회판에서만 확인 | 사용자 지시 |
| D20 | **N/kg 분모 효과 민감도(원단위 N 재적합)는 하지 않음** | 사용자 결정: 선행연구가 박스 전체 질량 기준 N/kg으로 보고했고, 박스 전체 하중 정량화가 목적. agy 리뷰 #5 기각 |
| D21 | Δ 배수 = **1 × σ** (LOO RMSD 중앙값). 0.5σ 산출 안 함 | R4 기각 (§9-1) |
| D19 | 현행 SUBALL LMM singular fit은 **해결된 적 없음** (경고 표시만, 커밋 `9521322`). n = 3/7/8 모두 피험자 분산 0 | git 이력 + Obsidian + 12-02 발표자료 확인. 예비 확인: N/kg + postRiCTO 단독 + `(1|sub)`에서 분산 0.183, 잔차 0.163 (singular 아님) |

---

## 3. 변수 정의 (interface contract — 모든 병렬 작업이 이 스키마를 따름)

### 3.1 Q2 long table `Statistics/long/q2_long_{roster}.csv`

한 행 = 피험자 × cond × seg × hand (app = postRiCTO 고정. Q1용 테이블은 app 열 추가).

| column | type | 정의 |
|---|---|---|
| `sub` | str | `SUB1` … |
| `cond` | str | `7kg_10bpm` 등 |
| `seg` | str | `1AB` 등 |
| `cond_seg` | str | `{sub}_{cond}_{seg}` (random effect 키) |
| `section` | cat | AB / BC / CA |
| `hand` | cat | L / R |
| `tempo_bpm` | cat | 10 / 16 |
| `box_mass_kg` | float | 엄격 파싱 (D2) |
| `load_level` | cat | light (7 kg) / heavy (10 또는 15 kg) |
| `heavy_mass_kg` | float | 피험자의 heavy 질량 (10/15), 기술용 |
| `body_mass_kg`, `height_mm` | float | SUB_Info |
| `bodymass_z`, `height_z` | float | 분석 명단 기준 피험자 수준 z-score |
| `mass_norm_within`, `mass_norm_between` | float | D4 |
| `RMSE_ML_Nkg`, `RMSE_Vertical_Nkg`, `RMSE_AP_Nkg` | float | 축별 RMSE ÷ box_mass_kg |
| `RMSE_Resultant_vector_Nkg` | float | D10 |
| `RMSE_Resultant_magnitude_Nkg` | float | 현행 Resultant RMSE ÷ box_mass_kg (기술통계) |
| `RMSE_Horizontal_vector_Nkg` | float | D11 |
| `bias_Vertical_Nkg` | float | mean(postRiCTO − MeasuredEHF), Vertical, **p025–p075** 구간 ÷ box_mass_kg. `# ASSUMPTION`: 접촉 중간 구간 (α 가정이 작동하는 운반 구간; 양 끝은 w(t) 타이밍 오차 지배) |

- 벡터 노름 계산 조건: 세 축 RMSE가 **같은 cond·seg·hand의 같은 101점 시간축**에서 계산되었음을 검증 (행 키 일치 assert).
- `sqrt(mean(‖e‖²)) = sqrt(Σ_axis RMSE_axis²)` 항등식 사용 → 시계열 재계산 불필요. 단 W1-A에서 1개 피험자로 시계열 직접 계산과 일치 확인.

### 3.2 Q1 table `Statistics/long/q1_subject_means_{roster}.csv`

피험자 × app (HeavyHand / preRiCTO / postRiCTO) 평균. 평균 범위 = 해당 피험자의 모든 cond·section·hand·cycle. 종속변수는 3.1의 RMSE 열들과 동일 이름.

### 3.3 Δ table `Statistics/margin/delta_rmsd_{roster}.csv`

한 행 = 피험자 × cond × section × hand × seg(제외된 사이클 c). 열: `RMSD_ML_Nkg`, `RMSD_Vertical_Nkg`, `RMSD_AP_Nkg`, `RMSD_Resultant_vector_Nkg`, `RMSD_Horizontal_vector_Nkg`, `n_cycles`. 칸 수준 요약표(`delta_summary`)에 비교용 `sigma_hat_pointwise_{axis}_Nkg` = sqrt(mean_t s²(t)) 추가.

---

## 4. 분석 사양

### 4.1 Q1 (Python, pingouin)
1. 3.2 테이블, 종속변수 Resultant vector (주), Vertical, Horizontal (보조). **피험자 평균은 cond × section × hand 칸 평균을 먼저 구한 뒤 칸 동일 가중 평균** (칸별 사이클 수 불균형 영향 제거, 리뷰 #10).
2. one-way rmANOVA (within = app, subject = sub), Greenhouse–Geisser 보정 보고.
3. 사후 대비: **계획 대비 2개** (postRiCTO − preRiCTO, postRiCTO − HeavyHand) + 참고용 preRiCTO − HeavyHand. Bonferroni·Holm 둘 다 (D16).
4. 보고: 평균 차이 [95% CI] (N/kg), d_av (또는 Hedges' g_av), p (두 보정).
- 기존 `stats_rm_anova.py`의 `pg.rm_anova` / `pg.pairwise_tests` 호출 방식 재사용. 단 subject = `sub` (기존은 cycle 단위 `unit` → pseudoreplication).

### 4.2 Q2 주모델 (R) — v0.2 (agy 리뷰 #1 반영)
```r
RMSE_Resultant_vector_Nkg ~ tempo_bpm * load_level * section + hand + hand:section
                            + height_z + bodymass_z     # D8 유지 (R2 기각)
                            + (1 | sub) + (1 | sub:cond) + (1 | sub:section) + (1 | sub:hand)
                            + (1 | sub:cond:seg)
```
- 랜덤 구조 근거: section·hand는 피험자 안에서 변하는 요인 → `(1|sub:section)`, `(1|sub:hand)` 없이는 section·hand 효과가 피험자(df ≈ 6) 대신 사이클 잔차(df 수백)로 검정되어 SE·CI 과소추정 → TOST 거짓 동등성 위험. `(1|sub:cond)`는 피험자별 tempo × load 칸 변동을 이미 흡수.
- **random slope (`load_c`, `tempo_c`)는 시도하지 않음**: `(1|sub:cond)`와 역할이 겹쳐 singular 재발 위험 (v0.1 절차 폐기).
- Singular 판정 `lme4::isSingular()`. singular면 사전 순서로 축소: `(1|sub:hand)` → `(1|sub:section)` 제거, 각 단계 기록. `(1|sub)`, `(1|sub:cond)`, `(1|sub:cond:seg)`는 유지 (설계 구조).
- Contrast coding: `contr.sum`. 결과 해석은 emmeans로.
- REML 적합. df: **Satterthwaite 주, Kenward–Roger 확인** (D15, R3 기각). KR 실행 시간이 과도하면(예: > 30분/모델) KR 확인은 주 DV에만 수행하고 기록.
- 진단: 잔차 QQ, residual vs fitted, random effect QQ, 조건별 잔차 분산.
- 보고:
  - Fixed effect omnibus (F, df, p)
  - emmeans: tempo × load × section 12칸, hand × section 6칸의 EMM [95% CI]
  - 분산 성분: sub / sub:cond / sub:section / sub:hand / sub:cond:seg / residual 및 비율
  - (v0.2 삭제) marginal / conditional R² 수동 구현 — 중첩 랜덤 구조에서 오류 위험, TOST 결론에 불필요
- (v1.0 삭제) 원단위 N 민감도 — D20.

### 4.3 Q2 robustness (TOST)
- 대비 family (사전 고정):
  - **주 family (5개)**: tempo 16 − 10, load heavy − light, section BC − AB, CA − AB, CA − BC (다른 요인 평균)
  - 보조 family: 각 tempo × load 칸 안의 section 대비, 각 section 안의 tempo·load 대비 (interaction 반영)
- 각 대비의 **90% CI**가 (−Δ, +Δ) 안이면 동등 (TOST, α = .05). 95% CI도 함께 보고.
- 판정 문구: 동등 / 유의하나 무시 가능 / 판단 불가 / 의미 있는 차이 (CI 위치 4분류).
- **교호작용 강등 규칙 (사전 고정, 리뷰 #3)**: 어떤 요인 X에 대해, X를 포함한 교호작용의 단순효과 대비 중 하나라도 90% CI가 ±Δ를 벗어나면 X의 주변효과(marginal) TOST로 robustness를 선언하지 않고 **단순효과 family 결과로 판정**. 이유: 반대 방향 단순효과가 평균에서 상쇄되어 거짓 동등성이 나올 수 있음.
- IUT 범위: 무보정은 "family **전체**가 ±Δ 안"이라는 전역 주장에만 적용. family 일부만 동등하다고 말할 때는 개별 결과로 서술하고 전역 robustness 주장은 하지 않음.
- 정밀도 사전 점검 (리뷰 #11): 예비 적합으로 대비의 예상 90% CI 반폭을 계산해 Δ와 비교 → CI 반폭 ≥ Δ이면 "판단 불가"가 예견되므로 W2-B 전에 보고.

### 4.4 Q2 보조 축
- 동일 모델·절차를 `RMSE_Vertical_Nkg`, `RMSE_Horizontal_vector_Nkg`에 적용. Δ도 축별로 대응되는 RMSD 사용.

### 4.5 Q2-bias (탐색) — v0.2 (리뷰 #6 반영)
- 종속변수: **사이클 내 좌우 bias 차이** `bias_diff_LR_Vertical_Nkg = bias_L − bias_R` (사이클당 1행). 공통 가중치 w(t)의 타이밍 오차가 좌우에서 상쇄되어 α = 0.5 분담 가정만 남김.
```r
bias_diff_LR_Vertical_Nkg ~ section + tempo_bpm + load_level
                            + section:tempo_bpm + section:load_level
                            + (1 | sub) + (1 | sub:cond) + (1 | sub:section)
```
- 관심 항: section 주효과 (α 가정의 방향별 실패). emmeans로 section별 L − R bias [95% CI].
- 사전 점검: p025–p075 구간에서 postRiCTO w(t)가 실제로 평탄(≈ 1)한지 확인하고 비율 보고. 평탄하지 않으면 구간을 w(t) ≥ 0.99인 구간으로 재정의 (Δ 잠금과 무관, 결과 보기 전 결정).
- 해석: section별 L − R bias가 측정 분담비 비대칭(§7)과 같은 방향이면 α 최적화 필요 근거.
- 손별 bias(`bias_Vertical_Nkg`)는 기술통계로만 보고.

### 4.6 민감도 분석
- B (D4): `load_level` 대신 `mass_norm_within + mass_norm_between` (+ tempo, section, hand 상호작용은 주모델과 대응). **`bodymass_z`와 동시 투입 금지** (`mass_norm_between`과 강한 공선성).
- log(RMSE) 모델 (진단에서 우편향·이분산이 클 때): log 척도 차이는 비율이므로 **비율 동등성 기준**으로 해석. 비율 margin = 1 ± Δ / (postRiCTO 전체 평균 RMSE), Δ 잠금 시 함께 고정. **잠정(E4)**: 구현 후 사용자 설명을 거쳐 유지/삭제 결정.
- 현행 모델(`stats_lmm.py`)과 결과 대조표 (무엇이 바뀌었는지).

---

## 5. Δ 정의 (equivalence margin)

### 5.1 정의
같은 피험자 s · cond k · section j · hand h 안의 사이클 c = 1…n에 대해, 각 축 a별로

$$\text{RMSD}_{c,a} = \sqrt{\frac{1}{101}\sum_{t=0}^{100}\Big(F_{c,a}(t) - \bar F_{(-c),a}(t)\Big)^2}, \qquad \bar F_{(-c),a} = \frac{1}{n-1}\sum_{d\ne c} F_{d,a}$$

- F: MeasuredEHF 시계열 (`EHF/MeasuredEHF/{axis}/SUB{n}_{L|R}_{sec}.csv`, p000–p100) ÷ box_mass_kg.
- 벡터 버전: `RMSD_Resultant_vector = sqrt(Σ_a RMSD_a²)`, `RMSD_Horizontal_vector = sqrt(RMSD_AP² + RMSD_ML²)`.
- n < 4인 칸은 제외하고 개수 기록.

### 5.2 요약 → Δ
- Δ_DV = 모든 칸의 RMSD **중앙값** (주). 평균, 25/75 percentile, 피험자별 중앙값 분포 함께 보고.
- `# ASSUMPTION`: 중앙값 사용 (이상치 사이클에 강건). 리뷰 의견에 따라 변경 가능 — **Q2 실행 전에만**.
- 선행 연구 근거: `research/DELTA_MARGIN_LITERATURE.md` (W1-E). force 추정 분야에서 cycle-to-cycle 변동을 TOST margin으로 쓴 선례는 찾지 못함(Crossref 검색 범위) → typical error/SEM 원리(Hopkins 2000; Weir 2005)에서 유도한 자체 정의로 서술. LOO RMSD ≈ 1.05–1.12·SEM, MDC95의 약 40%.

### 5.4 Δ 잠금 값 (W2-Δ, 2026-12-16 — 이후 변경 금지, D13)
- 출처: `compute_delta_rmsd.py --roster n7` → `Statistics/margin/delta_overall_n7.csv`. n7, 168칸, 1780 사이클 행, n < 4 제외 칸 0. Q2 조건별 결과 열람 전에 잠금.
- Δ = 1 × LOO RMSD 중앙값 (D21). 단위 N/kg.

| DV (Q2) | Δ (N/kg) | 평균 | p25–p75 | 피험자별 중앙값 min–max |
|---|---|---|---|---|
| RMSE_Resultant_vector_Nkg (주) | **0.676** | 0.748 | 0.530–0.891 | 0.459–0.887 |
| RMSE_Vertical_Nkg | **0.376** | 0.415 | 0.295–0.492 | 0.306–0.455 |
| RMSE_Horizontal_vector_Nkg | **0.543** | 0.606 | 0.407–0.731 | 0.325–0.723 |
| (참고) ML / AP | 0.406 / 0.324 | | | |

- 코드 입력용 정밀값: Resultant_vector 0.6758952510626159, Vertical 0.37603494942335997, Horizontal_vector 0.5428250376803994.
- W1-E 권고 중 0.5σ 민감도는 D21(R4 기각)과 충돌하여 미반영. MDC95(2.77σ) 병기 여부는 미결 §9-8.

### 5.3 혼동 방지 (용어 고정)
| 이름 | 비교 대상 | 의미 | 기댓값 |
|---|---|---|---|
| **Estimation RMSE** (기존 `RMSE_full`) | 같은 사이클의 추정 곡선 vs 측정 곡선 (F̂_c vs F_c) | 알고리즘 추정 오차 | — |
| **Cycle-to-cycle RMSD (LOO)** — Δ에 사용 | 사이클 c의 측정 곡선 vs 나머지 사이클 평균 곡선 | 측정 힘 자체의 자연 변동 σ | ≈ σ·√(1 + 1/(n−1)) |
| Pairwise cycle RMSD (사용 안 함) | 서로 다른 두 사이클의 측정 곡선 | 두 사이클 편차의 합 | ≈ σ·√2 |
| In-sample mean RMSD (사용 안 함) | 사이클 c vs 자기 포함 평균 | σ 과소추정 | ≈ σ·√(1 − 1/n) |

- 기존 Estimation RMSE는 "사이클 쌍"이 아니라 **같은 사이클 안에서 추정–측정 쌍**임. Δ용 RMSD와 이름·열 이름을 섞지 않음 (`RMSE_*` vs `RMSD_*`).

---

## 6. 산출물 위치
- 코드: `Codes/e_statistics/` (새 파일), R은 `Codes/e_statistics/R/`
- 데이터: `Analysis/Asymmetric/Statistics/{long,margin,models,reports}/` — 파일명에 `q1_`, `q2_`, roster 태그(`n7`) 포함, 현행 산출물 덮어쓰지 않음
- 리포트: `Statistics/reports/Q2_LMM_report_{roster}.md`, `Q1_rmANOVA_report_{roster}.md`

---

## 7. 손별 분담비 (D7 근거) — 재현 스크립트로 고정할 것

| section | MeasuredEHF L/(L+R) mean (SD) | postRiCTO L/(L+R) mean (SD) |
|---|---|---|
| AB | 0.522 (0.022) | 0.501 (0.004) |
| BC | 0.488 (0.015) | 0.498 (0.004) |
| CA | 0.485 (0.018) | 0.494 (0.005) |

- 산출: Vertical, 접촉 중간 구간 p025–p075 평균, SUB1–8, 1012 trial (서브에이전트 임시 계산 — **스크립트화 전이라 미고정**).
- postRiCTO가 정확히 0.5가 아닌 이유: 질량 분담 α = 0.5와 가중치 w(t)는 좌우 공통이므로, 좌우 차이는 오직 각 손의 Body Kinematics hand body 가속도 `a_hand`(`ricto_ehf.py:46-52`, BK `pos_global` 2회 미분)의 수직 성분 차이 `(g − a_y,L)` vs `(g − a_y,R)`에서 생김. 운반 중 두 손 수직 가속도 차이가 작아 0.494–0.501에 묶임. 실제 분담 비대칭(파지 위치·몸통 회전에 따른 하중 이동)은 질량 항이 고정이라 반영되지 않음.

---

## 8. 작업 분해 — 병렬 / 순차

원칙:
- v0.2 추가 (리뷰 #8):
  - **공통 입력 유틸 `stats_inputs.py`를 W0-3에서 먼저 고정**: strict glob(D14), 엄격 질량 파서(D2), roster 필터, `(sub, cond, seg, hand)` 키 생성. W1-A·W1-B·W1-D는 모두 이 유틸만 사용 (파서 기준 불일치 방지).
  - **W1 종료 게이트**: W1-A·W1-B·W1-D 산출물의 `(sub, cond, seg, hand)` 키 집합 일치 검증 + 결측·n < 4 칸 감사표 (`long/cell_audit_n7.csv`).
  - **Δ 잠금 전 blinding**: W1-A는 조건별 RMSE 요약·그림을 출력·보고하지 않음 (long table만 생성). 조건별 결과는 W2-Δ 이후에만 열람.
- 각 작업은 **자기 새 파일만** 생성. 공유 파일(`run_statistics.py`, `render_stats_report.py`, `README.md`, `stats_lmm.py`)은 메인 세션만 Wave 3에서 수정.
- 서브에이전트는 커밋하지 않음. 커밋은 메인 세션이 wave 단위로 기능별 수행.
- 모든 작업은 §3 스키마를 계약으로 사용. 스키마 변경은 메인 세션만.

### Wave 0 — 순차 (메인 세션)
| ID | 작업 | 완료 조건 |
|---|---|---|
| W0-1 | 메인 checkout(RiCTO) 미커밋 변경 검토 후 기능 단위 커밋. **`run_ehf_analysis.py`, `analysis_utils.py` 변경은 이번 작업 입력에 영향 → 내용 확인 필수** | `git status` 깨끗 (분석 산출물 xlsx 등 커밋 여부는 사용자 확인) |
| W0-2 | (승인 완료 v1.0) 이 문서를 RiCTO checkout 같은 경로로 복사 후 커밋 `add: LMM Q2 plan v1.0` | 파일 존재 확인 |
| W0-3 | `stats_inputs.py` 공통 유틸 작성·테스트 (strict glob, 엄격 파서, roster, 키) — W0-1에서 확인한 `run_ehf_analysis.py` 변경이 입력 CSV 재생성을 요구하는지도 여기서 판정 | 단위 테스트 통과 |

### Wave 1 — 병렬 (서로 독립, 입력은 기존 산출물만)
| ID | 담당 | 작업 | 산출 | 검증 |
|---|---|---|---|---|
| W1-A | subagent | `build_q2_long.py`: §3.1, §3.2 테이블 생성 (엄격 질량 파서, roster 인자, 벡터 노름, bias) | `long/q2_long_n7.csv`, `long/q1_subject_means_n7.csv` | 행 수 = 기존 long과 일치; 1개 피험자 벡터 노름을 시계열 직접 계산과 대조 (오차 < 1e-9); 질량 파싱 실패 시 예외 테스트 |
| W1-B | subagent | `compute_delta_rmsd.py`: §5 LOO RMSD (strict glob, D14). 비교용으로 `sigma_hat_pointwise` 열도 저장 (Δ에는 미사용, §9-1 R1) | `margin/delta_rmsd_n7.csv`, `margin/delta_summary_n7.csv` | 합성 데이터로 σ 복원 테스트 (알려진 σ에서 기댓값 √(1+1/(n−1))·σ 재현) |
| W1-C | subagent | R 환경 + `R/lmm_q2.R` 골격 + `r_env.py` (Rscript 경로: 환경변수 `BOX_RSCRIPT`, libPaths: `BOX_R_LIBS`, 미설정 시 jamovi 설치 경로 탐색 후 명확한 에러) | 스크립트 | §3.1 스키마의 합성 데이터로 모델·emmeans·TOST·isSingular·KR 실행 성공 |
| W1-D | subagent | `check_hand_share.py`: §7 표 재현 스크립트 | `long/hand_share_n8.csv` (+ n7) | §7 임시 수치와 소수 셋째 자리 일치 또는 차이 설명 |
| W1-E | subagent (research, 코드 없음) | 문헌: (1) cycle-to-cycle 변동(within-subject variability, MDC, smallest worthwhile change, typical error)을 equivalence margin / 임상적 허용 기준으로 쓴 사례, 특히 force·GRF·hand force 추정 검증 연구; (2) IUT 학습 자료 | `research/DELTA_MARGIN_LITERATURE.md` | 모든 인용 DOI 확인, 미확인 표시 |

### Wave 2 — 부분 병렬 (의존성 표시)
| ID | 의존 | 작업 | 산출 |
|---|---|---|---|
| W2-A | W1-A | `stats_q1_rmanova.py` (§4.1) | `models/q1_*`, Bonferroni·Holm 비교표 |
| W2-Δ | W1-B, W1-E | **Δ 확정 (메인 세션)**: 요약값을 이 문서 §5.2에 기록하고 커밋 → 이후 변경 금지 | 문서 갱신 |
| W2-B | W1-A, W1-C, W2-Δ | Q2 주모델 + 보조 축 + TOST (§4.2–4.4) | `models/q2_*` |
| W2-C1 | W1-A, W1-C | Q2-bias (§4.5) — 주모델과 랜덤 구조가 달라 W2-B와 병렬 가능 | `models/q2bias_*` |
| W2-C2 | **W2-B** (랜덤 구조 확정 후) | 민감도 B, log 모델 (§4.6) — 주모델의 최종 랜덤 구조를 그대로 써야 하므로 순차 | `models/q2sens_*` |

### Wave 3 — 순차 (메인 세션)
| ID | 작업 |
|---|---|
| W3-1 | `run_statistics.py`에 `--mode q1`, `--mode q2` 추가, 리포트 md 렌더 |
| W3-2 | 결과 종합 보고 (사실/해석 구분), 현행 LMM과 대조. **E1–E4를 실제 결과(분산 성분, 랜덤 항 유무 비교, 단순효과 CI)로 사용자에게 설명하고 리뷰 타당성 검증** — 예: `(1|sub:section)` 유무에 따른 section 대비 SE 변화표 |
| W3-3 | Obsidian 연구노트 (`b_Brain/Research/BOX2/`): §5.3 용어표(Estimation RMSE vs cycle-to-cycle RMSD vs pairwise), LOO 이유, D14, §7 표 + `check_hand_share.py` 링크, IUT 메모, Bonferroni/Holm 판단. 보류 리뷰 노트(`261216 LMM Q2 플랜 agy 리뷰 보류 항목.md`)에 결과 기반 재검토 결론 추가 |

### 의존성 그림 (v0.2)
```text
W0-1 → W0-2 → W0-3 ─┬─ W1-A ─┐
                    ├─ W1-B ─┼─ [W1 게이트: 키 일치·칸 감사] ─┬─ W2-A ───────────────────┐
                    ├─ W1-D ─┘                              ├─ W2-C1 ──────────────────┤
                    ├─ W1-C ────────────────────────────────┤                          ├─ W3-1 → W3-2 → W3-3
                    └─ W1-E ─── W2-Δ (Δ 잠금) ──────────────┴─ W2-B ─── W2-C2 ─────────┘
```

---

## 9-0. 외부 리뷰 기록
- agy (2026-12-16): critical 3, major 5, minor 3. 반영 = §4.2 랜덤 구조, §4.3 교호작용 강등 규칙·IUT 범위·정밀도 점검, §4.5 L − R 차분 bias, §4.6 단위·log 비율 margin·공선성, §4.1 칸 균등 평균, §8 공통 유틸·게이트·blinding·W2-C 분리, R² 수동 구현 삭제. 이전 결정과 충돌하는 항목은 아래 R1–R5로 사용자 결정 대기.
- agy 리뷰 중 #5(원단위 N 병기)는 사용자 기각 (D20). #1·#2·#3·#7은 반영하되 사용자 설명 후 검증 예정 (§0 E1–E4).
- codex: 미실시·생략 (사용자 결정) — 설치된 codex-cli 0.138.0에서 계정이 쓸 수 있는 모델 없음.

## 9-1. 리뷰로 생긴 사용자 결정 항목
**전부 기각 (2026-12-16, 사용자 결정) — 기존 결정 유지.** 나중에 반영 여부를 재검토하기 위해 Obsidian `b_Brain/Research/BOX2/261216 LMM Q2 플랜 agy 리뷰 보류 항목.md`에 리뷰 원문 요지와 Claude 의견을 기록함.
- R1 Δ σ 추정량 → LOO RMSD 유지 (D12). 단 W1-B에서 `σ̂ = sqrt(mean_t s²(t))`도 **열로만** 함께 저장 (추가 비용 거의 없음, 나중 비교용; Δ에는 사용 안 함).
- R2 covariate → 주모델 포함 유지 (D8).
- R3 df → Satterthwaite 주 + KR 확인 유지 (D15).
- R4 Δ 배수 → 1σ 유지 (D21).
- R5 Q1 보정 → Bonferroni·Holm 병기 후 논의 유지 (D16).

## 9. 미결 사항 (v1.0 기준)
1. ~~D10 해석 확인~~ → 확인 완료.
2. Δ 요약 통계 (중앙값 vs 평균 vs 상위 percentile), Δ를 DV별로 따로 쓰는 것의 타당성.
3. TOST 대비 family 정의 (주 5개 + 보조).
4. bias 구간 p025–p075 가정.
5. ~~random slope 절차~~ → 폐기 (§4.2, E2).
6. ~~피험자 수준 covariate~~ → 주모델 포함 (R2 기각).
7. ~~피험자별 EHF 그림 축 라벨 버그~~ → 해당 없음 (W0-2 확인, 2026-12-16): EHF 그림은 `figure_outputs.write_ehf_rmse_panel_figures`가 `_matrix_n_per_kg`로 질량 정규화한 N/kg 데이터를 그리고 라벨도 자체 지정. `run_ehf_analysis.py`의 `ylabel_fn`은 EHF에서 미사용.
8. W1-E 권고: Δ 민감도로 MDC95(≈2.77σ) TOST 결과 병기 여부 (0.5σ는 D21로 제외).
9. (2026-12-16 사용자) 민감도 분석(§4.6, Δ 민감도)은 보조 분석으로 **유보**. 공식 항목(§4.5 w(t) 점검, §4.2 진단)만 먼저 마무리.
10. (2026-12-17 사용자) F1: §4.2 singular 축소 규칙 유지, Vertical hand·section 검정의 anti-conservative 가능성은 결과 문서 §8 한계로 기록.
