# RiCTO 재실행 계획: ExtLoad 시간 불일치 4개 조건과 리포트 문제

- 작성: 2026-12-30. **상태: A, R, B, C를 모두 완료함(2026-12-30).** 결과는 0절(A와 R)과 0.1절(B와 C)에 있음.
- 근거: `Analysis/Asymmetric/tmp_claude/REPORT_extload_grf_audit.md` (전수조사), `ricto_stale_check.csv` (메모리 재계산)
- 모든 명령은 PowerShell 기준이며, 레포 루트에서 시작함.

## 0. A와 R의 실행 결과 (2026-12-30)

- **리포트가 옛 값이던 근본 원인**: `run_ricto.py`가 `d_Results_Analysis` 폴더의 경로를 잘못 계산하여 리포트 갱신이 매번 실패하고 경고만 남겼음. 경로를 고친 뒤 RiCTO를 다시 실행함.
- **RiCTO**: 278 trial이 모두 성공함. GRF 불일치는 124에서 92 trial로 줄었고, 남은 것은 모두 SUB2임. 리포트의 t1, d1, t2, d2는 fy5 검증표와 1e-6 s 이내로 같음.
- **SUB1·SUB5 ExtLoad**: 492개 파일이 백업과 바이트 단위로는 다르지만 값의 최대 차이가 6.6e-5임. 실질적으로 같다고 보고 SO와 JR은 다시 실행하지 않음.
- **SUB4 SO와 JR**: 실패가 없고, 결과 파일 192개가 모두 새 ExtLoad보다 늦게 생성됨. 약 82분 걸림(12 workers).
- **실행 환경**: SO와 JR은 conda `osim` 환경으로 실행함. `opensim_scripting` 환경은 numpy 2.4.4 때문에 OpenSim을 불러오지 못함. `osim` 환경이 기존 SO 결과를 차이 0 N으로 재현함을 확인함(SUB4 10kg_10bpm 1AB MeasuredEHF, 0.01–0.4 s).
- **Vertical RMSE (postRiCTO)**: SUB4 10kg_10bpm 13.2 → 5.3 N, SUB5 7kg_10bpm 8.2 → 2.9 N, SUB5 7kg_16bpm 5.2 → 4.4 N. 모두 예상값과 같음.
- **통계**: 동등성 한계 Δ와 HeavyHand 평균은 바뀌지 않음. 재실행 전후 비교는 `tmp_claude/rerun_logs/7_compare_stats.txt`에 있음.
- **결과 문서**: `LMM_Q2_RESULTS.md`를 새 수치로 갱신함.
- **백업**: A와 R의 백업(`C:\BOX_backup_rerun`, 파일 5,079개, 5.2 GB)은 전후 비교를 마친 뒤 2026-12-30에 휴지통으로 옮김. `tmp_claude/compare_*_backup.py`는 이 폴더를 읽으므로, 다시 실행하려면 휴지통에서 폴더를 복원해야 함.

## 0.1 B와 C(SUB2)의 실행 결과 (2026-12-30)

