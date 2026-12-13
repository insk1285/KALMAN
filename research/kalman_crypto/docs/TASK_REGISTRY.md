# Task registry / next work

상태는 2026-12-13 연구 기준이며 완료는 과거 모의 연구 또는 코드 검증 완료만 뜻한다.

| ID | 상태 | 근거 / 산출물 |
|---|---|---|
| G1–G68 | 역사적 연구 | 초기 그리드, 재고 구조, 주문 예측, 포트폴리오. 일부 초기 결과 유효 비교 제외 |
| G69–G94 | 1차 완료 | 위험 꼬리, 동적 주문량, 시장 급락, 43코인 확대, 사건 분석 |
| G95–G112 | 1차 완료 | 보유기간·위험관리·공개 데이터·paper 체크포인트 |
| G113–G124 | 1차 완료 | 목표가 2–6%, 추적/부분 익절, 호가 진단 |
| G125–G130 | 1차 완료 | 7–12%, 1분봉, 사건 집중도, 6/8% 독립 계좌 |
| G131–G136 | 과거 비교 완료 / paper 초기화 | 15/20%, 시간 보유, 46건 검증, 12% 계좌 |

## 신규 작업 ID (이번 이관 시 제안)

| ID | 우선순위 | 과제 | 완료 기준 |
|---|---|---|---|
| G137 | P0 | Frozen 비교군과 사전 등록 | 6/8/12/15% 및 72h 시간 보유, 공통 17코인/예산/수수료/시점 명시, 결과 확인 후 조건 변경 금지 |
| G138 | P0 | 새 미래 데이터 수집/독립 평가 | 기존 평가 종료 이후 공개 데이터만 순차 수집. 급락 사건 수/거래수/기간/비용 명시, 표본 부족시 결론 보류 |
| G139 | P0 | 72h 청산 실행 현실화 | 최소 주문 제약, 부분 청산, 호가 체결 가능성/지연 분리. 기존 모형과 동일 시작점 비교 |
| G140 | P0 | 수익 집중·취약성 | 사건별 수익 및 최대 손실, 동일 제외 사건의 모든 전략 재실행 |
| G141 | P0 | Paper 스트림 일관성 | 누락 복구, 중복/순서 검사, 재연결, 재고 복구, candle/tick 장부 이중 반영 금지 |
| G142 | P1 | 자금 기회비용과 위험비교 | 현금 보유 비교, 순손익·평균 투자비중·낙폭·미회수 재고, 독립 데이터 성과 |

독립 데이터가 부족한 동안 새 수익률 순위를 운용 결정으로 해석하지 않는다. 실거래 연결은 범위 밖이다.


## G137–G142 실행 결과

상세: [G137–G142 연구 기록](G137_G142.md)

| ID | 상태 | 검증 내용 |
|---|---|---|
| G137 | 완료 | 비교군 5개, 평가 시작/모델/코드 등록 |
| G138 | 준비 완료, 독립 검증 미착수 | 17코인 사전 캡처 완료, 미래 평가 0시간 |
| G139 | 1차 완료 | 부분 시간 청산 4건 비교, 실제 호가/실행 모델 통합 미완료 |
| G140 | 1차 완료 | 동일 사건 제외 10건 및 대조군 10건 |
| G141 | 1차 완료 | 다섯 계좌 상태 번들, 재시작/갭/중복/백업/180일 회귀. 장기 스트림·락 미완료 |
| G142 | 과거 민감도 완료 | 현금 2/3/4% 비교, 미래 검증 미완료 |

## 후속 작업

| ID | 우선순위 | 과제 |
|---|---|---|
| G143 | P0 | 첫 등록 이후 완료 시간봉 수집 및 공통 5계좌 순차 기록; 새 규칙 최적화 중단 |
| G144 | P0 | 장기 공백 데이터 페이지 복구와 체크포인트 단일 작성자 잠금 |
| G145 | P0 | 72h 초과 잔량 원인과 실행 지연의 별도 진단 (모의 계좌와 분리) |
| G146 | P1 | 실제 자본 사용량·현금 이자·거래비용 민감도 및 동일 위험 비교 |


## G143–G146 execution

[Detailed evidence and handoff](G143_G146.md)

| ID | State | Evidence |
|---|---|---|
| G143 | Ready, no prospective scored hours yet | 17/17 markets, 3,400 overlap checks |
| G144 | Bounded recovery and local writer lock implemented | 902/902 recovered public candles; synthetic gap/conflict/budget/process/crash tests |
| G145 | Historical diagnostic complete | 10 matched engineering replays; time-exit constraints attributed |
| G146 | Hypothetical historical sensitivity complete | 2/3/4% cash sidecar, reservation haircut and invested-capital metrics |

G147–G150 next: independent capture; distinguish missing/no-trade data; isolated depth execution; cash and cost feasibility. No continuous automation or actual trading.


## G147–G150 execution

[Detailed evidence](G147_G150.md)

| ID | State | Evidence |
|---|---|---|
| G147 | Ready, zero scored hours | 17 markets, 3,400 matching candles |
| G148 | Diagnostic implemented | 5/5 tests, DOT three granularities, 4/4 neighbor checks |
| G149 | Snapshot diagnostic complete | 43 valid snapshots, 9 scenarios, shared-depth tests |
| G150 | Historical capacity sensitivity complete | 10 matched regressions, reservation and static cash separation |

G151–G154: prospective coverage; shock-time quote diagnostics; separate reservation/cash sensitivity; uncertainty and reproducibility. No actual orders or background operation.


## G151–G154 execution

[Detailed evidence and handoff](G151_G154.md)

| ID | State | Evidence |
|---|---|---|
| G151 | Ready, first completed hour pending | 17 new preparation rows; zero eligible completed hours |
| G152 | Context-labelled diagnostic complete; shock sample missing | 76/85 valid snapshots; 0 systemic observations |
| G153 | Historical counterfactual complete | 24 replays; six baselines, 18 counterfactuals; 12 nonbaseline identical ledgers |
| G154 | Historical paired/capital sensitivity complete | 168 episode rows; 18 paired comparisons; full-budget and exchange-risk distinction |

G155–G158 next: prospective common-hour coverage; systemic depth observations; independent reservation feasibility; event-level performance and costs. Frozen strategy unchanged. No live orders or background process.
