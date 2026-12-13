# 연구 핵심 포인트 / 의사결정 기록 — G136

기준 시각: 2026-12-13 08:00 UTC (과거 연구 데이터 종료). 모든 수치는 모의 백테스트이며 실제 투자 성과가 아니다.

## 1. 최종 목적과 자금 구조

목적은 잦은 거래 횟수 자체가 아니라 수수료·슬리피지·미회수 재고의 청산가를 반영한 전체 순손익 개선이다. 현물만 연구한다. 총 가상 예산 720만원, 120만원 × 6 배치, 기본 주문 6,000원, 확률별 12,000원 확대, 코인별 최대 24단위 및 전체 144단위(원가 약 86.5만원)를 사용했다. 720만원 전체 자금을 분모로 계산한다. 초기 20% 현금 여유를 위한 임시 예약 로직은 실제 자금 운용과 동일하지 않다.

## 2. 가장 중요한 발견

1. **거래빈도와 수익은 별개다.** 좁은 그리드(0.8~1.5%)의 거래량 증가가 비용과 재고 손실을 상쇄하지 못한 경우가 많다.
2. **반등 사건 중심 전략이다.** 17개 감시 코인 중 60% 이상에서 24h 로그수익률 -5% 이하 또는 3h -2% 이하인 상황을 감시한다. 동일 사건은 활성 신호 간격 24h 이내로 연결하고, 사건 시작 6h 이후 활성 구간과 기존 주문 회수 점수 97% 이상을 동시에 적용했다. 점수는 7일 목표가 도달의 모형값이며 실제 회수확률을 보장하지 않는다.
3. **매수 간격과 익절 목표는 분리한다.** 2% 매수 그리드, 기존 주문 점수 모형, 6,000/12,000원 주문금액은 고정하고 목표 매도가를 비교했다. 12~20% 목표 개선은 원래 2% 회수 모델의 확률을 해당 목표로 재해석한 것이 아니다.
4. **고정 보유시간 대조군이 핵심이다.** 72h 보유가 450일에서는 우세했으나 최근 180일과 42코인에서는 고정 익절이 우세했다. 120h 보유는 450일에서 크게 악화됐다. 익절 목표가 계속 높을수록 유리하다는 일반 법칙은 확인되지 않았다.
5. **시간 청산은 보장되지 않는다.** 최소 주문금액 5,000원과 캔들 거래량 참여 제한으로 일부 주문이 기한을 초과한다. 공개 호가에서 9개 과거 모의 보유분의 전량 청산 가능성을 관측했으나 그림자 장부에만 반영했다. 미래 호가나 실제 체결을 보장하지 않는다.
6. **자금 활용률·코인 확대를 조심해야 한다.** 17개에서 43개로 확대하면 거래 건수는 늘어도 90일 강화 조건 수익성이 악화됐다. 42개 180일 검증에서는 직전 14일 추정 거래대금/가격 변화 조건으로 개선했지만 17개 대조군을 이기지 못했다.
7. **위험 필터는 제한적 개선만 보였다.** 강한 손실 제한 및 사건별 누적 매수 제한은 반등 기회를 제거했다. 추적 익절과 부분 익절도 시간봉/분봉 비교에서 고정 목표를 일관되게 이기지 못했다.

## 3. 최신 비교 (G131)

17코인 450일·180일, 확장 42코인 180일, 720만원 분모, 강화 체결(편도 0.1% 수수료, 엄격한 가격교차 및 참여율 0.01%). 평가 구간은 탐색적으로 이용된 과거 데이터이다.

| 전략 | 450일 | 180일 | 42코인 180일 | 450일 순손익(KRW) | 450일 MDD |
|---|---:|---:|---:|---:|---:|
| 12% 익절 / 72h | +3.487% | +1.049% | +0.522% | 251,096 | -0.819% |
| 15% 익절 / 72h | +3.656% | +1.049% | +0.521% | 263,200 | -0.839% |
| 20% 익절 / 72h | +3.759% | +1.030% | +0.485% | 270,628 | -0.851% |
| 목표가 없이 72h | +3.787% | +0.964% | +0.489% | 272,663 | -1.047% |
| 목표가 없이 120h | +1.996% | +0.994% | +0.391% | 143,725 | -1.498% |

72h 고정 보유: 450일 +3.787%, 약 272,663원, 연환산 약 3.06% (현금 기회비용 제외). 12% 익절: +3.487%, 251,096원, MDD -0.819%. 최종 승인된 투자 전략이 아니다. G131의 46개 실행은 완료됐고 원가/현금/이벤트 손익 합계 오차는 1e-4 KRW 미만이다. 27,224건은 이전 대화의 합산 실행 횟수이며 중복 실험과 겹치는 기간을 포함하고 독립 표본 수가 아니다.

## 4. 독립성 및 집중도