- **C의 마커 문제**: 15kg_16bpm의 `Markers/*.trc` 30개가 모두 NaN이어서 IK가 전부 실패함. 원래 c3d는 녹화 첫 약 0.1초 동안 모든 마커가 비어 있었고, low-pass filter(`filtfilt`)가 이 NaN을 마커 전체 시간으로 퍼뜨린 것이 원인임. `15kg_16bpm_2.c3d`(tap offset −0.40 s)로 trc를 다시 만든 뒤 IK부터 실행함.
- **7kg_16bpm의 trc**: 같은 이유로 30개가 모두 NaN이었음. `7kg_16bpm_2.c3d`(tap offset −4.46 s)로 다시 만듦. IK 이후 결과는 9월 11일 마커로 계산한 것이며 다시 실행하지 않음. 임시 IK와 비교한 시간 차이는 29개 trial이 0 ms, 4AB가 10 ms임. 손목과 전완 각도에는 몇 도의 차이가 있음.
- **원본 c3d 정리**: 두 조건의 이전 c3d와 `_1.tak`을 `Labeled/OLD`로 옮김. `find_c3d_for_condition`은 이름이 맞는 c3d가 여러 개면 첫 파일을 사용하므로, `Labeled`에는 조건마다 c3d를 하나만 둠.
- **실행 결과**: RiCTO 92 trial, IK·BK·ID 30 trial, SO·JR 92 trial이 모두 실패 없이 끝남. SO·JR 결과 파일 732개의 수정 시각 검사에서 문제가 없었음. app 사이의 GRF 불일치는 모두 사라짐. 15kg_16bpm의 ID와 GRF의 시간 차이 중앙값은 −100 ms에서 0 ms가 됨.
- **Vertical RMSE (postRiCTO, 양손 평균)**: 7kg_10bpm 17.4 → 2.7 N, 15kg_10bpm 25.0 → 10.0 N, 15kg_16bpm 22.4 → 8.7 N.
- **재검증 누락**: validate를 RiCTO보다 먼저 한 번만 실행하여, SUB2 세 조건과 SUB4 10kg_10bpm의 `rmse101_post_*` 열이 옛 ExtLoad로 계산되었음. 재검증하여 바로잡음.
- **SUBALL 명단 문제**: 파이프라인을 `--namecode`로 한 피험자만 지정하여 실행하면 `pipeline_progress.xlsx`가 그 피험자만 남기고 덮어써짐. SUBALL 통계는 이 표에서 명단을 읽으므로 처음에는 SUB2 한 명으로 계산됨. `UPDATE_pipeline_progress.py`로 표를 8명으로 되돌린 뒤 다시 실행함.
- **다른 결과에 미친 영향**: 다른 피험자의 EHF, L5S1, Residual과 n7의 Q1·Q2, Δ는 백업과 같음. SUB2를 포함한 n8의 Q1·Q2 표(`*_n8.csv`)는 다시 계산하지 않았으므로 옛 SUB2 값을 담고 있음.
- **백업**: `E:\BOX_backup_rerun`에 있음.

## 1. 무엇을 왜 다시 실행하는가

| 묶음 | 대상 | 문제 | 다시 시작할 단계 | n7 통계에 포함 |
|---|---|---|---|---|
| A | SUB4 10kg_10bpm (32 trial) | preRiCTO·postRiCTO external loads (ExtLoad)가 옛 시간 구간(130 ms 차이)임 | RiCTO | 예 |
| R | SUB1, SUB5의 모든 조건 (124, 122 trial) | ExtLoad는 정상이지만 RiCTO 리포트의 접촉 시점(t1, t2+d2)이 9월 12일의 옛 값임 | RiCTO 리포트 | 예 |
| B | SUB2 7kg_10bpm (30), 15kg_10bpm (32) | preRiCTO·postRiCTO ExtLoad가 옛 시간 구간(200, 140 ms 차이)임 | RiCTO | 아니요 |
| C | SUB2 15kg_16bpm (30) | inverse kinematics (IK)·body kinematics (BK)·inverse dynamics (ID)가 9월 11일 파일이고, HeavyHand·MeasuredEHF ExtLoad와 100 ms 어긋남 | IK | 아니요 |

- 다시 실행하지 않는 것: 나머지 조건. SUB2 7kg_16bpm은 파일 날짜가 섞여 있지만 GRF가 네 app에서 같고 ID와의 정합도 정상이므로 제외함.
- 등록된 반복 횟수를 넘는 trial(SUB2 7kg_10bpm 11AB·11BC·11CA, SUB4 10kg_10bpm 12AB)과 `error_log`의 SUB2 15kg_10bpm 8CA는 스크립트가 자동으로 제외함.

### 권장 순서

**A와 R → 분석 → n7 통계 → (결정 후) B와 C → SUB2 분석.** n7에는 SUB2가 없으므로 A와 R만 끝내면 논문용 Q1·Q2를 갱신할 수 있음. B와 C는 SUB2를 분석에 다시 넣을 때만 필요함.

## 2. 실행 전에 알아야 할 함정

