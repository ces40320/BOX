# RiCTO 솔버 비교 · 발표용 정리 (검증 재실행본)

- **작성일**: 2026-09-15 · **개정**: 2026-09-16 (`_synthetic` / `solver_compare_synthetic.csv` Analysis 보관 **폐기**) · 2026-12-30 (최신 입력, SUB2 제외 7명으로 재실행)
- **핵심**: 본 문서는 **실데이터** (`solver_compare_all.csv`)를 1차 근거로 쓴다.
- **재실행 명령**:
  ```bash
  cd Codes/c_Run_Tools/optimization
  python validate_ricto.py --solvers-real --protocols Asymmetric --fy-thresh 5 \
    --namecodes 260306_KTY,260519_SHY,260519_KMJ,260521_JSY,260521_KJA,260526_PJH,260526_PJM
  python validate_ricto.py --solvers --box-mass 7   # 콘솔 유닛 테스트만 (파일 미작성)
  ```

---

## 0. 파일 성격 정리 (중요)


| 파일                                     | 내용                                                 | 피험자?         | 발표에서                    |
| -------------------------------------- | -------------------------------------------------- | ------------ | ----------------------- |
| *(폐기)* `solver_compare_synthetic.csv` | 가짜 residual 유닛 테스트 — **Analysis에 저장하지 않음** (콘솔만) | ❌            | 인용하지 않음                 |
| `solver_compare_all.csv`               | Asymmetric residual × 4 솔버, MeasuredEHF 5 N GT     | ✅ 7명·890 seg | **메인 벤치마크**             |
| `solver_compare_summary_by_solver.csv` | 솔버별 집계                                             | ✅            | 요약 표                    |
| `all_summary_fy5.csv`                  | 기본 솔버(LS)만으로 돌린 EHF/타이밍 검증                         | ✅            | 파이프라인 적용 결과             |


`_synthetic/` 폴더·synthetic CSV는 2026-09-16 기준 **삭제·비생성**. 발표 표는 실데이터만.

이번 재실행 (`--solvers-real`):

- 2026-12-30 실행: 890개 세그먼트가 모두 성공했고, 실패하거나 건너뛴 세그먼트는 없다.
- 행 수 **3560** = 890 × 4 solvers
- 피험자 7명: SUB1, SUB3–SUB8 (session: KTY, SHY, KMJ, JSY, KJA, PJH, PJM)
- **SUB2 (KCH) 제외 이유**: 15kg_16bpm의 inverse dynamics (ID)와 외력의 시간이 어긋나 있어 다시 계산해야 한다. n7 통계도 SUB2를 제외한다.
- **이전 판 (8명·980 seg)과 다른 이유**: 이전 판은 SUB1과 SUB5 일부에 옛 입력을 썼고, SUB4 10kg_10bpm의 32개 세그먼트가 빠져 있었다. 이전 판의 수치는 인용하지 않는다.
- **함수 호출 수 (`n_calls`)**: 이전 판의 nfev는 Least Squares의 numerical Jacobian 계산과 Grid의 격자 탐색에 쓴 호출을 빼고 셌다. 이번 판은 네 솔버 모두 목적 함수의 전체 호출 수로 비교한다. CSV의 `nfev`는 SciPy가 보고한 원래 값이다.

---


## 1. 30초 요약 (발표 오프닝)

RiCTO는 pelvis residual로 grip–deposit 파라미터 `(t1,d1,t2,d2)`를 찾는다.  
**실데이터 7명·890 세그먼트**에서 네 솔버를 동일 조건으로 비교한 결과:

- **Onset 정확도**는 솔버 간 큰 차이가 없다 (절대오차 median 26–27 ms). Onset MAE는 Least Squares가 39.2 ms로, 다른 솔버(36.5–37.5 ms)보다 2–3 ms 크다.
- **Nonlinear Least Squares**의 함수 호출 수와 계산 시간이 가장 적다 (평균 108회, 타 솔버 341–1648회).
- Deposit offset MAE도 Least Squares가 가장 작다 (100.9 ms, 타 솔버 110.9–120.4 ms).
- 따라서 **onset 정확도는 비슷하고, offset 오차와 계산 비용은 더 작으므로** Least Squares를 기본으로 채택한다.

---



## 2. 약어 → 정식 명칭


| CSV `solver`    | 정식 명칭                                                          | 한 줄                        |
| --------------- | -------------------------------------------------------------- | -------------------------- |
| `least_squares` | **Nonlinear Least Squares** (Trust Region Reflective, soft-L1) | 잔차 벡터 최소화, bounds 네이티브     |
| `nm`            | **Nelder–Mead**                                                | SSE 스칼라 + simplex; 경계는 페널티 |
| `de`            | **Differential Evolution**                                     | 전역 개체군 탐색                  |
| `grid_local`    | **Grid Search + Local Nelder–Mead**                            | `(t1,t2)` 격자 후 지역 polish   |


---



## 3. 무엇을 / 어떻게 최적화하는가



### 물리