- 12% 전략: 450일 실제 매수가 발생한 급락 사건 10개 중 9개 양수, 수익 상위 3개 사건이 89.1% 기여.
- 최대 수익 사건 신규 매수를 제외한 실제 재실행 +2.171%. 상위 3개 제외 재실행 +0.380%.
- 72h 보유 상위 3개 사건 기여율 84.6%, 기여분 차감 후 42,047원. 후자는 제외 재실행이 아니다.
- 21일 1분봉은 5코인만 평가. 12% +0.360%, 15% +0.343%, 20% +0.329%, 72h +0.329%, 120h +0.431%. 분봉과 시간봉의 주문 평가 빈도 및 거래량 제약이 다르다.
- 72h 가격 추적 459건은 10개 사건에 집중. 평균 주문 순수익 12h 2.182%, 24h 3.686%, 48h 6.152%, 72h 7.327%는 미래 시가를 사용한 사후 가격 평가이며 실제 거래 가능 수익이 아니다.
- 원시 데이터는 현재 상장 코인 위주이며 결측/과거 경고·거래정지·상장폐지 이력과 생존편향 문제가 남아 있다. 2023년 추가 구간은 시간순 미래 검증이 아니다.
- 모든 후보에 미래 데이터 잠금 검증 필요. 최적화 탐색 횟수는 독립 실험 수가 아니다.

## 5. 모의 운용과 실행 가정

기존 과거 상태에서 이어진 paper와 초기 현금 720만원으로 새로 시작한 6/8/12% paper를 분리했다. 새 계좌는 이전 확보한 6시간의 캔들을 재생했을 때 신규 체결 0건. 180일 회귀 및 활성 재고 재시작 검증 통과. 이 6시간은 전략 선정 후 관측한 독립 미래 표본이 아니다.

모형은 완료된 이전 시간봉에서 신호를 계산하고 이전 재고를 매도한다. 신규 매수와 같은 캔들에 해당 주문을 매도하지 않으며 같은 캔들 매도대금으로 매수를 예약하지 않는다. 수수료, 가격 교차, 총 참여량 제약을 모의 적용한다. 시가 청산의 참여량은 완료 캔들 총 거래량을 사용한 사후 근사여서 실제 주문 시점 체결을 보장하지 못한다. 강제 청산 및 미매도분 평가에 슬리피지 포함. 틱 규칙은 과거 제도를 근사한다.

공개 WebSocket 연결 및 제한된 호가 대기열 진단, 체크포인트 무결성/재시작 검증 완료. 장시간 스트림 누락 복구·실제 호가 기반 전체 전략 통합·상시 실행 미완료. 실제 거래 0건.

## 6. 보관 원칙

기존 ETF 브랜치/코드를 변경하지 않는다. 암호화폐 연구는 research/kalman_crypto에 격리한다. 원시 OHLCV와 호가, 모의 계좌 체크포인트/상태, 인증 정보는 공개 저장소에 올리지 않는다. 결과 CSV와 모델/프로토콜 및 일부 과거 모의 주문 분석만 포함한다. 데이터 해시 목록 및 CI로 검증 가능 범위를 구분한다.


## 7. 최신 G137–G142 (후속 연구)

[사전 등록 및 동일 사건 제외 검증](G137_G142.md)을 참조한다. 24개 추가 과거 실행 완료. 전체 누적 대화 기준 27,248회(기존과 중복 포함). 6/8/12/15% 및 72h 비교군을 고정했다. 12월 14일 00:00 KST부터 미래 공통 완료 시간봉을 사용한다. 450일 전체 72h +3.787%와 동일 상위3개 제외 +0.584%를 구분한다. 450일 72h는 가상 현금 연복리 3%보다 약 5,438원 높지만 최근 180일은 미달했다. 신규 사전 캡처 평가 0시간, 주문 0건. 실제 거래/상시 운용 없음.


## 8. G143–G146 operations and diagnostics

[See G143–G146](G143_G146.md). G137.1 unchanged. Manual wrapper validates paginated recovery and enforces local OS writer lock; use in place of unlocked legacy capture. 902/902 public historical recovery comparisons and 10 matched historical engineering replays. No prospective scored hours as of 23:49 KST. Idle cash yield is a hypothetical sidecar, not a trading rule or actual product. No actual orders. Engineering replays are not independent evidence.


## 9. G147–G150 feasibility

[See G147–G150](G147_G150.md). G137.1 unchanged. No scored future hours at 23:54 KST. DOT historical gap consistent with provider no-trade hour; no synthetic candles. 43 valid depth snapshots and nine independent scenarios; no real fills or account changes. Ten matched historical regressions quantify peak simultaneous reservation and static cash separation. Historical capacity is not a future capital requirement. No actual orders or continuous execution.


## 10. G151–G154 isolated reservation counterfactual

[See G151–G154](G151_G154.md). Three representative rules at 1m/no-buffer and 2m/60k matched all original historical simulated ledger entries and exits; 600k/no-buffer constrained trades and reduced PnL. All accounts use total 7.2m denominator. Smaller exchange cash raises exchange-equity drawdown. Historical minimum path calculation is 864,864 KRW with no buffer, not a future funding recommendation. 24 replays, 18 nonbaseline comparisons; cumulative conversational tally 27,266, excluding baseline and serialization repeat runs. G137.1 unchanged; no prospective completed hours at 00:36 KST. Public snapshot depth 76/85 valid, no systemic observations. No actual orders or continuous operation.