1. **`--skip-existing`을 쓰지 않음.** 옛 결과 파일이 이미 있으므로 이 옵션을 쓰면 재계산이 모두 생략됨.
2. **SO나 JR이 실패하면 옛 파일이 그대로 남을 수 있음.** 파일이 존재한다는 것만으로는 성공을 판단할 수 없으므로, 5절의 수정 시각 검사를 반드시 함.
3. **리포트 파일을 지우고 다시 만들지 않음.** 옛 값이 들어 있던 `_validation/all_summary.csv`는 삭제했고, `build_subject_report`도 검증표에서 접촉 시점을 가져오지 않도록 수정함. 그래서 기존 리포트가 없으면 `run_ricto.py`를 다시 실행해야 함.
4. **`validate_ricto.py`는 RiCTO 뒤에 다시 실행해야 함.** RiCTO보다 먼저 실행하면 검증표와 리포트의 `rmse101_post_*` 열이 옛 ExtLoad로 계산됨. 2026-12-30에 SUB4 10kg_10bpm과 SUB2 세 조건에서 이 문제가 생겨 재검증함. 접촉 시점 오차는 영향을 받지 않음.
5. **검증표는 `all_summary_fy5.csv` 하나만 갱신함.** `all_summary.csv`와 피험자별 `*_fy5.csv` 사본은 삭제했고, `validate_ricto.py`도 사본을 더 이상 만들지 않음 (2026-12-30).
6. **SUB4 10kg_10bpm의 접촉 시점 오차가 현재 비어 있음.** `all_summary_fy5.csv`에 32 trial이 모두 실패("no MeasuredEHF contact window")로 기록되어 있음. 이 기록은 MeasuredEHF ExtLoad가 다시 생성되기 전(9월 15일)의 것이므로 재검증으로 채워질 것으로 예상함(미검증). 채워지면 접촉 시점 통계의 trial 수가 늘어남.
7. **ChestFix 모델은 다시 fitting하지 않음.** `--refit-chest-wrap`을 쓰면 그 피험자의 모든 조건에서 SO와 JR을 다시 계산해야 함. C에서 IK가 바뀌어도 자세 자료의 시간 구간만 100 ms 이동하므로 영향은 작을 것으로 추측함.
8. **콘솔 인코딩.** 출력을 파이프로 넘기면 `☒` 문자 때문에 cp949 오류로 멈출 수 있음(`--help`에서 확인함). 0단계의 환경 변수를 먼저 설정함.
9. **git으로 되돌릴 수 없음.** `OpenSim_Process/_Main_`, `EHF`, `L5S1`, `Residual`, `Statistics`는 git에서 제외되어 있으므로 백업이 유일한 복구 수단임.

## 3. 실행 단계

### 0단계. 환경 설정과 백업