- 비접촉: residual ≈ `B = m_box·|g|` (HeavyHand 상시 질량)
- 접촉: residual 하락 → 가중치 `w(t; t1,d1,t2,d2)`로 모델링  
`r(t) ≈ B(1 − w(t))`
- MeasuredEHF 5 N 창 = **검증 GT** (onset / offset)



### Nonlinear Least Squares가 “최적”을 찾는 방식

1. 샘플별 잔차 `e(t) = r(t) − B(1 − w(t;θ))` 구성
2. soft-L1 손실로 벡터 `e` 최소화
3. Trust Region Reflective가 **파라미터 경계 안에서** 스텝
4. `ftol` 등 수렴 시 소수 회 평가로 종료

→ RiCTO 목적(시계열 피팅 + 물리 bounds)과 형식이 맞다.

---



## 4. 실데이터 솔버 벤치마크 (메인 표)

**조건**: Asymmetric · MeasuredEHF `|Fy_L|+|Fy_R|≥5 N` GT · 동일 residual  
**원본**: `solver_compare_summary_by_solver.csv` (2026-12-30 재실행)


| 솔버 (정식명) | N seg | Success | MAE onset (ms) | MAE offset (ms) | Median abs. onset error (ms) | Median abs. offset error (ms) | 평균 함수 호출 수 | Mean time (ms) | 호출 수 vs LS | time vs LS |
|---|---|---|---|---|---|---|---|---|---|---|
| Nonlinear Least Squares | 890 | 100% | 39.2 | **100.9** | 26.5 | **55.7** | 108 | 6.6 | 1.0× | 1.0× |
| Nelder–Mead | 890 | 100% | **36.5** | 110.9 | **26.3** | 59.7 | 341 | 10.0 | 3.2× | 1.5× |
| Grid Search + Local NM | 890 | 100% | **36.5** | 111.2 | 26.6 | 59.7 | 465 | 12.6 | 4.3× | 1.9× |
| Differential Evolution | 890 | 100% | 37.5 | 120.4 | 26.6 | 65.7 | 1648 | 66.1 | 15.3× | 10.0× |




### 세그먼트별 “승자” 비율 (참고)


| 기준 | Least Squares | Nelder–Mead | Grid+Local | DE |
|---|---|---|---|---|
| 최저 cost | 0.0% | 4.7% | 6.0% | 89.3% |
| 최저 onset 절대오차 | 36.4% | 22.0% | 22.9% | 18.7% |
| 최저 offset 절대오차 | 55.1% | 17.5% | 16.3% | 11.1% |


**발표 멘트**

- DE는 cost가 가장 낮은 경우가 많지만, **GT 접촉 시각**(실제로 중요한 지표)의 오차는 Least Squares가 가장 작은 경우가 가장 많다 (offset 55.1%, onset 36.4%).
- 이 비율은 차이의 크기를 반영하지 않는다. 네 솔버의 onset 차이가 10 ms 미만인 세그먼트가 89%이므로 MAE·median과 함께 말한다.
- cost는 sum of squared errors (SSE)이고 Least Squares는 soft-L1 loss를 최소화하므로, 최저 cost 비율은 Least Squares에 불리한 지표다.
- Median onset 오차는 네 솔버가 거의 같다 → **offset 오차와 효율이 차별점**.

---



## 5. 피험자 × 솔버 벤치마크 (onset MAE, ms)

원본: `solver_compare_all.csv`


| Subject | N | Least Squares | Nelder–Mead | Grid+Local | DE |
|---|---|---|---|---|---|
| SUB1 | 124 | 33.6 | 26.9 | **26.6** | 34.4 |
| SUB3 | 129 | 65.2 | **64.2** | 64.7 | **64.2** |
| SUB4 | 130 | 34.2 | **32.6** | 33.1 | 32.8 |
| SUB5 | 122 | 42.0 | 42.0 | **41.9** | **41.9** |
| SUB6 | 126 | 46.7 | 47.1 | **46.5** | 46.8 |
| SUB7 | 132 | 19.6 | 15.6 | 15.9 | **15.5** |
| SUB8 | 127 | 33.5 | 27.6 | **27.5** | **27.5** |
| **Overall MAE** | **890** | 39.2 | **36.5** | **36.5** | 37.5 |




### Offset MAE (ms)


| Subject | N | Least Squares | Nelder–Mead | Grid+Local | DE |
|---|---|---|---|---|---|
| SUB1 | 124 | **101.1** | 121.7 | 122.4 | 130.6 |
| SUB3 | 129 | **125.6** | 130.9 | 126.0 | 144.5 |
| SUB4 | 130 | **98.8** | 105.7 | 107.2 | 106.7 |
| SUB5 | 122 | **109.8** | 118.6 | 118.6 | 121.2 |
| SUB6 | 126 | **107.2** | 132.6 | 129.8 | 139.4 |
| SUB7 | 132 | **96.8** | 98.4 | 103.3 | 118.0 |
| SUB8 | 127 | **67.4** | 69.4 | 72.0 | 83.0 |
| **Overall MAE** | **890** | **100.9** | 110.9 | 111.2 | 120.4 |


> Offset MAE는 7명 모두에서 Least Squares가 가장 작다. 다만 SUB3에서는 Grid+Local과의 차이가 0.4 ms뿐이다. MAE는 큰 오차에 민감하므로 **median**과 함께 말할 것.



