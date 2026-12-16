# Δ (equivalence margin) 문헌 근거 — W1-E

- 작성: 2026-12-16. 검증: 모든 DOI를 Crossref API(api.crossref.org/works/<doi>)로 제목·제1저자·연도·저널 일치 확인함.
- 대상: LMM_Q2_PLAN.md §4.3, §5, D12, D17, D18.
- 검증 결과: **이번 조사에서 Crossref 확인 17건 / 미확인·제외 3건** (아래 §5). 계획서 D18에서 가져온 Diaz 2024·Faber 2018은 이번에 재검증하지 않음.

## 0. 핵심 결론
- "측정 잡음(typical error, SEM) 이하의 변화는 실질적 의미가 없다"는 논리는 sports science·임상 측정학에서 확립되어 있음 (Hopkins 2000; Weir 2005; Atkinson & Nevill 1998; de Vet 2006).
- 그러나 **force 추정 검증 연구에서 cycle-to-cycle 변동을 TOST margin으로 직접 쓴 선례는 이번 검색에서 찾지 못함** (확실하지 않음 — 검색 범위가 Crossref 키워드 검색에 한정됨). 따라서 Δ는 "선례 차용"이 아니라 "측정학 원리에서 유도한 자체 정의"로 서술하는 것이 정직함.
- 1×σ (LOO RMSD 중앙값)은 문헌상 가장 보수적인 쪽(SEM/typical error 수준)이며 MDC95(≈2.77·SEM)보다 엄격함.

## 1. σ 추정량 비교 (우리 Δ의 위치)
| 기준 | 정의 | σ 대비 배수 | 출처 |
|---|---|---|---|
| typical error / SEM | within-subject SD | 1.00 | Hopkins 2000; Weir 2005 |
| **우리 LOO RMSD** | 사이클 i vs 나머지 n−1 평균 | √(1+1/(n−1)) (n=5→1.12, n=10→1.05) | D12 |
| 사이클 쌍 RMSD | 두 사이클 차 | √2 ≈ 1.41 | D12 |
| SWC (Hopkins) | 0.2 × between-subject SD | σ와 무관 | Hopkins 2009; Batterham & Hopkins 2006 |
| MDC95 | 1.96·√2·SEM | 2.77 | Haley & Fragala-Pinkham 2006; Weir 2005 |
| Bland–Altman LoA | ±1.96·SD_diff | ~2.77 (차이가 순수 잡음일 때) | Bland & Altman 1986 |
- 해석: 우리 Δ는 SEM보다 약 5–12% 넓고 MDC95의 약 40% 수준. "관대한 margin"이라는 비판에 대해 방어 가능함.
- 주의: LOO RMSD는 시간축 평균 RMS이므로 시점별 σ(t)가 이질적이면 √mean σ²(t)에 해당 (§9-1 R1 열과 비교 가능).

## 2. Δ 근거 문헌 (측정 오차 → 실질적 허용 기준)
1. **Hopkins, W. G. (2000).** Measures of reliability in sports medicine and science. *Sports Medicine, 30*(1), 1–15. https://doi.org/10.2165/00007256-200030010-00001
   - 지지: typical error(within-subject SD)를 신뢰도의 핵심 지표로 제시. 우리 σ의 개념적 기원. 주의: test–retest(시행 간) 맥락이지 사이클 간 파형 변동은 아님.
2. **Weir, J. P. (2005).** Quantifying test-retest reliability using the intraclass correlation coefficient and the SEM. *J Strength Cond Res, 19*(1), 231–240. https://doi.org/10.1519/15184.1
   - 지지: SEM = √MSE, MDC = SEM·1.96·√2 유도 명시. 1×SEM vs MDC95 구분 근거.
3. **Atkinson, G., & Nevill, A. M. (1998).** Statistical methods for assessing measurement error (reliability) in variables relevant to sports medicine. *Sports Medicine, 26*(4), 217–238. https://doi.org/10.2165/00007256-199826040-00002
   - 지지: 측정 오차를 절대 단위로 보고하고 "analytical goal"과 비교하라는 권고. 주의: 구체 margin 값 제시는 없음.
4. **Haley, S. M., & Fragala-Pinkham, M. A. (2006).** Interpreting change scores of tests and measures used in physical therapy. *Physical Therapy, 86*(5), 735–743. https://doi.org/10.1093/ptj/86.5.735
   - 지지: MDC90/95 정의와 MCID와의 구분. 주의: MDC는 "개인의 변화 탐지" 기준이라 group-level 등가 margin으로는 너무 관대함.