새 터미널을 열 때마다 다시 설정함.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
```

```powershell
$bakRoot = 'E:\BOX_backup_rerun'   # 백업은 E 드라이브 최상단에 둠
```

A와 R의 백업(OpenSim 약 4.1 GB와 SUB1·SUB5의 ExtLoad, 분석 결과 약 0.2 GB). 작성 시점의 C 드라이브 여유 공간은 183 GB임.

```powershell
robocopy OpenSim_Process\_Main_\Asymmetric\SUB4\10kg_10bpm "$bakRoot\SUB4\10kg_10bpm" /E /COPY:DAT /DCOPY:T /MT:8 /NFL /NDL
```

```powershell
foreach ($sub in 'SUB1','SUB5') { robocopy "OpenSim_Process\_Main_\Asymmetric\$sub" "$bakRoot\$sub" *preRiCTO*.mot *postRiCTO*.mot /S /COPY:DAT /NFL /NDL }
```

```powershell
foreach ($dom in 'EHF','L5S1','Residual','RiCTO','Statistics') { robocopy "Analysis\Asymmetric\$dom" "$bakRoot\Analysis\$dom" /E /COPY:DAT /NFL /NDL }
```

- 통과 기준: 각 robocopy 요약의 FAILED 열이 0이고, 원본과 백업의 파일 수가 같음. robocopy의 종료 코드는 0–7이 정상임.
- B와 C를 실행할 때는 SUB2의 `7kg_10bpm`, `15kg_10bpm`, `15kg_16bpm` 폴더(약 10.5 GB)도 같은 방법으로 백업함.

### 1단계. A와 R의 접촉 시점 검증표 갱신

입력은 ID, BK, MeasuredEHF ExtLoad이며, 결과는 검증표에만 씀.

```powershell
python Codes\c_Run_Tools\optimization\validate_ricto.py --all --namecodes 260519_KMJ --conditions 10kg_10bpm
```

```powershell
python Codes\c_Run_Tools\optimization\validate_ricto.py --all --namecodes 260306_KTY,260521_JSY
```

- 통과 기준: `fail`이 0임. SUB4에서 "no MeasuredEHF contact window"가 다시 나오면 멈추고 MeasuredEHF ExtLoad의 손 힘 열을 먼저 확인함.

### 2단계. A와 R의 RiCTO 실행

preRiCTO·postRiCTO ExtLoad, TimeSeries, 리포트의 접촉 시점을 함께 갱신함.

```powershell
python Codes\c_Run_Tools\optimization\run_ricto.py --all --namecodes 260519_KMJ --conditions 10kg_10bpm --modes pre,post
```

```powershell
python Codes\c_Run_Tools\optimization\run_ricto.py --all --namecodes 260306_KTY,260521_JSY --modes pre,post
```

- 통과 기준
  - job 수는 SUB4가 32, SUB1과 SUB5가 합계 246이고 `fail`이 0임. `[warn] Summary xlsx upsert failed`도 없어야 함.
  - SUB4 10kg_10bpm의 네 app GRF가 모두 같음(5절 검사 1).
  - **SUB1과 SUB5의 새 ExtLoad는 백업과 내용이 같아야 함**(5절 검사 2). 같으면 두 피험자의 SO와 JR은 다시 실행할 필요가 없음. 다르면 멈추고 원인을 확인함.
- 리포트 엑셀 파일을 열어 두면 저장이 실패하므로 닫고 실행함.

**RiCTO 실행 후 재검증(필수)**: `validate_ricto.py`는 디스크에 있는 preRiCTO·postRiCTO ExtLoad를 읽어 `rmse101_pre_*`, `rmse101_post_*` 열을 계산함. 그래서 1단계처럼 RiCTO보다 먼저 실행하면 이 열에는 옛 ExtLoad의 오차가 남음. RiCTO가 끝난 뒤 같은 조건으로 `validate_ricto.py`를 한 번 더 실행하고, 리포트를 다시 만듦. 6단계와 7단계에도 똑같이 적용함.

```powershell
python Codes\c_Run_Tools\optimization\validate_ricto.py --all --namecodes 260519_KMJ --conditions 10kg_10bpm
```

```powershell
python Codes\d_Results_Analysis\run_ricto_report_sheets.py --namecode 260519_KMJ
```

### 3단계. A의 SO와 JR 실행

HeavyHand와 MeasuredEHF는 IK와 ExtLoad가 같은 시간 구간이므로 다시 실행하지 않음.

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260519_KMJ --condition 10kg_10bpm --tools so,jr --apps preRiCTO,postRiCTO --workers 12 --dry-run
```