### 피험자별 평균 함수 호출 수 (효율)


| Subject | Least Squares | Nelder–Mead | Grid+Local | DE |
|---|---|---|---|---|
| 7명의 피험자별 평균 범위 | 91–131 | 325–356 | 442–489 | 1570–1781 |


---



## 6. 왜 Least Squares를 기본으로 잡았는가

1. **문제 구조**: residual 시계열 피팅 → 잔차 벡터 Least Squares가 자연스럽다.
2. **제약**: grip/deposit bounds → TRF가 네이티브 지원.
3. **실데이터 실증 (본 벤치마크)**:
  - onset 오차는 median 기준으로 비슷함  
  - **함수 호출 수 1× vs 3.2–15.3×**, 시간 1× vs 1.5–10.0×  
  - offset MAE·세그먼트 승률에서 LS 우위
4. **운영**: 세그먼트 수백~수천 배치에서 평가 횟수가 파이프라인 비용.
5. **여지**: DE/Grid는 플러그인으로 유지 (전역·조대 탐색 옵션).



### Cost만 보면 DE가 유리해 보이는데?

- Cost 최저: DE 89.3%  
- 그러나 GT offset 최저: LS 55.1%, DE 11.1%  
- → **잔차 SSE ≠ 접촉 시각 정확도**. 발표에서는 GT 타이밍을 1차 지표로 둔다.

---



## 7. 합성 residual (콘솔 유닛 테스트만 · 발표 비인용)

**성격**: 피험자 데이터 아님. 알려진 truth로 솔버 동작만 확인.  
**파일**: Analysis에 **저장하지 않음** (`validate_ricto.py --solvers` → 콘솔 출력만, 2026-09-16).

참고 수치(과거 콘솔/표와 동일 패턴):


| 솔버                      | ‖Δt1‖ (ms) | ‖Δt2‖ (ms) | 함수 호출 수 | time (ms) |
| ----------------------- | ---------- | ---------- | ------ | --------- |
| Nonlinear Least Squares | 4.5        | 0.8        | **58** | **4.0**   |
| Nelder–Mead             | 4.6        | 1.2        | 290    | 9.5       |
| Grid+Local              | 4.6        | 1.2        | 377    | 10.8      |
| Differential Evolution  | 4.6        | 1.2        | 2815   | 122.7     |


→ “오차 동급 · LS 최소 비용”은 실데이터와 같은 방향. **슬라이드 메인 표에는 넣지 않음.**

---


## 8. 슬라이드 초안 불릿



### A. Title

- RiCTO solver selection: real-data head-to-head
- 7 subjects · 890 segments · 4 solvers



### B. What was wrong with the old CSV?

- Old `solver_compare_synthetic` = **one fake residual**, not a subject benchmark (file retired)
- Use `--solvers-real` → `solver_compare_all.csv` only



### C. Candidates (formal names)

- Nonlinear Least Squares (TRF, soft-L1)
- Nelder–Mead / Differential Evolution / Grid+Local NM



### D. Real-data summary table (§4)

- Onset accuracy: comparable (median 26–27 ms); offset MAE: LS lowest (100.9 ms)
- Cost: LS **108 function calls / 6.6 ms** vs DE **1648 / 66 ms**



### E. Why Least Squares

- Fits residual-vector problem + bounds
- Lowest offset error and similar onset error with **the fewest function calls**
- Wins most segments on GT offset error



### F. Subject table (§5)

- Per-subject onset/offset MAE
- SUB2 excluded (input timing mismatch); report medians with MAE



### G. Take-home

- Default = **Nonlinear Least Squares**
- DE optional for global search, not default

---



## 9. 예상 Q&A

**Q. synthetic 파일이 피험자 결과인가?**  
A. 아니다. 예전에 있던 가짜 residual CSV는 폐기했다. 피험자 비교는 `solver_compare_all.csv` / `solver_compare_summary_by_solver.csv`만.

**Q. DE cost가 더 낮은데 왜 LS?**  
A. Cost ≠ 접촉 시각. GT 기준 offset·효율에서 LS가 유리.

**Q. 890개는 어떤 세그먼트인가?**  
A. Asymmetric에서 SUB2를 제외한 7명의 전 세그먼트다. SUB2는 입력 시간 불일치를 해결할 때까지 제외한다.

**Q. 재현은?**  
A. `python validate_ricto.py --solvers-real --protocols Asymmetric --fy-thresh 5 --namecodes 260306_KTY,260519_SHY,260519_KMJ,260521_JSY,260521_KJA,260526_PJH,260526_PJM`

---



## 10. PPT용 체크리스트

- [x] 메인 표는 **실데이터** summary (§4); synthetic CSV는 Analysis에 두지 않음
- [ ] 솔버 정식명 사용 (§2)
- [ ] 지표 우선순위: GT timing → 함수 호출 수/time → (참고) cost
- [ ] SUB2 제외 이유 + median 병기
- [ ] 채택 한 줄: *onset 오차 비슷, offset 오차·계산 비용 최소, 경계·잔차 형식 적합*