5. **de Vet, H. C. W., Terwee, C. B., Knol, D. L., & Bouter, L. M. (2006).** When to use agreement versus reliability measures. *J Clin Epidemiol, 59*(10), 1033–1039. https://doi.org/10.1016/j.jclinepi.2005.10.015
   - 지지: 변화 측정 목적에는 agreement(SEM, 절대 단위)가 적합함 → Δ를 N 단위 RMSD로 둔 선택과 일치.
6. **Hopkins, W. G., Marshall, S. W., Batterham, A. M., & Hanin, J. (2009).** Progressive statistics for studies in sports medicine and exercise science. *MSSE, 41*(1), 3–12. https://doi.org/10.1249/MSS.0b013e31818cb278
   - 지지: smallest important effect를 사전 지정하고 CI와 비교. 주의: 기본 SWC는 0.2×between-SD로, 우리 within-σ 기준과 다름.
7. **Batterham, A. M., & Hopkins, W. G. (2006).** Making meaningful inferences about magnitudes. *IJSPP, 1*(1), 50–57. https://doi.org/10.1123/ijspp.1.1.50
   - 지지: CI가 trivial 영역 안이면 "trivial" 결론 — TOST와 논리 동형. 주의: magnitude-based inference는 이후 통계학계 비판을 받음(Sainani 2018 등, 미확인으로 본문 인용 비권장).
8. **Bland, J. M., & Altman, D. G. (1986).** Statistical methods for assessing agreement between two methods of clinical measurement. *Lancet, 327*(8476), 307–310. https://doi.org/10.1016/S0140-6736(86)90837-8
   - 지지: 허용 한계는 통계가 아니라 사전 임상 판단으로 정해야 한다는 원칙. Δ 사전 잠금(W2-Δ)의 근거.
9. **Preatoni, E., Hamill, J., Harrison, A. J., Hayes, K., Van Emmerik, R. E. A., Wilson, C., & Rodano, R. (2013).** Movement variability and skills monitoring in sports. *Sports Biomechanics, 12*(2), 69–92. https://doi.org/10.1080/14763141.2012.738700
   - 지지: cycle-to-cycle 변동은 측정 잡음 + 생물학적(기능적) 변동의 합. 주의: 이 점이 바로 반론 C1의 근거이기도 함.

## 3. 파형(curve-level) 비교 / SPM
10. **Pataky, T. C., Vanrenterghem, J., & Robinson, M. A. (2015).** Zero- vs. one-dimensional, parametric vs. non-parametric, and confidence interval vs. hypothesis testing procedures in 1D biomechanical trajectory analysis. *J Biomech, 48*(7), 1277–1285. https://doi.org/10.1016/j.jbiomech.2015.02.051
    - 지지: 1D 연속 데이터에서 CI 기반 추론(→ 등가 판단에 확장 가능). 주의: SPM 기반 **equivalence test**를 정식으로 제안한 검증된 논문은 이번에 확인하지 못함(미확인). 우리 Q2는 scalar RMSE에 TOST이므로 SPM은 보조 논의로만.
11. **Luciano, F., Ruggiero, L., & Pavei, G. (2021).** Sample size estimation in locomotion kinematics and electromyography for statistical parametric mapping. *J Biomech*. https://doi.org/10.1016/j.jbiomech.2021.110481 (Crossref로 제목·저널·연도 확인; 저자 2·3번째는 미확인)
    - 참고: 1D power 계산. 등가 margin 자체 근거는 아님.

## 4. Force 추정 검증 연구 (D18; margin 선례 탐색 대상)
12. **Karatsidis, A., Bellusci, G., Schepers, H. M., de Zee, M., Andersen, M. S., & Veltink, P. H. (2017).** Estimation of ground reaction forces and moments during gait using only inertial motion capture. *Sensors, 17*(1), 75. https://doi.org/10.3390/s17010075 (Crossref issued 2016 = online, 권호 2017)
    - 정확도를 RMSE·rRMSE·ρ로만 보고하며 측정 변동 기반 등가 margin은 없음(본문 확인 미실시 — 추측 수준). 즉 우리 방식은 이 계열에서 신규성 있음 / 동시에 선례 없음.
- Diaz 2024 (10.1242/jeb.246649), Faber 2018 (10.1016/j.jbiomech.2017.10.006): 계획서 D18에서 제시됨. 이번 세션에서 재검증 안 함 → 메인 세션 확인 필요.