dry-run에서 32 trial, 두 app, `[SKIP] Phase 2`를 확인한 뒤 실행함. Phase 2에서 모델을 다시 만든다고 나오면 멈춤.

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260519_KMJ --condition 10kg_10bpm --tools so,jr --apps preRiCTO,postRiCTO --workers 12
```

- 통과 기준: `ALL REQUESTED WORK COMPLETE`가 나오고, 64개 SO와 64개 JR의 수정 시각이 모두 새 ExtLoad보다 늦음(5절 검사 3).
- 예상 시간: 이전 실행의 파일 시각으로 보면 SO가 app당 약 20–30분, JR이 app당 약 5분임. 이전 worker 수를 알 수 없으므로 참고용임.

### 4단계. A와 R의 분석

그림이 네 조건을 모두 포함하도록 `--conditions`를 쓰지 않고 피험자 전체를 실행함. SUBALL 그림을 공유하므로 한 번에 한 명씩 실행함.

```powershell
foreach ($nc in '260306_KTY','260519_KMJ','260521_JSY') { python Codes\d_Results_Analysis\run_all_analysis.py --namecode $nc --plot --skip-stats; if ($LASTEXITCODE -ne 0) { break } }
```

- 통과 기준: Vertical RMSE가 아래 예상값에 가까움. 예상값은 현재 입력으로 메모리에서 재계산한 값임.

| 피험자 | 조건 | 현재 저장값 (N) | 예상값 (N) |
|---|---|---|---|
| SUB4 | 10kg_10bpm | 13.2 | 5.3 |
| SUB5 | 7kg_10bpm | 8.2 | 2.9 |
| SUB5 | 7kg_16bpm | 5.2 | 4.4 |
| SUB1 | 15kg_16bpm | 5.6 | 5.6 (변화 없음) |

- SUB1은 지금 리포트를 고치지 않고 분석만 다시 실행하면 오히려 19.6 N으로 나빠짐. 따라서 2단계보다 먼저 이 단계를 실행하지 않음.

### 5단계. 통계 (n7)

```powershell
python Codes\e_statistics\run_statistics.py --suball --mode all
```

```powershell
python Codes\e_statistics\run_statistics.py --mode q1 --roster n7
```

```powershell
python Codes\e_statistics\run_statistics.py --mode q2 --roster n7
```

onset·offset 구간 분석(탐색적). 이번 오차가 onset과 offset에 집중되어 있었으므로 이 결과가 가장 크게 바뀔 가능성이 있음.

```powershell
python Codes\e_statistics\build_q2_phase.py --roster n7
```

```powershell
foreach ($ph in 'onset','offset') { python Codes\e_statistics\stats_q1_rmanova.py --roster n7 --phase $ph; python Codes\e_statistics\run_q2_models.py --roster n7 --phase $ph --no-kr }
```

w(t) 평탄성 점검은 RiCTO TimeSeries를 사용하므로 다시 실행함.

```powershell
python Codes\e_statistics\check_wt_flatness.py --roster n7 --masked-bias
```

- 통과 기준
  - 동등성 한계 Δ(`margin/delta_overall_n7.csv`)가 백업과 같음. Δ는 MeasuredEHF만으로 계산하고 이번에 MeasuredEHF는 바뀌지 않으므로, 달라지면 의도하지 않은 변경이 있다는 뜻임.
  - Q1의 HeavyHand 평균도 백업과 같음. 바뀌어야 하는 것은 preRiCTO와 postRiCTO뿐임.
- **마무리**: Q1·Q2 결론을 재실행 전과 후로 비교하고, 바뀐 수치를 `LMM_Q2_RESULTS.md`에 손으로 반영함. 이 문서는 자동으로 갱신되지 않음. 분석 규칙은 바꾸지 않고 입력만 고친 것임을 문서에 기록함.

### 6단계. B: SUB2 7kg_10bpm, 15kg_10bpm (선택)

백업 후 A와 같은 순서로 실행함.

```powershell
python Codes\c_Run_Tools\optimization\validate_ricto.py --all --namecodes 260512_KCH --conditions 7kg_10bpm,15kg_10bpm
```

```powershell
python Codes\c_Run_Tools\optimization\run_ricto.py --all --namecodes 260512_KCH --conditions 7kg_10bpm,15kg_10bpm --modes pre,post
```

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260512_KCH --condition 7kg_10bpm,15kg_10bpm --tools so,jr --apps preRiCTO,postRiCTO --workers 12
```

- 통과 기준: RiCTO job 62개, SO와 JR 각 124개가 모두 갱신됨. Vertical RMSE 예상값은 7kg_10bpm 17.4 → 2.7 N, 15kg_10bpm 25.0 → 10.0 N임.
- 15kg_10bpm은 고친 뒤에도 10 N으로 다른 조건보다 높을 것으로 예상함. 원인은 아직 모르며 별도 조사가 필요함.

### 7단계. C: SUB2 15kg_16bpm (선택)

네 app이 같은 IK를 사용하므로 SO와 JR은 네 app을 모두 다시 실행함. IK → BK → ID를 먼저 실행함.

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260512_KCH --condition 15kg_16bpm --tools ik,bk,id --workers 12 --dry-run
```

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260512_KCH --condition 15kg_16bpm --tools ik,bk,id --workers 12
```

**중간 확인(필수)**: 5절 검사 4에서 ID와 HeavyHand GRF의 시간 차이 중앙값이 0 또는 −10 ms 이내인지 확인함. 100 ms 차이가 남아 있으면 멈춤. 이 경우 Markers 파일의 시간 구간부터 조사해야 함.

```powershell
python Codes\c_Run_Tools\optimization\validate_ricto.py --all --namecodes 260512_KCH --conditions 15kg_16bpm
```

```powershell
python Codes\c_Run_Tools\optimization\run_ricto.py --all --namecodes 260512_KCH --conditions 15kg_16bpm --modes pre,post
```

```powershell
python Codes\c_Run_Tools\RUN_opensim_pipeline.py --namecode 260512_KCH --condition 15kg_16bpm --tools so,jr --workers 12
```

- 통과 기준: RiCTO job 30개, SO와 JR 각 120개가 모두 갱신됨. 현재 Vertical RMSE는 22.4 N이며, ID와 BK가 옛 파일이므로 예상값은 제시할 수 없음.

### 8단계. SUB2 분석 (B 또는 C를 실행한 경우)

```powershell
python Codes\d_Results_Analysis\run_all_analysis.py --namecode 260512_KCH --plot --skip-stats
```

통계를 실행하기 전에 진행 현황표를 전체 피험자로 다시 만듦. 한 피험자만 지정하여 파이프라인을 실행하면 이 표에 그 피험자만 남고, SUBALL 통계가 그 명단을 그대로 사용하기 때문임.

```powershell
python Codes\c_Run_Tools\UPDATE_pipeline_progress.py
```

이후 `run_statistics.py --suball --mode all`을 다시 실행하고, 출력의 `n_subjects`가 8인지 확인함. SUB2를 포함한 명단으로 Q1·Q2를 보려면 `--roster n8`을 사용함.

## 4. 의존 관계

```text
Markers, ExtLoad(HeavyHand, MeasuredEHF)
   └─ IK ─ BK, ID            ← C는 여기서 시작
        └─ RiCTO             ← A, B, R은 여기서 시작
             ├─ ExtLoad(preRiCTO, postRiCTO) ─ SO ─ JR ─ L5S1 분석 ┐
             └─ 리포트 접촉 시점 ─ EHF 분석 ───────────────────────┴─ 통계
```

EHF 분석은 ExtLoad와 리포트를 함께 읽음. L5S1 분석은 리포트의 접촉 시점을 쓰지 않으므로, R에서는 L5S1 값이 바뀌지 않아야 함.

## 5. 검증 방법

**검사 1. app 간 GRF 동일성.** 원본을 바꾸지 않으며 약 15초 걸림. `extload_grf_audit_*.csv`를 덮어쓰므로 재실행 전 결과가 필요하면 먼저 복사함.

```powershell
python Analysis\Asymmetric\tmp_claude\audit_extload_grf.py
```

A가 끝나면 불일치가 124에서 92 trial로, B까지 끝나면 30으로, C까지 끝나면 0으로 줄어야 함.

**검사 2. SUB1·SUB5 ExtLoad가 바뀌지 않았는지 확인.** 0단계 백업과 SHA-256을 비교함. 두 값이 `0`과 `246 × 2 = 492`(비교한 파일 수)이면 통과임. 현재 두 피험자의 파일 수가 492개임을 확인함.

```powershell
$nDiff = 0; $nFile = 0; foreach ($sub in 'SUB1','SUB5') { $base = (Resolve-Path "$bakRoot\$sub").Path; Get-ChildItem $base -Recurse -File -Filter *.mot | ForEach-Object { $nFile++; $cur = "OpenSim_Process\_Main_\Asymmetric\$sub" + $_.FullName.Substring($base.Length); if ((Get-FileHash $_.FullName).Hash -ne (Get-FileHash $cur).Hash) { $nDiff++; $cur } } }; "$nDiff differ / $nFile files"
```

**검사 3. SO와 JR이 새 파일인지 확인.** 단계별 파일 날짜를 피험자별로 출력함. `Ext`, `SO`, `JR`의 날짜가 모두 재실행일이어야 함. `trc_path`와 `ik_path` 줄은 무시함. 이 스크립트는 `Codes` 폴더에서 실행해야 함.

```powershell
Push-Location Codes; python ..\Analysis\Asymmetric\tmp_claude\list_stage_dates.py SUB4; Pop-Location
```

**검사 4. ID와 GRF의 시간 정합.** 조건별 중앙값으로만 판단함.