## 5. TOST / IUT 학습 자료 (D17)
13. **Schuirmann, D. J. (1987).** A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. *J Pharmacokinet Biopharm, 15*(6), 657–680. https://doi.org/10.1007/BF01068419 — TOST 원전.
14. **Berger, R. L. (1982).** Multiparameter hypothesis testing and acceptance sampling. *Technometrics, 24*(4), 295–300. https://doi.org/10.1080/00401706.1982.10487790 — IUT 원전: 각 검정 α → 전체 size ≤ α, 다중성 보정 불필요.
15. **Berger, R. L., & Hsu, J. C. (1996).** Bioequivalence trials, intersection-union tests and equivalence confidence sets. *Statistical Science, 11*(4), 283–319. https://doi.org/10.1214/ss/1032280304 — TOST=IUT 관계, 1−2α CI 동치. **IUT 학습 최우선 자료.**
16. **Lakens, D. (2017).** Equivalence tests: A practical primer for t tests, correlations, and meta-analyses. *SPPS, 8*(4), 355–362. https://doi.org/10.1177/1948550617697177 — 입문용.
17. **Lakens, D., Scheel, A. M., & Isager, P. M. (2018).** Equivalence testing for psychological research: A tutorial. *AMPPS, 1*(2), 259–269. https://doi.org/10.1177/2515245918770963 — margin(SESOI) 정당화 방법 목록; "측정 정밀도 기반 SESOI"를 한 옵션으로 다룸.
18. **Walker, E., & Nowacki, A. S. (2011).** Understanding equivalence and noninferiority testing. *J Gen Intern Med, 26*(2), 192–196. https://doi.org/10.1007/s11606-010-1513-8 (Crossref issued 2010 online) — 짧은 임상 입문.
- 실무: R `TOSTER`(Lakens), `emmeans::test(..., delta=)`로 LMM 대비의 TOST 가능(버전별 인자 미확인).

### 미확인·제외
- SPM 기반 equivalence test 논문: 특정 문헌 확인 실패 → 인용 금지.
- Sainani (2018) MBI 비판: 존재는 기억하나 DOI 미검증 → 미확인.
- Fluit et al. 2014 GRF 예측: 후보 DOI가 다른 논문으로 resolve됨 → 제외.

## 6. 반론 (counterarguments)
- **C1 너무 관대할 수 있음**: cycle-to-cycle 변동에는 기능적 운동 변동이 포함됨(Preatoni 2013). 즉 Δ는 "측정 잡음"이 아니라 "과제 고유 변동"이며, 조건 간 RMSE 차가 이보다 작아도 하류 활용(관절 부하)에서는 의미 있을 수 있음. 또한 RMSE 자체가 수십 N이면 Δ가 RMSE 대비 상대적으로 클 수 있음 → Δ/평균 RMSE 비율을 함께 보고.
- **C2 너무 엄격할 수 있음**: 1×σ는 MDC95의 ~40%. 피험자 수가 적으면 90% CI가 ±Δ 안에 들기 어려워 power 부족 → "등가 미입증"이 "비등가"로 오독될 위험.
- **C3 단위 불일치**: Δ는 measured force의 변동, 검정 대상은 RMSE의 조건 간 차이(오차의 차). 둘이 같은 척도(N, RMS)라는 점은 맞지만, "오차 변화가 측정 잡음보다 작다"는 해석 문장을 명시해야 함.
- **C4 조건 의존성**: σ가 tempo/load에 따라 달라지면 pooled 중앙값 Δ가 일부 조건에선 관대/엄격. 조건별 σ 범위를 민감도 분석(§4.6)으로 보고.
- **C5 데이터 기반 margin**: 같은 데이터에서 Δ를 정하면 사전 지정 원칙(Bland & Altman 1986; Lakens 2018) 위반 소지 → W2-Δ 잠금과 결과 이전 커밋 시각 기록으로 방어.

## 7. 권고
1. Δ = 1×σ (LOO RMSD 중앙값) 유지. 근거 서술은 "typical error/SEM 개념(Hopkins 2000; Weir 2005)에 해당하는 within-condition 변동; MDC95(=2.77·SEM)보다 엄격한 보수적 선택"으로 하고, force 추정 분야 선례는 없다고 명시.
2. 민감도: 0.5σ, 1σ, 2.77σ(MDC95) 세 margin에서 TOST 결과를 같이 보고(C1/C2 방어), Δ/평균 RMSE 비율 병기.
3. IUT 서술은 Berger 1982 + Berger & Hsu 1996, TOST는 Schuirmann 1987, margin 정당화 틀은 Lakens et al. 2018 인용.