```powershell
python Analysis\Asymmetric\tmp_claude\audit_id_vs_grf.py
```

**검사 5. 리포트 접촉 시점이 검증표와 같은지 확인.** 재실행한 조건에서 `vs fy5`의 최대 차이가 0.0000이어야 함.

```powershell
Push-Location Codes; python ..\Analysis\Asymmetric\tmp_claude\compare_report_t1.py; Pop-Location
```

## 6. 문제가 생겼을 때

- 단계의 통과 기준을 만족하지 못하면 다음 단계로 넘어가지 않음.
- 되돌릴 때는 `$bakRoot`에서 해당 폴더를 복사함. `RiCTO` 폴더는 git으로도 추적되므로 `git diff --stat Analysis/Asymmetric/RiCTO`로 바뀐 파일을 확인할 수 있음.
- SO의 초기 근섬유 평형 실패는 파이프라인이 0.05 s 시작으로 자동 재시도함. 그래도 실패한 trial은 옛 파일을 그대로 쓰지 말고 목록으로 남김.

## 7. 결정이 필요한 사항

1. **SUB2(B와 C)를 지금 실행할지.** 추천은 A와 R을 끝내고 n7 결과를 확인한 뒤 정하는 것임. C를 실행해도 15kg 조건의 높은 오차가 해결된다는 보장은 없음.
2. **재발 방지를 위한 코드 수정 여부.** 이번 문제는 상류 파일이 바뀌어도 하류 단계가 이를 감지하지 못해서 생김. app 간 GRF 동일성과 파일 시각을 EHF·L5S1 분석 전에 검사하는 방법이 있음. 이 계획의 범위에는 넣지 않음.

## 8. 확인한 것과 확인하지 않은 것

- 확인함: 스크립트의 옵션과 덮어쓰기 방식(코드 확인), 리포트와 두 검증표의 접촉 시점 비교, A·R·B·C의 RiCTO job 수(`run_ricto.py --dry-run`), 모든 PowerShell 명령의 문법(실행하지 않고 parser로 확인).
- 확인하지 않음: B와 C의 실제 실행과 SUB2를 포함한 통계 결론의 변화.

## Appendix: Acronyms and terms

| 약어 | 풀이 | 이 문서에서의 의미 |
|---|---|---|
| ExtLoad | external loads | OpenSim에 입력하는 외력 파일(MOT) |
| GRF | ground reaction force | 지면반력. 같은 trial이면 app과 무관하게 같아야 함 |
| EHF | external hand force | 손에 작용하는 외력 |
| IK | inverse kinematics | 마커에서 관절 각도를 계산하는 단계 |
| BK | body kinematics | IK에서 신체 분절의 위치를 계산하는 단계 |
| ID | inverse dynamics | HeavyHand ExtLoad로 관절 힘과 moment를 계산하는 단계 |
| SO | static optimization | 근력을 추정하는 단계 |
| JR | joint reaction | L5S1 등 관절 반력을 계산하는 단계 |
| RMSE | root mean square error | MeasuredEHF 대비 손 힘 오차 |
| RiCTO | 이 프로젝트의 residual 기반 접촉 시점 최적화 방법 | preRiCTO·postRiCTO ExtLoad를 만드는 단계 |

| 용어 | 설명 |
|---|---|
| app | 손 하중을 정의하는 방식(HeavyHand, MeasuredEHF, preRiCTO, postRiCTO) |
| trial | 한 번의 운반 구간. 예: 3BC는 3번째 cycle의 BC segment |
| t1, t2+d2 | RiCTO가 추정한 접촉 시작 시점과 종료 시점 |
| 리포트 | `RiCTO/Summary/SUB*_RiCTO_report.xlsx` |
| 검증표 | `RiCTO/_validation/all_summary_fy5.csv` |
| fy5 | 수직 손 힘 5 N을 접촉 기준으로 쓴 검증표 |
| n7, n8 | SUB2를 제외한 7명 명단, SUB2를 포함한 8명 명단 |
| Q1, Q2 | app 간 비교 분석, 조건에 따른 robustness 분석 |
| Δ | Q2에서 사용하는 동등성 한계 |
| ChestFix | 가슴 wrapping geometry를 보정한 근골격 모델 |
